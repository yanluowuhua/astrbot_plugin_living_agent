"""Reflection retries preserve real memories and never synthesize diary content."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from core.models import HomeostasisState, LifeLogEntry
from core.reflection import ReflectionEngine
from core.storage import ResidentStorage

from tests.test_m5 import FakeContext, ScriptedProvider


class ReflectionRetryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = ResidentStorage(Path(self.tmp.name) / "retry.db")
        await self.storage.init_db()
        self.local_dt = datetime.now().replace(hour=23, minute=59, second=59)
        self.day = self.local_dt.date().isoformat()
        self.state = HomeostasisState(location="塔楼", current_action="读书")
        await self.storage.append_life_log(
            LifeLogEntry(
                created_at=self.local_dt.replace(hour=12).timestamp(),
                action="读书",
                inner_thought="这段写得真好。",
            )
        )
        self.provider = ScriptedProvider([])
        self.provider.fail = True
        self.config = {"reflect": {"enabled": True, "max_retries": 2}}
        self.engine = ReflectionEngine(
            FakeContext(self.provider), self.config, self.storage
        )

    async def attempt(self, timestamp: float, engine=None, force=False) -> bool:
        with patch("core.reflection.now_ts", return_value=timestamp):
            return await (engine or self.engine).reflect_now(
                self.state, self.local_dt, force=force
            )

    async def assert_no_synthetic_records(self) -> None:
        self.assertIsNone(await self.storage.get_daily_memory(self.day))
        self.assertEqual(len(await self.storage.get_recent_life_logs()), 1)
        self.assertEqual(await self.storage.list_life_memories(), [])
        self.assertTrue((await self.storage.load_self_profile()).is_empty())

    async def test_retry_delay_cap_and_restart_persistence(self) -> None:
        self.assertFalse(await self.attempt(1000))
        self.assertFalse(await self.attempt(1299))
        self.assertEqual(len(self.provider.calls), 1)
        restarted = ReflectionEngine(
            FakeContext(self.provider),
            self.config,
            ResidentStorage(self.storage.db_path),
        )
        self.assertFalse(await self.attempt(1300, restarted))
        self.assertFalse(await self.attempt(1600, restarted))
        self.assertFalse(await self.attempt(10000, restarted))
        self.assertEqual(len(self.provider.calls), 3)  # Initial attempt plus 2 retries.
        await self.assert_no_synthetic_records()

    async def test_recovery_saves_only_the_successful_diary(self) -> None:
        self.assertFalse(await self.attempt(1000))
        self.provider.fail = False
        self.provider.responses = [json.dumps({"daily_memory": "今天在塔楼读完一章。"})]
        self.assertTrue(await self.attempt(1300))
        self.assertEqual(
            (await self.storage.get_daily_memory(self.day)).summary,
            "今天在塔楼读完一章。",
        )
        self.assertEqual(len(await self.storage.get_recent_life_logs()), 2)
        self.assertFalse(await self.attempt(1600))
        self.assertEqual(len(self.provider.calls), 2)

    async def test_zero_retries_and_manual_budget_reset(self) -> None:
        self.config["reflect"]["max_retries"] = 0
        self.assertFalse(await self.attempt(1000))
        self.assertFalse(await self.attempt(2000))
        self.assertEqual(len(self.provider.calls), 1)
        self.assertFalse(await self.attempt(2000, force=True))
        self.assertEqual(len(self.provider.calls), 2)
        self.assertFalse(await self.attempt(3000))
        self.assertEqual(len(self.provider.calls), 2)
        await self.assert_no_synthetic_records()

    async def test_failed_manual_overwrite_preserves_existing_memory(self) -> None:
        await self.storage.upsert_daily_memory(self.day, "原有有效日记")
        self.assertFalse(await self.attempt(1000, force=True))
        self.assertEqual(
            (await self.storage.get_daily_memory(self.day)).summary, "原有有效日记"
        )
        self.assertEqual(len(await self.storage.get_recent_life_logs()), 1)

    async def test_empty_invalid_and_missing_summary_outputs_fail(self) -> None:
        self.provider.fail = False
        for raw in (
            "",
            "not JSON",
            "{}",
            '{"daily_memory": ""}',
            '{"daily_memory": {}}',
        ):
            with self.subTest(raw=raw):
                self.provider.responses = [raw]
                self.assertFalse(await self.attempt(1000, force=True))
                await self.assert_no_synthetic_records()

    async def test_no_provider_consumes_retry_budget_without_writing_memory(
        self,
    ) -> None:
        self.engine.context = None
        self.assertFalse(await self.attempt(1000))
        self.assertFalse(await self.attempt(1300))
        await self.assert_no_synthetic_records()

    async def test_failed_map_or_reduce_never_commits_partial_evolution(self) -> None:
        for idx in range(6):
            await self.storage.append_life_log(
                LifeLogEntry(
                    created_at=self.local_dt.replace(hour=13, minute=idx).timestamp(),
                    action=f"事件 {idx}",
                    location="塔楼",
                )
            )
        self.config["reflect"]["chunk_max_items"] = 3
        self.provider.fail = False
        self.provider.responses = ["invalid chunk"]
        self.assertFalse(await self.attempt(1000, force=True))
        self.assertIsNone(await self.storage.get_daily_memory(self.day))
        self.assertEqual(len(self.provider.calls), 1)
        candidate = json.dumps(
            {
                "chunk_summary": "模型生成的阶段回顾",
                "life_memories": [{"content": "候选印记"}],
            }
        )
        self.provider.responses = [candidate] * 3 + ["invalid merge"]
        self.assertFalse(await self.attempt(1300, force=True))
        self.assertIsNone(await self.storage.get_daily_memory(self.day))
        self.assertEqual(await self.storage.list_life_memories(), [])
        self.assertTrue((await self.storage.load_self_profile()).is_empty())

    async def test_max_retries_config_is_validated_by_settings_schema(self) -> None:
        from core.page_api import PluginPageApi

        spec = {"type": "int"}
        for invalid in (-1, 21, True, "3"):
            with self.assertRaises(ValueError):
                PluginPageApi._validate_value("max_retries", invalid, spec)
        PluginPageApi._validate_value("max_retries", 0, spec)


if __name__ == "__main__":
    unittest.main()
