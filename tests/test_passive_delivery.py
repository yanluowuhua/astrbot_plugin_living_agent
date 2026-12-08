"""Only actual successful passive deliveries become life anchors."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from core.models import LifeLogEntry
from core.page_api import PluginPageApi
from core.storage import ResidentStorage

from tests.test_attention_and_offline import _load_plugin_module


class PassiveDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        module, cleanup = _load_plugin_module(Path(self.tmp.name))
        self.addCleanup(cleanup)
        self.plugin = module.ResidentConsciousnessPlugin(
            None, {"external": {"enabled": False}}
        )
        self.addAsyncCleanup(self.plugin.terminate)
        self.plugin.loop.state.location = "塔楼"
        self.plugin.loop.state.current_action = "读书"
        self.event = SimpleNamespace(
            unified_msg_origin="qq:GroupMessage:send-test",
            message_str="这本书讲什么？",
            get_group_id=lambda: "send-test",
            send=AsyncMock(),
        )
        self.req = SimpleNamespace(system_prompt="BASE", extra_user_content_parts=[])
        self.message = SimpleNamespace(chain=["真实回复"], type="plain")

    async def test_generation_without_delivery_never_writes_or_uses_cooldown(
        self,
    ) -> None:
        await self.plugin.on_llm_request(self.event, self.req)
        self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])
        self.assertEqual(self.plugin._last_passive_anchor_at, {})

    async def test_success_records_once_and_preserves_original_send_result(
        self,
    ) -> None:
        original = self.event.send
        original.return_value = "adapter result"
        await self.plugin.on_llm_request(self.event, self.req)
        first_wrapper = self.event.send
        await self.plugin.on_llm_request(self.event, self.req)
        self.assertIs(self.event.send, first_wrapper)
        self.assertEqual(await self.event.send(self.message), "adapter result")
        original.assert_awaited_once_with(self.message)
        logs = await self.plugin.storage.get_recent_life_logs()
        self.assertEqual(len(logs), 1)
        self.assertIn("聊了会", logs[0].action)
        await self.plugin.on_llm_request(self.event, self.req)
        await self.event.send(self.message)
        self.assertEqual(len(await self.plugin.storage.get_recent_life_logs()), 1)

    async def test_send_exception_does_not_write_and_does_not_consume_cooldown(
        self,
    ) -> None:
        self.event.send.side_effect = RuntimeError("platform unavailable")
        await self.plugin.on_llm_request(self.event, self.req)
        with self.assertRaises(RuntimeError):
            await self.event.send(self.message)
        self.assertIsNone(self.event._rc_anchor_candidate)
        self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])
        self.assertEqual(self.plugin._last_passive_anchor_at, {})

    async def test_false_or_empty_send_never_writes(self) -> None:
        original = self.event.send
        original.return_value = False
        await self.plugin.on_llm_request(self.event, self.req)
        await self.event.send(self.message)
        original.return_value = None
        await self.event.send(SimpleNamespace(chain=[]))
        self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])

    async def test_muted_session_during_delivery_never_writes(self) -> None:
        await self.plugin.on_llm_request(self.event, self.req)
        await self.plugin._set_session_blocked(self.event.unified_msg_origin, True)
        await self.event.send(self.message)
        self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])

    async def test_streaming_records_only_after_success_and_not_on_partial_failure(
        self,
    ) -> None:
        async def consume(stream, fail=False):
            async for chunk in stream:
                # Some adapters send each streamed chunk via event.send().
                await self.event.send(chunk)
            if fail:
                raise RuntimeError("stream closing failed")

        async def stream():
            yield self.message
            self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])

        self.event.send_streaming = consume
        await self.plugin.on_llm_request(self.event, self.req)
        with self.assertRaises(RuntimeError):
            await self.event.send_streaming(stream(), fail=True)
        self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])
        self.assertEqual(self.plugin._last_passive_anchor_at, {})
        await self.plugin.on_llm_request(self.event, self.req)
        await self.event.send_streaming(stream())
        self.assertEqual(len(await self.plugin.storage.get_recent_life_logs()), 1)

    async def test_reasoning_only_stream_does_not_record_a_delivered_reply(
        self,
    ) -> None:
        async def consume(stream):
            async for _ in stream:
                pass

        async def stream():
            yield SimpleNamespace(chain=["thinking"], type="reasoning")

        self.event.send_streaming = consume
        await self.plugin.on_llm_request(self.event, self.req)
        await self.event.send_streaming(stream())
        self.assertEqual(await self.plugin.storage.get_recent_life_logs(), [])

    async def test_canvas_history_is_local_to_each_database(self) -> None:
        await self.plugin.storage.append_life_log(
            LifeLogEntry(action="本机唯一记录", inner_thought="本机想法")
        )
        await self.plugin.storage.upsert_daily_memory(
            date.today().isoformat(), "本机日记"
        )
        first = await self.plugin.page_api.read("canvas", {})
        self.assertEqual(first["logs"][0]["action"], "本机唯一记录")
        other_storage = ResidentStorage(
            Path(self.tmp.name) / "other-environment" / "resident.db"
        )
        await other_storage.init_db()
        other_api = PluginPageApi(
            SimpleNamespace(
                storage=other_storage, config={}, context=None, loop=self.plugin.loop
            )
        )
        second = await other_api.read("canvas", {})
        self.assertEqual(second["logs"], [])
        self.assertIsNone(second["memory"])
        self.assertEqual(second["milestones"], [])


if __name__ == "__main__":
    unittest.main()
