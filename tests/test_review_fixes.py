"""Regression coverage for deferred replies, concurrent delivery, and page APIs."""

from __future__ import annotations

import asyncio
import copy
import json
import sys
import tempfile
import types
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from core.interaction import InteractionCoupler
from core.models import (
    AgentSelfProfile,
    DecisionOutput,
    HomeostasisState,
    LifeLogEntry,
    now_ts,
)
from core.storage import ResidentStorage

from tests.test_attention_and_offline import _load_plugin_module
from tests.test_m2_m3 import FakeContext, install_fake_astrbot_event, restore_modules

UMO = "qq:GroupMessage:review"


class DeliveryRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = ResidentStorage(Path(self.tmp.name) / "review.db")
        await self.storage.init_db()
        await self.storage.set_session_enabled(UMO, True)
        self.config = {
            "debug": {"dry_run": False},
            "social": {"group_cooldown_minutes": 0},
        }
        self.coupler = InteractionCoupler(None, self.config, self.storage)
        self.coupler._send_and_sync = AsyncMock(return_value=True)

    async def test_new_mentions_survive_generation_and_queue_truncation(self) -> None:
        await self.storage.append_pending_mention(UMO, "same text")
        started, resume = asyncio.Event(), asyncio.Event()

        async def generate(**kwargs):
            started.set()
            await resume.wait()
            return "answer", 10

        self.coupler.generate_proactive_text = generate
        task = asyncio.create_task(
            self.coupler.deliver_proactive(
                UMO, HomeostasisState(), DecisionOutput(), [], force_reply=True
            )
        )
        await started.wait()
        # Overflow the bounded queue, including repeated identical text.
        for _ in range(7):
            await self.storage.append_pending_mention(UMO, "same text")
        resume.set()
        _, _, delivered = await task
        self.assertTrue(delivered)
        profile = await self.storage.get_session_profile(UMO)
        self.assertEqual(profile.pending_mentions, ["same text"] * 5)
        self.assertEqual(profile.proactive_count_today, 1)
        self.assertGreater(profile.last_proactive_at, 0)

    async def test_mute_during_generation_cancels_send(self) -> None:
        await self.storage.append_pending_mention(UMO, "old")

        async def generate(**kwargs):
            await self.storage.set_session_enabled(UMO, False)
            await self.storage.append_pending_mention(UMO, "new")
            return "answer", 10

        self.coupler.generate_proactive_text = generate
        result = await self.coupler.deliver_proactive(
            UMO, HomeostasisState(), DecisionOutput(), [], force_reply=True
        )
        self.assertFalse(result[2])
        self.coupler._send_and_sync.assert_not_awaited()
        profile = await self.storage.get_session_profile(UMO)
        self.assertFalse(profile.enabled)
        self.assertEqual(profile.pending_mentions, ["old", "new"])

    async def test_mute_during_send_is_not_overwritten_and_only_snapshot_is_consumed(
        self,
    ) -> None:
        await self.storage.append_pending_mention(UMO, "old")
        self.coupler.generate_proactive_text = AsyncMock(return_value=("answer", 10))

        async def send(*args):
            await self.storage.set_session_enabled(UMO, False)
            await self.storage.append_pending_mention(UMO, "new")
            return True

        self.coupler._send_and_sync = send
        await self.coupler.deliver_proactive(
            UMO, HomeostasisState(), DecisionOutput(), [], force_reply=True
        )
        profile = await self.storage.get_session_profile(UMO)
        self.assertFalse(profile.enabled)
        self.assertEqual(profile.pending_mentions, ["new"])
        self.assertEqual(profile.proactive_count_today, 1)

    async def test_no_new_mentions_clears_handled_snapshot(self) -> None:
        await self.storage.append_pending_mention(UMO, "old")
        self.coupler.generate_proactive_text = AsyncMock(return_value=("answer", 10))
        await self.coupler.deliver_proactive(
            UMO, HomeostasisState(), DecisionOutput(), [], force_reply=True
        )
        self.assertEqual(
            (await self.storage.get_session_profile(UMO)).pending_mentions, []
        )

    async def test_disabling_sends_during_generation_cancels_delivery(self) -> None:
        for change in ("dry_run", "daily_limit", "enabled"):
            with self.subTest(change=change):
                self.config.update(
                    enabled=True,
                    debug={"dry_run": False},
                    social={"group_cooldown_minutes": 0},
                )

                async def generate(**kwargs):
                    if change == "dry_run":
                        self.config["debug"]["dry_run"] = True
                    elif change == "daily_limit":
                        self.config["social"]["daily_proactive_limit"] = 0
                    else:
                        self.config["enabled"] = False
                    return "answer", 10

                self.coupler.generate_proactive_text = generate
                self.assertFalse(
                    (
                        await self.coupler.deliver_proactive(
                            UMO,
                            HomeostasisState(),
                            DecisionOutput(),
                            [],
                            force_reply=True,
                        )
                    )[2]
                )
        self.coupler._send_and_sync.assert_not_awaited()

    async def test_mute_between_bubbles_stops_remaining_sends(self) -> None:
        saved = install_fake_astrbot_event()
        self.addCleanup(restore_modules, saved)
        context = FakeContext()

        async def send(umo, chain):
            context.sent.append((umo, chain.content))
            await self.storage.set_session_enabled(umo, False)
            return True

        context.send_message = send
        self.config["social"]["bubble_delay_seconds"] = 0
        coupler = InteractionCoupler(context, self.config, self.storage)
        await coupler._send_and_sync(UMO, "first|||second|||third")
        self.assertEqual(context.sent, [(UMO, "first")])


class PluginRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        module, cleanup = _load_plugin_module(Path(self.tmp.name))
        self.addCleanup(cleanup)
        self.routes = {}

        def register(route, handler, methods, desc):
            for method in methods:
                self.routes[method, route] = handler

        self.plugin = module.ResidentConsciousnessPlugin(
            types.SimpleNamespace(register_web_api=register),
            {
                "enabled": True,
                "external": {"enabled": False},
                "reflect": {"enabled": False},
            },
        )
        self.addAsyncCleanup(self.plugin.terminate)
        await self.plugin._ensure_boot_sync()
        self.api = self.plugin.page_api

    async def test_dry_run_and_disabled_sends_allow_normal_replies(self) -> None:
        for dry_run, daily_limit, stopped in (
            (True, 3, False),
            (False, 0, False),
            (False, 3, True),
        ):
            for sleeping in (False, True):
                with self.subTest(
                    dry_run=dry_run, daily_limit=daily_limit, sleeping=sleeping
                ):
                    self.plugin.config.update(
                        debug={"dry_run": dry_run},
                        social={"daily_proactive_limit": daily_limit},
                    )
                    self.plugin.loop.state.is_sleeping = sleeping
                    self.plugin.loop.state.location = "客厅"
                    self.plugin.loop.state.current_action = "看书"
                    self.plugin.loop.state.energy = 0.05
                    event = types.SimpleNamespace(
                        unified_msg_origin=UMO,
                        message_str="@bot hello",
                        is_at_or_wake_command=True,
                        get_sender_id=lambda: "u1",
                        get_sender_name=lambda: "user",
                        get_group_id=lambda: "review",
                        is_admin=lambda: False,
                        stop_event=unittest.mock.Mock(),
                    )
                    await self.plugin.on_bystander_message(event)
                    self.assertEqual(event.stop_event.called, stopped)
                    profile = await self.plugin.storage.get_session_profile(UMO)
                    self.assertEqual(bool(profile.pending_mentions), stopped)
                    await self.plugin.storage.clear_pending_mentions(UMO)

    async def test_every_declared_route_is_registered_and_gets_real_data(self) -> None:
        self.plugin.loop.state.location = "客厅"
        self.plugin.loop.state.current_action = "看书"
        await self.plugin.storage.append_life_log(
            LifeLogEntry(
                action="actual action", inner_thought="actual thought", token_cost=17
            )
        )
        await self.plugin.storage.sample_state(self.plugin.loop.state)
        await self.plugin.storage.save_self_profile(
            AgentSelfProfile(evolved_traits="actual trait")
        )
        for action in self.api.actions.values():
            method, path = action["method"], action["path"]
            with self.subTest(method=method, path=path):
                self.assertIn(
                    (method, f"/astrbot_plugin_living_agent/{path}"), self.routes
                )
                if method == "GET":
                    self.assertIsInstance(await self.api.read(path, {}), dict)
        canvas = await self.api.read("canvas", {})
        self.assertEqual(canvas["logs"][0]["action"], "actual action")
        self.assertEqual(canvas["stats"]["tokens"], 17)
        self.assertTrue(canvas["state_series"])
        self.assertEqual(canvas["evolution"]["changes"][0]["after"], "actual trait")
        overview = await self.api.read("overview", {})
        self.assertEqual(overview["today"]["moments"], 1)
        self.assertEqual(overview["state"]["inner_thought"], "actual thought")

    async def test_native_dispatch_and_validation_envelope(self) -> None:
        web = types.ModuleType("astrbot.api.web")
        web.request = types.SimpleNamespace(
            query={}, json=AsyncMock(return_value={"config": {"enabled": "bad"}})
        )
        with patch.dict(sys.modules, {"astrbot.api.web": web}):
            result = await self.routes["GET", "/astrbot_plugin_living_agent/overview"]()
            self.assertEqual(result["status"], "ok")
            self.assertIn("state", result["data"])
            result = await self.routes[
                "POST", "/astrbot_plugin_living_agent/config/save"
            ]()
            self.assertEqual(result["status"], "error")
        self.assertTrue(self.plugin.config["enabled"])

    async def test_empty_canvas_does_not_invent_history_or_mood(self) -> None:
        for selected in (date.today(), date.today() - timedelta(days=1)):
            with self.subTest(day=selected):
                canvas = await self.api.read("canvas", {"date": selected.isoformat()})
                self.assertEqual(canvas["logs"], [])
                self.assertIsNone(canvas["memory"])
                self.assertEqual(canvas["state_series"], [])
                self.assertEqual(canvas["sleep_spans"], [])
                self.assertEqual(canvas["evolution"]["changes"], [])
                self.assertEqual(canvas["milestones"], [])
                self.assertEqual(canvas["mood"]["label"], "")
                self.assertEqual(canvas["mood"]["palette"], [])
                self.assertEqual(canvas["stats"]["moments"], 0)

    async def test_uninitialized_plugin_does_not_inject_or_record_factory_life(
        self,
    ) -> None:
        self.plugin.config["debug"] = {"dry_run": False}
        self.plugin.loop.state.energy = 0.05
        event = types.SimpleNamespace(
            unified_msg_origin=UMO,
            message_str="@bot hello",
            is_at_or_wake_command=True,
            get_sender_id=lambda: "u1",
            get_sender_name=lambda: "user",
            get_group_id=lambda: "review",
            is_admin=lambda: False,
            stop_event=unittest.mock.Mock(),
        )
        await self.plugin.on_bystander_message(event)
        event.stop_event.assert_not_called()
        req = types.SimpleNamespace(system_prompt="BASE", extra_user_content_parts=[])
        await self.plugin.on_llm_request(event, req)
        self.assertNotIn("后台生活背景音", req.system_prompt)
        self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])
        self.assertEqual(
            (await self.plugin.storage.get_session_profile(UMO)).pending_mentions, []
        )
        overview = await self.api.read("overview", {})
        self.assertFalse(overview["state"]["initialized"])
        self.assertEqual(overview["state"]["mood_label"], "待初始化")
        self.assertEqual(overview["trail"], [])

    async def test_log_filter_pagination_delete_and_prune(self) -> None:
        storage = self.plugin.storage
        for idx in range(5):
            await storage.append_life_log(
                LifeLogEntry(action=f"find {idx}", token_cost=idx, target_umo=UMO)
            )
        old_id = await storage.append_life_log(
            LifeLogEntry(created_at=now_ts() - 120 * 86400, action="old")
        )
        page = await self.api.read(
            "logs", {"keyword": "find", "umo": UMO, "page_size": 2, "page": 2}
        )
        self.assertEqual(page["total"], 5)
        self.assertEqual(page["total_pages"], 3)
        self.assertEqual(len(page["logs"]), 2)
        self.assertEqual(page["meta"]["total_tokens"], 10)
        preview = await self.api.read("logs/prune-preview", {"days": 90})
        self.assertEqual(preview["count"], 1)
        result = await self.api.write("logs/prune", {"days": 90})
        self.assertEqual(result["deleted"], 1)
        with self.assertRaises(ValueError):
            await self.api.write("logs/delete", {"id": old_id})
        self.assertEqual(
            (await self.api.write("logs/delete", {"id": page["logs"][0]["id"]}))[
                "deleted"
            ],
            1,
        )

    async def test_settings_validation_persistence_and_blacklist(self) -> None:
        self.plugin._save_config_if_supported = unittest.mock.Mock()
        result = await self.api.write(
            "config/save",
            {
                "config": {
                    "debug": {"dry_run": False},
                    "social": {"blocked_umos": [UMO]},
                }
            },
        )
        self.plugin._save_config_if_supported.assert_called_once()
        self.assertFalse(result["config"]["debug"]["dry_run"])
        self.assertTrue(self.plugin.is_session_blocked(UMO))
        self.assertFalse((await self.plugin.storage.get_session_profile(UMO)).enabled)
        await self.api.write("config/reset", {"group": "social"})
        self.assertFalse(self.plugin.is_session_blocked(UMO))
        self.assertTrue((await self.plugin.storage.get_session_profile(UMO)).enabled)
        before = json.dumps(self.plugin.config, sort_keys=True)
        for config in (
            {"schedule": {"tick_interval_seconds": 0}},
            {
                "schedule": {
                    "min_wake_interval_minutes": 100,
                    "max_wake_interval_minutes": 5,
                }
            },
            {"external": {"weather_latitude": float("nan")}},
        ):
            with self.assertRaises(ValueError):
                await self.api.write("config/save", {"config": config})
            self.assertEqual(json.dumps(self.plugin.config, sort_keys=True), before)

    async def test_save_failure_restores_configuration(self) -> None:
        self.plugin._save_config_if_supported = unittest.mock.Mock(
            side_effect=OSError("disk full")
        )
        before = copy.deepcopy(dict(self.plugin.config))
        with self.assertRaises(OSError):
            await self.api.write("config/save", {"config": {"enabled": False}})
        self.assertEqual(self.plugin.config, before)

    async def test_loop_controls_and_manual_actions(self) -> None:
        loop = self.plugin.loop
        loop.run_once = AsyncMock(return_value=True)
        loop.reflect_now = AsyncMock(return_value=False)
        self.assertTrue((await self.api.write("actions/tick", {}))["woke"])
        with self.assertRaises(ValueError):
            await self.api.write("actions/reflect", {})
        self.assertTrue((await self.api.write("actions/loop/start", {}))["running"])
        self.assertFalse((await self.api.write("actions/loop/stop", {}))["running"])
        await self.api.write("config/save", {"config": {"enabled": False}})
        with self.assertRaises(ValueError):
            await self.api.write("actions/loop/start", {})

    async def test_historical_dates_and_samples_are_not_fabricated(self) -> None:
        yesterday = date.today() - timedelta(days=1)
        stamp = datetime.combine(yesterday, time(12)).timestamp()
        await self.plugin.storage.append_life_log(
            LifeLogEntry(created_at=stamp, action="yesterday")
        )
        canvas = await self.api.read("canvas", {"date": yesterday.isoformat()})
        self.assertEqual(canvas["state_series"], [])
        self.assertEqual(canvas["logs"][0]["action"], "yesterday")
        self.assertEqual(canvas["next_date"], date.today().isoformat())
        self.assertIsNone(canvas["memory"])
        with self.assertRaises(ValueError):
            await self.api.read(
                "canvas", {"date": (date.today() + timedelta(days=1)).isoformat()}
            )

    async def test_state_sampling_interval_retention_and_disable(self) -> None:
        storage = self.plugin.storage
        state = self.plugin.loop.state
        clock_module = sys.modules[storage.__module__]
        with patch.object(clock_module, "now_ts", return_value=1000):
            await storage.sample_state(state, interval_minutes=5, retention_days=1)
        with patch.object(clock_module, "now_ts", return_value=1100):
            state.energy = 0.3
            await storage.sample_state(state, interval_minutes=5, retention_days=1)
        with storage._connect() as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM state_snapshots").fetchone()[0], 1
            )
        with patch.object(clock_module, "now_ts", return_value=100000):
            await storage.sample_state(state, interval_minutes=5, retention_days=1)
        with storage._connect() as conn:
            rows = conn.execute("SELECT * FROM state_snapshots").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["ts"], 100000)
            self.assertEqual(json.loads(rows[0]["state"])["energy"], 0.3)
        with patch.object(clock_module, "now_ts", return_value=200000):
            await storage.sample_state(state, interval_minutes=0, retention_days=1)
        with storage._connect() as conn:
            self.assertEqual(
                conn.execute("SELECT MAX(ts) FROM state_snapshots").fetchone()[0],
                100000,
            )


if __name__ == "__main__":
    unittest.main()
