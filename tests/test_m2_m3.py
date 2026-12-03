"""Tests for M2 perception heuristics and M3/M4 consciousness pulses."""

from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path

from core.consciousness import (
    ConsciousnessLoop,
    compact_recent_actions,
    parse_decision_json,
)
from core.homeostasis import HomeostasisEngine
from core.interaction import InteractionCoupler
from core.models import (
    BystanderMessage,
    HomeostasisState,
    MindThread,
    SessionRadarSummary,
    now_ts,
)
from core.perception import BystanderBuffer, SignalClassifier, extract_keywords
from core.storage import ResidentStorage

UMO = "qq:GroupMessage:1001"


class FakeUsage:
    def __init__(self, total: int) -> None:
        self.total = total


class FakeResponse:
    def __init__(self, text: str, tokens: int = 0) -> None:
        self.completion_text = text
        self.usage = FakeUsage(tokens)


class FakeProvider:
    """Minimal provider double returning scripted completions."""

    def __init__(self, responses: list[str], token_cost: int = 0) -> None:
        self.responses = list(responses)
        self.token_cost = token_cost
        self.calls: list[dict] = []

    async def text_chat(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError("FakeProvider called more times than scripted")
        text = self.responses[0]
        if len(self.responses) > 1:
            text = self.responses.pop(0)
        return FakeResponse(text, self.token_cost)


class FakeConversation:
    def __init__(self, history: list[dict]) -> None:
        self.history = json.dumps(history, ensure_ascii=False)


class FakeConversationManager:
    def __init__(self, history: list[dict] | None = None) -> None:
        self.history = history or [{"role": "user", "content": "在吗"}]
        self.updated: tuple[str, str, list[dict]] | None = None

    async def get_curr_conversation_id(self, umo: str) -> str:
        return "cid-1"

    async def get_conversation(self, umo: str, cid: str) -> FakeConversation:
        return FakeConversation(self.history)

    async def get_human_readable_context(
        self, umo: str, cid: str, page: int = 1, page_size: int = 6
    ) -> tuple[list[str], int]:
        return ["User: 在吗", "Assistant: 在"], 1

    async def update_conversation(
        self, umo: str, cid: str, history: list[dict] | None = None, **kwargs
    ) -> None:
        self.updated = (umo, cid, history or [])
        self.history = history or []


class EmptyConversationManager:
    """Simulates a brand-new session with no selected conversation."""

    def __init__(self) -> None:
        self.created: tuple[str, list[dict] | None] | None = None

    async def get_curr_conversation_id(self, umo: str) -> None:
        return None

    async def new_conversation(
        self, umo: str, content: list[dict] | None = None, **kwargs
    ) -> str:
        self.created = (umo, content)
        return "new-cid"

    async def get_human_readable_context(
        self, umo: str, cid: str, page: int = 1, page_size: int = 6
    ) -> tuple[list[str], int]:
        return ["x" * 5000], 1


class HugeContextManager:
    async def get_curr_conversation_id(self, umo: str) -> str:
        return "cid-huge"

    async def get_human_readable_context(
        self, umo: str, cid: str, page: int = 1, page_size: int = 6
    ) -> tuple[list[str], int]:
        return ["x" * 5000], 1


class FakeContext:
    def __init__(
        self,
        providers: dict[str, FakeProvider] | None = None,
        conversation_manager: FakeConversationManager | None = None,
    ) -> None:
        self.providers = providers or {}
        self.conversation_manager = conversation_manager
        self.sent: list[tuple[str, str]] = []

    def get_provider_by_id(self, provider_id: str):
        return self.providers.get(provider_id)

    async def get_using_provider_async(self, umo: str | None = None):
        return next(iter(self.providers.values()), None)

    async def send_message(self, umo: str, chain) -> bool:
        self.sent.append((umo, chain.content))
        return True


class _FakeMessageChain:
    def __init__(self) -> None:
        self.content = ""

    def message(self, text: str) -> "_FakeMessageChain":
        self.content = text
        return self


class _FakeEventModule:
    MessageChain = _FakeMessageChain


def install_fake_astrbot_event() -> dict[str, object]:
    """Install just enough astrbot.event for send_message tests; return old modules."""
    saved = {
        name: sys.modules.get(name)
        for name in ("astrbot", "astrbot.api", "astrbot.api.event")
    }
    astrbot_mod = types.ModuleType("astrbot")
    api_mod = types.ModuleType("astrbot.api")
    event_mod = types.ModuleType("astrbot.api.event")
    event_mod.MessageChain = _FakeMessageChain
    sys.modules["astrbot"] = astrbot_mod
    sys.modules["astrbot.api"] = api_mod
    sys.modules["astrbot.api.event"] = event_mod
    return saved


def restore_modules(saved: dict[str, object]) -> None:
    for name, module in saved.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


class PerceptionAndParsingTests(unittest.TestCase):
    """M2: 0-LLM classification, keyword radar and decision parsing."""

    def test_keyword_extraction(self) -> None:
        keywords = extract_keywords("今晚一起打游戏吗？新番动画也不错")
        self.assertIn("游戏", keywords)
        self.assertIn("动画", keywords)
        self.assertLessEqual(len(keywords), 5)

    def test_signal_classifier_spam_and_sentiment(self) -> None:
        classifier = SignalClassifier(spam_message_threshold=5, spam_window_seconds=60)
        first = classifier.classify(
            BystanderMessage("umo:spam", "1", "n", "嗯", timestamp=1000.0)
        )
        last = first
        for index in range(5):
            last = classifier.classify(
                BystanderMessage(
                    "umo:spam", "1", "n", "嗯", timestamp=1001.0 + index
                )
            )
        self.assertGreater(last["arousal"], first["arousal"])
        self.assertLess(last["social_battery"], first["social_battery"])

        negative = classifier.classify(
            BystanderMessage("umo:neg", "1", "n", "烦死了好累", timestamp=2000.0)
        )
        positive = classifier.classify(
            BystanderMessage("umo:pos", "1", "n", "开心好耶", timestamp=2000.0)
        )
        self.assertLess(negative["valence"], positive["valence"])

    def test_radar_keywords_and_cursor_isolation(self) -> None:
        buffer = BystanderBuffer()
        t0 = now_ts()
        buffer.push(
            BystanderMessage(
                "umo:a", "u1", "A", "今晚一起打游戏吗", timestamp=t0 + 1
            )
        )
        buffer.push(
            BystanderMessage(
                "umo:b",
                "u2",
                "B",
                "@bot 看新番动画",
                is_at_bot=True,
                timestamp=t0 + 2,
            )
        )

        radar = {r.umo: r for r in buffer.consume_radar(["umo:a", "umo:b"])}
        self.assertIn("游戏", radar["umo:a"].keywords)
        self.assertTrue(radar["umo:b"].has_at_bot)
        self.assertEqual(radar["umo:a"].message_count, 1)

        again = buffer.consume_radar(["umo:a", "umo:b"])
        self.assertTrue(all(item.message_count == 0 for item in again))

    def test_consume_without_advance_keeps_unread(self) -> None:
        buffer = BystanderBuffer()
        buffer.push(
            BystanderMessage("umo:a", "u1", "A", "hello", timestamp=now_ts() + 1)
        )
        first = buffer.consume_radar(["umo:a"], advance=False)
        self.assertEqual(first[0].message_count, 1)
        second = buffer.consume_radar(["umo:a"], advance=False)
        self.assertEqual(second[0].message_count, 1)
        buffer.commit_radar(["umo:a"])
        third = buffer.consume_radar(["umo:a"], advance=False)
        self.assertEqual(third[0].message_count, 0)

    def test_commit_only_advances_to_snapshot(self) -> None:
        buffer = BystanderBuffer()
        t0 = now_ts()
        buffer.push(
            BystanderMessage("umo:a", "u1", "A", "first", timestamp=t0 + 1)
        )
        snapshot = buffer.consume_radar(["umo:a"], advance=False)
        self.assertEqual(snapshot[0].message_count, 1)

        # This message arrives while the decision model is thinking.
        buffer.push(
            BystanderMessage("umo:a", "u1", "A", "second", timestamp=t0 + 2)
        )
        buffer.commit_radar(["umo:a"])

        remaining = buffer.consume_radar(["umo:a"], advance=False)
        self.assertEqual(remaining[0].message_count, 1)

    def test_decision_json_robustness(self) -> None:
        parsed = parse_decision_json(
            "好的，这是决定：\n"
            '{"current_action":"看云","duration_minutes":"约半小时",'
            '"want_to_talk":"false","mood_shift_valence":9,'
            '"target_umo":null,"new_mind_thread":"晚点收衣服"}'
        )
        self.assertEqual(parsed.current_action, "看云")
        self.assertEqual(parsed.duration_minutes, 15)
        self.assertFalse(parsed.want_to_talk)
        self.assertEqual(parsed.mood_shift_valence, 0.3)
        self.assertEqual(parsed.target_umo, "")
        self.assertEqual(parsed.new_mind_thread, "晚点收衣服")

        fenced = parse_decision_json(
            '```json\n{"current_action": "泡咖啡", "want_to_talk": true}\n```'
        )
        self.assertEqual(fenced.current_action, "泡咖啡")
        self.assertTrue(fenced.want_to_talk)

        fallback = parse_decision_json("not valid json {{{")
        self.assertEqual(fallback.current_action, "继续发呆")

    def test_compact_recent_actions(self) -> None:
        compacted = compact_recent_actions(["泡茶", "泡茶。", "看云", "", "看云"])
        self.assertEqual(compacted, ["泡茶", "看云"])

    def test_state_note_compresses_radar(self) -> None:
        engine = HomeostasisEngine({"persona": {"role_name": "小醒", "core_tags": "爱吐槽"}})
        state = HomeostasisState(energy=0.6, location="客厅", current_action="泡茶")
        active = SessionRadarSummary(
            umo=UMO,
            message_count=3,
            silence_seconds=120,
            has_at_bot=True,
            keywords=["游戏", "新番"],
            activity_score=5.0,
            pending_mentions=["@bot 你睡了吗"],
        )
        quiet = SessionRadarSummary(
            umo="qq:GroupMessage:1002",
            message_count=0,
            silence_seconds=float("inf"),
            keywords=[],
            activity_score=0.0,
        )
        note = engine.build_state_note(
            state=state,
            recent_actions=["泡茶"],
            mind_threads=[MindThread(topic="看完那部电影")],
            radar=[active, quiet],
        )
        self.assertIn("关键词=游戏/新番", note)
        self.assertIn("睡前待回@", note)
        self.assertIn("其余 1 个会话暂时安静", note)
        self.assertIn("看完那部电影", note)
        self.assertLess(len(note), 1200)


class ConsciousnessPulseTests(unittest.IsolatedAsyncioTestCase):
    """M3/M4: real provider calls, decision application and proactive sync."""

    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = ResidentStorage(Path(self.tmp.name) / "pulse.db")
        await self.storage.init_db()
        await self.storage.set_session_enabled(UMO, True)

    def _config(self, **overrides) -> dict:
        config = {
            "providers": {
                "decision_provider_id": "small",
                "chat_provider_id": "chat",
                "request_timeout_seconds": 10,
            },
            "persona": {
                "role_name": "小醒",
                "core_tags": "慢热、爱吐槽",
                "full_persona": "",
                "playful_meta_rules": "",
            },
            "schedule": {
                "tick_interval_seconds": 60,
                "min_wake_interval_minutes": 20,
                "max_wake_interval_minutes": 120,
                "mind_thread_ttl_hours": 48,
            },
            "social": {
                "group_cooldown_minutes": 90,
                "daily_proactive_limit": 3,
            },
            "debug": {"dry_run": True, "log_heartbeat": False},
        }
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(config.get(key), dict):
                config[key].update(value)
            else:
                config[key] = value
        return config

    def _build_loop(self, config: dict, context: FakeContext) -> ConsciousnessLoop:
        return ConsciousnessLoop(
            context=context,
            config=config,
            storage=self.storage,
            homeostasis=HomeostasisEngine(config),
            perception=BystanderBuffer(),
            interaction=InteractionCoupler(context, config, self.storage),
        )

    async def test_brainstem_pulse_applies_decision_and_threads(self) -> None:
        decision_one = json.dumps(
            {
                "current_action": "泡一杯咖啡",
                "location": "客厅",
                "duration_minutes": 25,
                "energy_cost_level": "high",
                "inner_thought": "有点困，喝点苦的",
                "want_to_talk": False,
                "mood_shift_valence": 0.2,
                "mood_shift_arousal": 0.1,
                "new_mind_thread": "晚点把剩下半集看完",
            },
            ensure_ascii=False,
        )
        small = FakeProvider([decision_one], token_cost=42)
        loop = self._build_loop(
            self._config(), FakeContext({"small": small})
        )

        woke = await loop.run_once(force_wake=True)
        self.assertTrue(woke)
        self.assertEqual(loop.state.location, "客厅")
        self.assertEqual(loop.state.current_action, "泡一杯咖啡")
        self.assertLess(loop.state.energy, 0.79)

        logs = await self.storage.get_recent_life_logs(limit=5)
        self.assertEqual(logs[0].action, "泡一杯咖啡")
        self.assertEqual(logs[0].token_cost, 42)
        self.assertEqual(logs[0].inner_thought, "有点困，喝点苦的")

        threads = await self.storage.list_pending_mind_threads()
        self.assertEqual([thread.topic for thread in threads], ["晚点把剩下半集看完"])

        decision_two = json.dumps(
            {
                "current_action": "把剩下半集看完",
                "location": "客厅",
                "duration_minutes": 40,
                "inner_thought": "反正都泡了咖啡",
                "want_to_talk": False,
                "new_mind_thread": "",
            },
            ensure_ascii=False,
        )
        small.responses = [decision_two]
        await loop.run_once(force_wake=True)
        self.assertEqual(await self.storage.list_pending_mind_threads(), [])

    async def test_proactive_message_generation_send_and_history_sync(self) -> None:
        decision = json.dumps(
            {
                "current_action": "端着咖啡回到桌前",
                "location": "客厅",
                "duration_minutes": 30,
                "inner_thought": "这咖啡苦得挺提神，想吐槽一下",
                "want_to_talk": True,
                "target_umo": UMO,
                "new_mind_thread": "",
            },
            ensure_ascii=False,
        )
        small = FakeProvider([decision], token_cost=11)
        chat = FakeProvider(["刚泡了咖啡，苦得我清醒了。"], token_cost=17)
        manager = FakeConversationManager()
        context = FakeContext({"small": small, "chat": chat}, manager)
        loop = self._build_loop(
            self._config(debug={"dry_run": False}), context
        )

        saved_modules = install_fake_astrbot_event()
        try:
            await loop.run_once(force_wake=True)
        finally:
            restore_modules(saved_modules)

        self.assertEqual(len(context.sent), 1)
        self.assertEqual(context.sent[0][0], UMO)
        self.assertEqual(context.sent[0][1], "刚泡了咖啡，苦得我清醒了。")

        assert manager.updated is not None
        _, cid, history = manager.updated
        self.assertEqual(cid, "cid-1")
        self.assertEqual(
            history[-1],
            {"role": "assistant", "content": "刚泡了咖啡，苦得我清醒了。"},
        )

        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        self.assertEqual(profile.proactive_count_today, 1)

        logs = await self.storage.get_recent_life_logs(limit=1)
        self.assertEqual(logs[0].spoken_text, "刚泡了咖啡，苦得我清醒了。")
        self.assertEqual(logs[0].target_umo, UMO)
        self.assertEqual(logs[0].token_cost, 28)

    async def test_sleep_pending_mention_is_caught_up(self) -> None:
        # Even when today's ordinary proactive budget and cooldown are exhausted,
        # a queued sleep-time @ must still get its one catch-up reply.
        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        profile.proactive_count_today = 3
        profile.proactive_date = datetime.now().date().isoformat()
        # Cooldown must still apply to catch-up replies, so make the last send
        # older than the default 90-minute cooldown.
        profile.last_proactive_at = now_ts() - 2 * 3600
        await self.storage.upsert_session_profile(profile)
        await self.storage.append_pending_mention(UMO, "@bot 你睡了吗")
        decision = json.dumps(
            {
                "current_action": "揉了揉眼睛坐起来",
                "location": "卧室",
                "duration_minutes": 20,
                "inner_thought": "好像有人半夜找过我",
                "want_to_talk": False,
                "new_mind_thread": "",
            },
            ensure_ascii=False,
        )
        small = FakeProvider([decision], token_cost=5)
        chat = FakeProvider(["抱歉刚在睡，现在醒啦。"], token_cost=8)
        context = FakeContext({"small": small, "chat": chat}, FakeConversationManager())
        loop = self._build_loop(
            self._config(debug={"dry_run": False}), context
        )

        saved_modules = install_fake_astrbot_event()
        try:
            await loop.run_once(force_wake=True)
        finally:
            restore_modules(saved_modules)

        self.assertEqual(len(context.sent), 1)
        self.assertEqual(context.sent[0][1], "抱歉刚在睡，现在醒啦。")
        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        self.assertEqual(profile.pending_mentions, [])
        self.assertEqual(profile.proactive_count_today, 4)

    async def test_sleep_catch_up_respects_cooldown(self) -> None:
        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        profile.last_proactive_at = now_ts()
        await self.storage.upsert_session_profile(profile)
        await self.storage.append_pending_mention(UMO, "@bot 在吗")

        decision = json.dumps(
            {
                "current_action": "翻了个身",
                "location": "卧室",
                "duration_minutes": 20,
                "inner_thought": "好像有人找我",
                "want_to_talk": False,
                "new_mind_thread": "",
            },
            ensure_ascii=False,
        )
        small = FakeProvider([decision], token_cost=5)
        chat = FakeProvider(["在的。"], token_cost=8)
        context = FakeContext({"small": small, "chat": chat}, FakeConversationManager())
        loop = self._build_loop(
            self._config(debug={"dry_run": False}), context
        )

        await loop.run_once(force_wake=True)

        self.assertEqual(context.sent, [])
        self.assertEqual(chat.calls, [])
        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        self.assertEqual(profile.pending_mentions, ["@bot 在吗"])

    async def test_dry_run_does_not_clear_pending_mention(self) -> None:
        await self.storage.append_pending_mention(UMO, "@bot 在吗")
        decision = json.dumps(
            {
                "current_action": "翻了个身",
                "location": "卧室",
                "duration_minutes": 20,
                "inner_thought": "好像有人找我",
                "want_to_talk": False,
                "new_mind_thread": "",
            },
            ensure_ascii=False,
        )
        small = FakeProvider([decision], token_cost=5)
        chat = FakeProvider(["在的。"], token_cost=8)
        context = FakeContext({"small": small, "chat": chat}, FakeConversationManager())
        loop = self._build_loop(
            self._config(debug={"dry_run": True}), context
        )

        await loop.run_once(force_wake=True)

        self.assertEqual(context.sent, [])
        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        self.assertEqual(profile.pending_mentions, ["@bot 在吗"])
        logs = await self.storage.get_recent_life_logs(limit=1)
        self.assertEqual(logs[0].spoken_text, "")
        self.assertEqual(logs[0].token_cost, 13)

    async def test_sync_creates_conversation_when_missing(self) -> None:
        manager = EmptyConversationManager()
        coupler = InteractionCoupler(
            FakeContext({}, manager), self._config(), self.storage
        )
        await coupler._sync_assistant_message(UMO, "刚醒，在呢。")
        assert manager.created is not None
        self.assertEqual(manager.created[0], UMO)
        self.assertEqual(
            manager.created[1],
            [{"role": "assistant", "content": "刚醒，在呢。"}],
        )

    async def test_recent_context_is_length_capped(self) -> None:
        coupler = InteractionCoupler(
            FakeContext({}, HugeContextManager()), self._config(), self.storage
        )
        context = await coupler._get_recent_session_context(UMO)
        self.assertLessEqual(len(context), 1500)

    async def test_brainstem_can_enter_autonomous_sleep_mode(self) -> None:
        await self.storage.append_pending_mention(UMO, "@bot 晚安")
        sleep_decision = json.dumps(
            {
                "current_action": "关灯补觉",
                "location": "卧室",
                "duration_minutes": 420,
                "sleep_mode": True,
                "energy_cost_level": "low",
                "inner_thought": "熬不动了先睡七小时",
                "want_to_talk": False,
                "new_mind_thread": "",
            },
            ensure_ascii=False,
        )
        small = FakeProvider([sleep_decision], token_cost=9)
        chat = FakeProvider(["早呀！"], token_cost=5)
        context = FakeContext({"small": small, "chat": chat}, FakeConversationManager())
        loop = self._build_loop(self._config(debug={"dry_run": False}), context)

        await loop.run_once(force_wake=True)

        self.assertTrue(loop.state.is_sleeping)
        self.assertEqual(loop.state.current_action, "关灯补觉")
        # Sleep mode should not send proactive speech or consume pending mentions yet
        self.assertEqual(context.sent, [])
        self.assertGreater(loop.state.next_wake_at - now_ts(), 6 * 3600)
        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        self.assertEqual(profile.pending_mentions, ["@bot 晚安"])

    async def test_provider_failure_does_not_break_loop(self) -> None:
        class BrokenProvider:
            async def text_chat(self, **kwargs):
                raise RuntimeError("model exploded")

        loop = self._build_loop(
            self._config(), FakeContext({"small": BrokenProvider()})
        )
        woke = await loop.run_once(force_wake=True)
        self.assertTrue(woke)
        logs = await self.storage.get_recent_life_logs(limit=1)
        self.assertEqual(logs[0].action, loop.state.current_action)
        self.assertIn("卡", logs[0].inner_thought)


if __name__ == "__main__":
    unittest.main()
