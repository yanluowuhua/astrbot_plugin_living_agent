"""Unit and integration tests for attention drift and session absence awareness."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sqlite3
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

from core.attention_drift import (
    ANCHOR_POLICY_RULES,
    DRIFT_LEVEL_RULES,
    REACTION_STYLE_RULES,
    build_attention_drift_block_for_chat,
    build_attention_drift_prompt_block,
    infer_is_group_from_umo,
)
from core.consciousness import ConsciousnessLoop
from core.homeostasis import HomeostasisEngine
from core.interaction import InteractionCoupler
from core.models import DecisionOutput, HomeostasisState, SessionProfile
from core.perception import BystanderBuffer
from core.session_absence import (
    DAY_SECONDS,
    HALF_DAY_SECONDS,
    MULTI_DAY_SECONDS,
    SHORT_GAP_SECONDS,
    SessionAbsenceTracker,
    build_absence_text,
    classify_elapsed,
    format_elapsed,
    wrap_absence_block,
)
from core.storage import ResidentStorage

from tests.test_m2_m3 import (
    FakeContext,
    FakeProvider,
    install_fake_astrbot_event,
    restore_modules,
)


def _load_schema() -> dict:
    schema_path = Path(__file__).resolve().parent.parent / "_conf_schema.json"
    return json.loads(schema_path.read_text(encoding="utf-8"))


def _load_plugin_module(data_dir: Path):
    """Load main.py with minimal stubbed astrbot.* modules."""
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

    repo_root = Path(__file__).resolve().parent.parent
    pkg_name = "astrbot_plugin_living_agent"
    pkg_spec = importlib.util.spec_from_loader(pkg_name, loader=None, is_package=True)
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

    def _cleanup() -> None:
        for key in list(sys.modules.keys()):
            if key == pkg_name or key.startswith(f"{pkg_name}."):
                sys.modules.pop(key, None)
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    return main_mod, _cleanup


class SchemaDefaultsTests(unittest.TestCase):
    def test_schema_has_attention_drift_and_session_absence_enabled_by_default(
        self,
    ) -> None:
        schema = _load_schema()
        self.assertIn("attention_drift", schema)
        self.assertIn("session_absence", schema)

        drift_items = schema["attention_drift"]["items"]
        self.assertTrue(drift_items["enabled"]["default"])
        self.assertTrue(drift_items["group_enabled"]["default"])
        self.assertTrue(drift_items["private_enabled"]["default"])
        self.assertEqual(drift_items["group_drift_level"]["default"], "active")
        self.assertEqual(drift_items["private_drift_level"]["default"], "subtle")

        absence_items = schema["session_absence"]["items"]
        self.assertTrue(absence_items["enabled"]["default"])
        self.assertEqual(absence_items["min_interval_seconds"]["default"], 3600.0)
        self.assertEqual(absence_items["repeat_rounds"]["default"], 3)


class AttentionDriftTests(unittest.TestCase):
    def test_rules_matrix_and_locales(self) -> None:
        for locale in ("zh-CN", "en-US", "ja-JP"):
            for drift in DRIFT_LEVEL_RULES:
                for anchor in ANCHOR_POLICY_RULES:
                    for reaction in REACTION_STYLE_RULES:
                        block = build_attention_drift_prompt_block(
                            True,
                            locale=locale,
                            enabled=True,
                            drift_level=drift,
                            anchor_policy=anchor,
                            reaction_style=reaction,
                        )
                        self.assertIn(DRIFT_LEVEL_RULES[drift][locale], block)
                        self.assertIn(ANCHOR_POLICY_RULES[anchor][locale], block)
                        self.assertIn(REACTION_STYLE_RULES[reaction][locale], block)

    def test_disabled_or_invalid_inputs_return_empty(self) -> None:
        self.assertEqual(build_attention_drift_prompt_block(True, enabled=False), "")
        self.assertEqual(build_attention_drift_prompt_block(None, enabled=True), "")
        self.assertEqual(
            build_attention_drift_prompt_block(True, drift_level="unknown"), ""
        )
        self.assertEqual(
            build_attention_drift_prompt_block(True, anchor_policy="unknown"), ""
        )
        self.assertEqual(
            build_attention_drift_prompt_block(True, reaction_style="unknown"), ""
        )

    def test_config_toggles_and_scope_defaults(self) -> None:
        group_default = build_attention_drift_block_for_chat({}, True, locale="zh-CN")
        private_default = build_attention_drift_block_for_chat(
            {}, False, locale="zh-CN"
        )
        self.assertIn("活跃联想", group_default)
        self.assertIn("轻微漂移", private_default)

        off_cfg = {"attention_drift": {"enabled": False}}
        self.assertEqual(build_attention_drift_block_for_chat(off_cfg, True), "")
        self.assertEqual(build_attention_drift_block_for_chat(off_cfg, False), "")

        group_off_cfg = {"attention_drift": {"enabled": True, "group_enabled": False}}
        self.assertEqual(build_attention_drift_block_for_chat(group_off_cfg, True), "")
        self.assertIn(
            "轻微漂移",
            build_attention_drift_block_for_chat(group_off_cfg, False, locale="zh-CN"),
        )

        nested_cfg = {
            "attention_drift": {
                "enabled": True,
                "group": {
                    "enabled": True,
                    "drift_level": "wild",
                    "anchor_policy": "loose",
                    "reaction_style": "lively",
                },
            }
        }
        nested_block = build_attention_drift_block_for_chat(
            nested_cfg, True, locale="zh-CN"
        )
        self.assertIn("强烈跳跃", nested_block)
        self.assertIn("宽松关联", nested_block)
        self.assertIn("活泼短反应", nested_block)

    def test_umo_group_inference(self) -> None:
        self.assertTrue(infer_is_group_from_umo("aiocqhttp:GroupMessage:123"))
        self.assertFalse(infer_is_group_from_umo("aiocqhttp:FriendMessage:456"))
        self.assertIsNone(infer_is_group_from_umo("custom:session"))


class SessionAbsenceTests(unittest.TestCase):
    def test_format_elapsed_and_five_tiers(self) -> None:
        self.assertEqual(format_elapsed(45), "45 秒")
        self.assertEqual(format_elapsed(120), "2 分钟")
        self.assertEqual(format_elapsed(125), "2 分 5 秒")
        self.assertEqual(format_elapsed(7200), "2 小时")
        self.assertEqual(format_elapsed(7500), "2 小时 5 分钟")
        self.assertEqual(format_elapsed(86400), "1 天")
        self.assertEqual(format_elapsed(90000), "1 天 1 小时")

        self.assertIsNone(classify_elapsed(None))
        self.assertIsNone(classify_elapsed(-1.0))

        t1 = build_absence_text(SHORT_GAP_SECONDS - 10, "1 小时")
        t2 = build_absence_text(HALF_DAY_SECONDS - 10, "4 小时")
        t3 = build_absence_text(DAY_SECONDS - 10, "12 小时")
        t4 = build_absence_text(MULTI_DAY_SECONDS - 10, "2 天")
        t5 = build_absence_text(MULTI_DAY_SECONDS + 2 * DAY_SECONDS, "5 天")

        self.assertIn("短间隔", t1)
        self.assertIn("数小时未互动", t2)
        self.assertIn("超过半天未互动", t3)
        self.assertIn("跨日未互动", t4)
        self.assertIn("5 天", t5)
        self.assertIn("多日未互动", t5)
        for text in (t1, t2, t3, t4, t5):
            self.assertNotIn("关机", text)
            self.assertNotIn("重启", text)
            self.assertNotIn("冒泡", text)
            self.assertNotIn("来找你玩", text)

        wrapped = wrap_absence_block("测试")
        self.assertIn("[会话时间背景]", wrapped)
        self.assertIn("自行决定", wrapped)

    def test_tracker_min_interval_repeat_rounds_and_toggle(self) -> None:
        tracker = SessionAbsenceTracker()
        cfg = {
            "session_absence": {
                "enabled": True,
                "min_interval_seconds": 3600.0,
                "repeat_rounds": 2,
            }
        }

        # First-ever request has no prior timestamp -> no injection.
        self.assertEqual(tracker.process_request("u1", cfg, current_ts=1000.0), "")
        # Too short (30m < 1h) -> no injection.
        self.assertEqual(tracker.process_request("u1", cfg, current_ts=2800.0), "")
        # Silent 5 days (>= 1h) -> injects multi-day reunion tier and arms 2-round suppression.
        block = tracker.process_request("u1", cfg, current_ts=2800.0 + 5 * 86400.0)
        self.assertIn("5 天", block)

        # Next 2 rounds are suppressed even if spaced >= 1h apart.
        self.assertEqual(
            tracker.process_request(
                "u1", cfg, current_ts=2800.0 + 5 * 86400.0 + 4000.0
            ),
            "",
        )
        self.assertEqual(
            tracker.process_request(
                "u1", cfg, current_ts=2800.0 + 5 * 86400.0 + 8000.0
            ),
            "",
        )

        # After repeat_rounds exhausted, another >=1h silence triggers again.
        block2 = tracker.process_request(
            "u1", cfg, current_ts=2800.0 + 5 * 86400.0 + 8000.0 + 4000.0
        )
        self.assertIn("短间隔", block2)

        # mark_seen resets silence without triggering injection.
        base_ts = 2800.0 + 5 * 86400.0 + 12000.0
        tracker.mark_seen("u1", current_ts=base_ts + 7200.0)
        self.assertEqual(
            tracker.process_request("u1", cfg, current_ts=base_ts + 7260.0), ""
        )

        # Disabled toggle suppresses injection.
        off_cfg = {"session_absence": {"enabled": False}}
        self.assertEqual(
            tracker.process_request("u1", off_cfg, current_ts=base_ts + 500000.0), ""
        )

    def test_storage_last_seen_persistence_and_migration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            conn = sqlite3.connect(str(db_path))
            conn.execute(
                """
                CREATE TABLE session_profiles (
                    umo TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    intimacy REAL NOT NULL DEFAULT 0.2,
                    last_proactive_at REAL NOT NULL DEFAULT 0.0,
                    proactive_count_today INTEGER NOT NULL DEFAULT 0,
                    proactive_date TEXT NOT NULL DEFAULT '',
                    pending_mentions TEXT NOT NULL DEFAULT '[]',
                    impression_summary TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT INTO session_profiles (umo, updated_at) VALUES (?, ?)",
                ("qq:GroupMessage:1001", 100.0),
            )
            conn.commit()
            conn.close()

            storage = ResidentStorage(db_path)
            storage.init_db_sync()
            storage.batch_update_last_seen_sync(
                {
                    "qq:GroupMessage:1001": 12345.0,
                    "qq:FriendMessage:2002": 23456.0,
                }
            )
            loaded = storage.load_session_last_seen_sync()
            self.assertEqual(loaded["qq:GroupMessage:1001"], 12345.0)
            self.assertEqual(loaded["qq:FriendMessage:2002"], 23456.0)

            storage.upsert_session_profile_sync(
                SessionProfile(umo="qq:GroupMessage:1001", impression_summary="熟人")
            )
            loaded_after = storage.load_session_last_seen_sync()
            self.assertEqual(loaded_after["qq:GroupMessage:1001"], 12345.0)


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_proactive_speech_includes_drift_and_refreshes_last_seen(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = ResidentStorage(Path(tmp) / "proactive.db")
            await storage.init_db()
            umo = "qq:GroupMessage:555"
            await storage.set_session_enabled(umo, True)

            tracker = SessionAbsenceTracker()
            tracker.load_from_map({umo: time.time() - 5 * 86400.0})

            chat = FakeProvider(["突然想到今天看到一只超胖的橘猫"])
            ctx = FakeContext(providers={"chat": chat})
            cfg = {
                "providers": {"chat_provider_id": "chat"},
                "social": {"group_cooldown_minutes": 0, "daily_proactive_limit": -1},
                "attention_drift": {"enabled": True},
                "debug": {"dry_run": False},
            }
            coupler = InteractionCoupler(ctx, cfg, storage, absence_tracker=tracker)
            saved = install_fake_astrbot_event()
            try:
                _, _, handled = await coupler.deliver_proactive(
                    umo=umo,
                    state=HomeostasisState(),
                    decision=DecisionOutput(want_to_talk=True, target_umo=umo),
                    recent_logs=[],
                )
            finally:
                restore_modules(saved)

            self.assertTrue(handled)
            self.assertIn("注意力漂移风格", chat.calls[0]["system_prompt"])
            # Proactive delivery refreshed last_seen, so immediate reply does not fire absence.
            self.assertEqual(tracker.process_request(umo, cfg), "")

            cfg_off = {
                "providers": {"chat_provider_id": "chat"},
                "social": {"group_cooldown_minutes": 0, "daily_proactive_limit": -1},
                "attention_drift": {"enabled": False},
            }
            chat_off = FakeProvider(["嗯，没事"])
            ctx_off = FakeContext(providers={"chat": chat_off})
            coupler_off = InteractionCoupler(ctx_off, cfg_off, storage)
            await coupler_off.generate_proactive_text(
                umo=umo,
                state=HomeostasisState(),
                decision=DecisionOutput(want_to_talk=True, target_umo=umo),
                recent_logs=[],
            )
            self.assertNotIn("注意力漂移风格", chat_off.calls[0]["system_prompt"])

    async def test_loop_flushes_dirty_last_seen_on_tick_and_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = ResidentStorage(Path(tmp) / "loop_flush.db")
            await storage.init_db()
            tracker = SessionAbsenceTracker()
            tracker.process_request("qq:GroupMessage:888", {}, current_ts=5000.0)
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
                offline_tracker=tracker,
            )
            await loop.start()
            await loop.run_once(force_wake=True)
            saved = await storage.load_session_last_seen()
            self.assertEqual(saved["qq:GroupMessage:888"], 5000.0)

            tracker.process_request("qq:GroupMessage:888", {}, current_ts=5010.0)
            await loop.stop()
            saved2 = await storage.load_session_last_seen()
            self.assertEqual(saved2["qq:GroupMessage:888"], 5010.0)

    def test_main_plugin_on_llm_request_toggles_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "plugin_data"
            data_dir.mkdir(parents=True, exist_ok=True)
            main_mod, cleanup = _load_plugin_module(data_dir)
            try:

                class FakeEvent:
                    def __init__(self, umo: str, is_private: bool = False) -> None:
                        self.unified_msg_origin = umo
                        self.message_str = "在吗在吗，来找你玩了"
                        self._is_private = is_private

                    def is_private_chat(self) -> bool:
                        return self._is_private

                class FakeReq:
                    def __init__(self) -> None:
                        self.system_prompt = "BASE"
                        self.extra_user_content_parts: list = []

                group_umo = "qq:GroupMessage:1001"
                blocked_umo = "qq:GroupMessage:999"

                # Seed a 5-day quiet session in SQLite.
                seed_storage = ResidentStorage(data_dir / "resident_consciousness.db")
                seed_storage.init_db_sync()
                seed_storage.batch_update_last_seen_sync(
                    {group_umo: time.time() - 5 * 86400.0}
                )

                async def _run() -> None:
                    # 1. Default config: both features enabled by default.
                    plugin = main_mod.ResidentConsciousnessPlugin(
                        context=object(),
                        config={"social": {"blocked_umos": [blocked_umo]}},
                    )
                    plugin.loop.state.location = "客厅"
                    plugin.loop.state.current_action = "看书"
                    req_group = FakeReq()
                    await plugin.on_llm_request(
                        FakeEvent(group_umo, is_private=False), req_group
                    )
                    self.assertIn("[后台生活背景音", req_group.system_prompt)
                    self.assertIn("注意力漂移风格", req_group.system_prompt)
                    self.assertIn("活跃联想", req_group.system_prompt)
                    self.assertEqual(len(req_group.extra_user_content_parts), 1)
                    injected = str(req_group.extra_user_content_parts[0])
                    self.assertIn("5 天", injected)
                    self.assertNotIn("关机", injected)

                    # Blacklisted UMO receives neither drift nor session absence.
                    req_blocked = FakeReq()
                    await plugin.on_llm_request(
                        FakeEvent(blocked_umo, is_private=False), req_blocked
                    )
                    self.assertEqual(req_blocked.system_prompt, "BASE")
                    self.assertEqual(req_blocked.extra_user_content_parts, [])

                    # 2. Disabling passive state injection keeps both new features active.
                    plugin.config = {
                        "social": {
                            "blocked_umos": [blocked_umo],
                            "enable_passive_state_injection": False,
                        }
                    }
                    private_umo = "qq:FriendMessage:2002"
                    plugin.absence_tracker.load_from_map(
                        {private_umo: time.time() - 4 * 3600.0}
                    )
                    req_priv = FakeReq()
                    await plugin.on_llm_request(
                        FakeEvent(private_umo, is_private=True), req_priv
                    )
                    self.assertNotIn("[后台生活背景音", req_priv.system_prompt)
                    self.assertIn("轻微漂移", req_priv.system_prompt)
                    self.assertEqual(len(req_priv.extra_user_content_parts), 1)
                    self.assertIn("4 小时", str(req_priv.extra_user_content_parts[0]))

                    # 3. Individual feature toggles disable each feature independently.
                    plugin.config = {
                        "attention_drift": {"enabled": False},
                        "session_absence": {"enabled": False},
                    }
                    plugin.absence_tracker.load_from_map(
                        {"qq:GroupMessage:3003": time.time() - 5 * 86400.0}
                    )
                    req_off = FakeReq()
                    await plugin.on_llm_request(
                        FakeEvent("qq:GroupMessage:3003", is_private=False), req_off
                    )
                    self.assertNotIn("注意力漂移风格", req_off.system_prompt)
                    self.assertEqual(req_off.extra_user_content_parts, [])

                    await plugin.terminate()
                    persisted = await plugin.storage.load_session_last_seen()
                    self.assertIn(group_umo, persisted)
                    self.assertIn(private_umo, persisted)

                asyncio.run(_run())
            finally:
                cleanup()


if __name__ == "__main__":
    unittest.main()
