"""Unit tests for the Resident Consciousness plugin framework (M1 foundation)."""

from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

from core.consciousness import ConsciousnessLoop, parse_decision_json
from core.homeostasis import HomeostasisEngine
from core.interaction import InteractionCoupler
from core.models import (
    BystanderMessage,
    HomeostasisState,
    LifeLogEntry,
    MindThread,
    MindThreadStatus,
    SessionProfile,
    now_ts,
)
from core.perception import BystanderBuffer, SignalClassifier
from core.storage import ResidentStorage


def _load_schema() -> dict:
    schema_path = Path(__file__).resolve().parent.parent / "_conf_schema.json"
    return json.loads(schema_path.read_text(encoding="utf-8"))


class StorageTests(unittest.TestCase):
    """Verify SQLite schema initialization and CRUD persistence."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test.db"
        self.storage = ResidentStorage(self.db_path)
        self.storage.init_db_sync()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_agent_state_roundtrip_and_clamping(self) -> None:
        state = HomeostasisState(
            energy=1.5,
            social_battery=-0.2,
            boredom=0.4,
            valence=2.0,
            arousal=0.7,
            location="阳台",
            current_action="看云",
        )
        self.storage.save_state_sync(state)
        loaded = self.storage.load_state_sync()
        self.assertEqual(loaded.energy, 1.0)
        self.assertEqual(loaded.social_battery, 0.0)
        self.assertEqual(loaded.valence, 1.0)
        self.assertEqual(loaded.location, "阳台")
        self.assertEqual(loaded.current_action, "看云")

    def test_life_logs_and_mind_threads(self) -> None:
        log_id = self.storage.append_life_log_sync(
            LifeLogEntry(
                location="客厅",
                action="泡茶",
                inner_thought="水好像有点凉了",
                mood_label="低唤醒平和",
            )
        )
        self.assertGreater(log_id, 0)
        logs = self.storage.get_recent_life_logs_sync(limit=5)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].action, "泡茶")

        tid = self.storage.add_mind_thread_sync(
            MindThread(topic="晚点看那部老电影", priority=0.8)
        )
        pending = self.storage.list_pending_mind_threads_sync()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].id, tid)

        self.storage.update_mind_thread_status_sync(tid, MindThreadStatus.RESUMED)
        self.assertEqual(self.storage.list_pending_mind_threads_sync(), [])

    def test_session_profile_isolation(self) -> None:
        self.storage.set_session_enabled_sync("qq:GroupMessage:1001", True)
        self.storage.set_session_enabled_sync("qq:GroupMessage:1002", False)
        enabled = self.storage.list_enabled_sessions_sync()
        self.assertEqual([p.umo for p in enabled], ["qq:GroupMessage:1001"])

        p1 = self.storage.get_session_profile_sync("qq:GroupMessage:1001")
        assert p1 is not None
        p1.impression_summary = "热闹的游戏群"
        self.storage.upsert_session_profile_sync(p1)

        p2 = self.storage.get_session_profile_sync("qq:GroupMessage:1002")
        assert p2 is not None
        self.assertEqual(p2.impression_summary, "")


class EngineAndCouplerTests(unittest.TestCase):
    """Verify 0-LLM engine ticks, bystander cursor isolation, and hard anti-spam locks."""

    def test_schema_has_expected_sections(self) -> None:
        schema = _load_schema()
        for key in (
            "enabled",
            "providers",
            "schedule",
            "social",
            "external",
            "reflect",
            "debug",
        ):
            self.assertIn(key, schema)
        self.assertNotIn("persona", schema)

    def test_homeostasis_autonomous_sleep_and_awake_tick(self) -> None:
        engine = HomeostasisEngine(
            {
                "schedule": {
                    "min_wake_interval_minutes": 10,
                    "max_wake_interval_minutes": 180,
                    "max_sleep_minutes": 720,
                }
            }
        )
        t0 = now_ts()
        state = HomeostasisState(
            energy=0.6,
            boredom=0.2,
            is_sleeping=False,
            awake_since=t0 - 18 * 3600,
        )
        # Staying awake for a late-night gaming/shift session never forces sleep
        engine.tick(state, elapsed_seconds=3600, current_ts=t0 + 3600)
        self.assertFalse(state.is_sleeping)
        self.assertLess(state.energy, 0.6)

        # AI autonomously decides to sleep for 7 hours (420 min)
        engine.apply_sleep_transition(state, True, current_ts=t0 + 3600)
        engine.schedule_next_wake(state, 420, current_ts=t0 + 3600)
        self.assertTrue(state.is_sleeping)
        self.assertFalse(engine.should_wake(state, current_ts=t0 + 7200))

        # Recover energy while sleeping in 0-Token silence
        energy_before = state.energy
        engine.tick(state, elapsed_seconds=3600, current_ts=t0 + 7200)
        self.assertGreater(state.energy, energy_before)

        # Wakes up once AI-chosen sleep duration expires
        sleep_end = t0 + 3600 + 420 * 60
        self.assertTrue(engine.should_wake(state, current_ts=sleep_end))

        engine.apply_sleep_transition(state, False, current_ts=sleep_end)
        self.assertFalse(state.is_sleeping)
        self.assertEqual(state.awake_since, sleep_end)

    def test_boredom_gate_respects_next_wake(self) -> None:
        engine = HomeostasisEngine()
        now = now_ts()
        state = HomeostasisState(
            boredom=0.9,
            next_wake_at=now + 3600,
            action_until=now + 3600,
        )
        self.assertFalse(engine.should_wake(state, now))
        self.assertTrue(engine.should_wake(state, now + 3601))

    def test_bystander_buffer_cursor_isolation(self) -> None:
        buf = BystanderBuffer()
        t0 = now_ts()
        buf.push(
            BystanderMessage(
                "umo:a", "u1", "A", "hello", is_at_bot=False, timestamp=t0 + 1
            )
        )
        buf.push(
            BystanderMessage(
                "umo:b", "u2", "B", "@bot hi", is_at_bot=True, timestamp=t0 + 2
            )
        )

        radar1 = buf.consume_radar(allowed_umos=["umo:a", "umo:b"])
        by_umo = {r.umo: r for r in radar1}
        self.assertEqual(by_umo["umo:a"].message_count, 1)
        self.assertFalse(by_umo["umo:a"].has_at_bot)
        self.assertEqual(by_umo["umo:b"].message_count, 1)
        self.assertTrue(by_umo["umo:b"].has_at_bot)

        # Second consume without new messages yields 0 unread
        radar2 = buf.consume_radar(allowed_umos=["umo:a", "umo:b"])
        self.assertTrue(all(r.message_count == 0 for r in radar2))

    def test_signal_classifier_returns_deltas(self) -> None:
        clf = SignalClassifier()
        delta_at = clf.classify(BystanderMessage("u", "1", "n", "hi", is_at_bot=True))
        delta_plain = clf.classify(
            BystanderMessage("u", "1", "n", "hi", is_at_bot=False)
        )
        self.assertGreater(delta_at["arousal"], delta_plain["arousal"])

    def test_proactive_cooldown_and_daily_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = ResidentStorage(Path(tmp) / "c.db")
            storage.init_db_sync()
            coupler = InteractionCoupler(
                context=None,
                config={
                    "social": {"group_cooldown_minutes": 60, "daily_proactive_limit": 2}
                },
                storage=storage,
            )
            profile = SessionProfile(umo="qq:GroupMessage:999", enabled=True)
            t0 = now_ts()
            self.assertTrue(coupler.can_proactively_speak(profile, t0))

            coupler.record_proactive_sent(profile, t0)
            # Blocked by cooldown within 60m
            self.assertFalse(coupler.can_proactively_speak(profile, t0 + 1800))
            # Allowed after cooldown
            self.assertTrue(coupler.can_proactively_speak(profile, t0 + 3700))

            coupler.record_proactive_sent(profile, t0 + 3700)
            # Blocked by daily limit=2 even after cooldown
            self.assertFalse(coupler.can_proactively_speak(profile, t0 + 8000))

    def test_decision_json_fallback(self) -> None:
        fallback = parse_decision_json("not valid json {{{")
        self.assertEqual(fallback.current_action, "")
        self.assertFalse(fallback.want_to_talk)

        parsed = parse_decision_json(
            '```json\n{"current_action": "泡咖啡", "duration_minutes": 25, "want_to_talk": true, "sleep_mode": false}\n```'
        )
        self.assertEqual(parsed.current_action, "泡咖啡")
        self.assertEqual(parsed.duration_minutes, 25)
        self.assertTrue(parsed.want_to_talk)
        self.assertFalse(parsed.sleep_mode)

        sleep_parsed = parse_decision_json(
            '{"current_action": "熬夜后补觉", "duration_minutes": 480, "sleep_mode": true}'
        )
        self.assertTrue(sleep_parsed.sleep_mode)
        self.assertEqual(sleep_parsed.duration_minutes, 480)


class ConsciousnessLifecycleTests(unittest.IsolatedAsyncioTestCase):
    """Verify background loop start/run_once/stop leaves no dangling task."""

    async def test_loop_start_pulse_and_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = ResidentStorage(Path(tmp) / "loop.db")
            await storage.init_db()
            cfg = {
                "schedule": {"tick_interval_seconds": 60},
                "debug": {"dry_run": True},
            }
            loop = ConsciousnessLoop(
                context=None,
                config=cfg,
                storage=storage,
                homeostasis=HomeostasisEngine(cfg),
                perception=BystanderBuffer(),
                interaction=InteractionCoupler(None, cfg, storage),
            )
            await loop.start()
            self.assertTrue(loop.is_running)
            woke = await loop.run_once(force_wake=True)
            self.assertFalse(woke)
            logs = await storage.get_recent_life_logs(limit=5)
            self.assertEqual(logs, [])
            await loop.stop()
            self.assertFalse(loop.is_running)


class MainPluginImportTest(unittest.TestCase):
    """Smoke-test main.py import and instantiation with stubbed AstrBot APIs."""

    def test_main_plugin_instantiation_and_terminate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "plugin_data"
            data_dir.mkdir(parents=True, exist_ok=True)

            # Build minimal stub astrbot.* modules so main.py can be imported without AstrBot on sys.path
            astrbot_mod = types.ModuleType("astrbot")
            api_mod = types.ModuleType("astrbot.api")
            api_event_mod = types.ModuleType("astrbot.api.event")
            api_provider_mod = types.ModuleType("astrbot.api.provider")
            api_star_mod = types.ModuleType("astrbot.api.star")

            class _FakeLogger:
                def info(self, *a, **kw):
                    pass

                def debug(self, *a, **kw):
                    pass

                def warning(self, *a, **kw):
                    pass

                def error(self, *a, **kw):
                    pass

                def exception(self, *a, **kw):
                    pass

            class _AstrBotConfig(dict):
                def save_config(self):
                    pass

            class _Star:
                def __init__(self, context):
                    self.context = context

            class _StarTools:
                @staticmethod
                def get_data_dir():
                    return data_dir

            class _CommandGroup:
                def command(self, *a, **kw):
                    return lambda fn: fn

            class _Filter:
                class EventMessageType:
                    ALL = "ALL"

                class PermissionType:
                    ADMIN = "ADMIN"

                @staticmethod
                def on_astrbot_loaded():
                    return lambda fn: fn

                @staticmethod
                def event_message_type(*a):
                    return lambda fn: fn

                @staticmethod
                def on_llm_request():
                    return lambda fn: fn

                @staticmethod
                def command_group(*a):
                    return lambda fn: _CommandGroup()

                @staticmethod
                def permission_type(*a):
                    return lambda fn: fn

            api_mod.AstrBotConfig = _AstrBotConfig
            api_mod.logger = _FakeLogger()
            api_event_mod.AstrMessageEvent = object
            api_event_mod.filter = _Filter
            api_provider_mod.ProviderRequest = object
            api_star_mod.Context = object
            api_star_mod.Star = _Star
            api_star_mod.StarTools = _StarTools
            api_star_mod.register = lambda *a, **kw: lambda cls: cls

            stub_modules = {
                "astrbot": astrbot_mod,
                "astrbot.api": api_mod,
                "astrbot.api.event": api_event_mod,
                "astrbot.api.provider": api_provider_mod,
                "astrbot.api.star": api_star_mod,
            }
            saved = {k: sys.modules.get(k) for k in stub_modules}
            sys.modules.update(stub_modules)
            try:
                import importlib.util

                repo_root = Path(__file__).resolve().parent.parent
                pkg_name = "astrbot_plugin_living_agent"
                pkg_spec = importlib.util.spec_from_loader(
                    pkg_name, loader=None, is_package=True
                )
                assert pkg_spec is not None
                pkg_spec.submodule_search_locations = [str(repo_root)]
                pkg_mod = importlib.util.module_from_spec(pkg_spec)
                pkg_mod.__path__ = [str(repo_root)]
                sys.modules[pkg_name] = pkg_mod

                main_spec = importlib.util.spec_from_file_location(
                    f"{pkg_name}.main",
                    repo_root / "main.py",
                    submodule_search_locations=[str(repo_root)],
                )
                assert main_spec is not None and main_spec.loader is not None
                main_mod = importlib.util.module_from_spec(main_spec)
                sys.modules[f"{pkg_name}.main"] = main_mod
                main_spec.loader.exec_module(main_mod)

                plugin = main_mod.ResidentConsciousnessPlugin(
                    context=object(),
                    config={"social": {"blocked_umos": ["qq:GroupMessage:999"]}},
                )
                self.assertTrue((data_dir / "resident_consciousness.db").exists())
                plugin.storage.set_session_enabled_sync("qq:GroupMessage:123", True)
                plugin.storage.set_session_enabled_sync("qq:GroupMessage:999", True)

                import asyncio

                async def _exercise_lifecycle() -> None:
                    await plugin.initialize()
                    self.assertIn("qq:GroupMessage:999", plugin._blocked_umos)
                    self.assertFalse(plugin.is_session_blocked("qq:GroupMessage:123"))
                    self.assertTrue(plugin.is_session_blocked("qq:GroupMessage:999"))
                    self.assertIn("qq:GroupMessage:123", plugin._known_enabled_umos)
                    blocked = await plugin.storage.get_session_profile(
                        "qq:GroupMessage:999"
                    )
                    assert blocked is not None
                    self.assertFalse(blocked.enabled)
                    self.assertTrue(plugin.loop.is_running)
                    # The compatibility hook must be idempotent.
                    await plugin.on_astrbot_loaded()
                    self.assertTrue(plugin.loop.is_running)
                    await plugin.terminate()
                    self.assertFalse(plugin.loop.is_running)

                asyncio.run(_exercise_lifecycle())
            finally:
                for key in list(sys.modules.keys()):
                    if key == "astrbot_plugin_living_agent" or key.startswith(
                        "astrbot_plugin_living_agent."
                    ):
                        sys.modules.pop(key, None)
                for k, v in saved.items():
                    if v is None:
                        sys.modules.pop(k, None)
                    else:
                        sys.modules[k] = v


if __name__ == "__main__":
    unittest.main()
