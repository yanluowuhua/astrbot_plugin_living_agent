"""The model owns the first scene; outages never produce fictional life logs."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from core.consciousness import ConsciousnessLoop
from core.homeostasis import HomeostasisEngine
from core.interaction import InteractionCoupler
from core.models import HomeostasisState, LifeLogEntry, now_ts
from core.perception import BystanderBuffer
from core.storage import ResidentStorage

from tests.test_m2_m3 import FakeContext


class InitializationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = ResidentStorage(Path(self.tmp.name) / "initial.db")
        await self.storage.init_db()
        self.config = {
            "external": {"enabled": False},
            "reflect": {"enabled": False},
            "debug": {"dry_run": True},
        }
        self.provider = SimpleNamespace(
            text_chat=AsyncMock(side_effect=RuntimeError("unavailable"))
        )
        self.context = FakeContext({"small": self.provider})
        self.context.persona_manager = SimpleNamespace(
            get_default_persona_v3=AsyncMock(
                return_value={
                    "name": "灯塔守望者",
                    "prompt": "你住在海边灯塔，夜间检查航标并记录潮汐。",
                }
            )
        )
        self.loop = ConsciousnessLoop(
            self.context,
            self.config,
            self.storage,
            HomeostasisEngine(self.config),
            BystanderBuffer(),
            InteractionCoupler(self.context, self.config, self.storage),
        )
        self.addAsyncCleanup(self.loop.stop)

    def payload(self) -> dict:
        return {
            "location": "灯塔顶层",
            "current_action": "检查航标灯",
            "inner_thought": "潮汐正在上涨。",
            "duration_minutes": 30,
            "sleep_mode": False,
            "initial_state": {
                "energy": 0.63,
                "social_battery": 0.4,
                "boredom": 0.1,
                "valence": -0.1,
                "arousal": 0.7,
            },
        }

    async def test_outage_from_first_tick_keeps_empty_state_and_no_history(
        self,
    ) -> None:
        self.assertFalse(await self.loop.run_once())
        self.assertFalse(self.loop.state.is_initialized)
        self.assertEqual(self.loop.state.location, "")
        self.assertEqual(self.loop.state.current_action, "")
        self.assertEqual(self.loop.state.awake_since, 0)
        self.assertEqual(await self.storage.get_recent_life_logs(), [])
        self.assertEqual(await self.storage.get_recent_daily_memories(), [])
        self.assertGreater(self.loop.state.next_wake_at, now_ts())
        self.assertFalse(await self.loop.run_once())
        self.assertEqual(self.provider.text_chat.await_count, 1)
        with self.storage._connect() as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM state_snapshots").fetchone()[0], 0
            )

    async def test_success_generates_scene_and_all_initial_values_from_full_persona(
        self,
    ) -> None:
        self.provider.text_chat.side_effect = None
        self.provider.text_chat.return_value = SimpleNamespace(
            completion_text=json.dumps(self.payload()), usage=None
        )
        self.assertTrue(await self.loop.run_once())
        self.assertTrue(self.loop.state.is_initialized)
        self.assertEqual(self.loop.state.location, "灯塔顶层")
        self.assertEqual(self.loop.state.current_action, "检查航标灯")
        for key, value in self.payload()["initial_state"].items():
            self.assertEqual(getattr(self.loop.state, key), value)
        prompt = self.provider.text_chat.call_args.kwargs["prompt"]
        self.assertIn("你住在海边灯塔，夜间检查航标并记录潮汐。", prompt)
        self.assertNotIn("[体感]", prompt)
        logs = await self.storage.get_recent_life_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].inner_thought, "潮汐正在上涨。")
        loaded = await self.storage.load_state()
        self.assertEqual(loaded.location, "灯塔顶层")
        # A later outage must preserve the real scene and never append filler.
        self.provider.text_chat.side_effect = RuntimeError("offline again")
        self.assertFalse(await self.loop.run_once(force_wake=True))
        self.assertEqual(self.loop.state.location, "灯塔顶层")
        self.assertEqual(len(await self.storage.get_recent_life_logs()), 1)

    async def test_invalid_initial_output_never_partially_initializes(self) -> None:
        variants = ["", "not json", "{}"]
        for key in ("location", "current_action", "initial_state"):
            item = self.payload()
            del item[key]
            variants.append(json.dumps(item))
        item = self.payload()
        item["initial_state"]["energy"] = 2
        variants.append(json.dumps(item))
        self.provider.text_chat.side_effect = None
        for raw in variants:
            self.provider.text_chat.return_value = SimpleNamespace(
                completion_text=raw, usage=None
            )
            with self.subTest(raw=raw):
                self.assertFalse(await self.loop.run_once(force_wake=True))
                self.assertFalse(self.loop.state.is_initialized)
                self.assertEqual(self.loop.state.energy, 0.8)
                self.assertEqual(await self.storage.get_recent_life_logs(), [])

    async def test_legacy_factory_state_resets_but_genuine_zero_token_state_survives(
        self,
    ) -> None:
        legacy = HomeostasisState(
            location="卧室书桌前", current_action="刚清醒过来，发呆放空", energy=0
        )
        await self.storage.save_state(legacy)
        await self.storage.append_life_log(
            LifeLogEntry(
                location=legacy.location,
                action=legacy.current_action,
                inner_thought="脑子卡了一下，先继续发呆。",
            )
        )
        self.assertFalse((await self.storage.load_state()).is_initialized)
        self.assertEqual(len(await self.storage.get_recent_life_logs()), 1)
        await self.storage.save_state(legacy)
        await self.storage.append_life_log(
            LifeLogEntry(
                location=legacy.location,
                action=legacy.current_action,
                inner_thought="今天想看海。",
                token_cost=0,
            )
        )
        loaded = await self.storage.load_state()
        self.assertTrue(loaded.is_initialized)
        self.assertEqual(loaded.current_action, legacy.current_action)


if __name__ == "__main__":
    unittest.main()
