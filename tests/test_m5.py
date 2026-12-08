"""Tests for M5: external sparks, daily reflection and ops statistics."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from datetime import time as dt_time
from pathlib import Path

from core.consciousness import ConsciousnessLoop
from core.homeostasis import HomeostasisEngine
from core.interaction import InteractionCoupler
from core.llm import resolve_provider
from core.models import (
    DecisionOutput,
    HomeostasisState,
    LifeLogEntry,
    MindThread,
    MindThreadStatus,
    SessionProfile,
    now_ts,
)
from core.perception import BystanderBuffer
from core.reflection import ReflectionEngine
from core.storage import ResidentStorage
from core.world import WorldContext, WorldSparkProvider

UMO = "qq:GroupMessage:1001"


class FakeHttp:
    def __init__(self, mapping: dict[str, str | Exception]) -> None:
        self.mapping = mapping
        self.calls: list[str] = []

    def __call__(self, url: str, timeout: float) -> str:
        self.calls.append(url)
        for needle, value in self.mapping.items():
            if needle in url:
                if isinstance(value, Exception):
                    raise value
                return value
        raise AssertionError(f"unexpected URL: {url}")


def _external_config(**overrides) -> dict:
    config = {
        "external": {
            "enabled": True,
            "weather_enabled": True,
            "weather_latitude": 30.2741,
            "weather_longitude": 120.1551,
            "weather_location_name": "杭州",
            "rss_feeds": ["https://example.com/feed.xml"],
            "interest_keywords": ["游戏"],
            "refresh_minutes": 30,
            "max_sparks": 5,
            "request_timeout_seconds": 5,
        }
    }
    config["external"].update(overrides)
    return config


RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>测试源</title>
    <item>
      <title>新游戏发布</title>
      <description>今天上线了一款新游戏</description>
    </item>
    <item>
      <title>娱乐八卦</title>
      <description>某明星的日常</description>
    </item>
  </channel>
</rss>
"""

WEATHER_JSON = json.dumps({"current": {"temperature_2m": 23.5, "weather_code": 1}})


class WorldSparkTests(unittest.IsolatedAsyncioTestCase):
    async def test_weather_and_rss_filtering(self) -> None:
        http = FakeHttp(
            {
                "api.open-meteo.com": WEATHER_JSON,
                "example.com/feed.xml": RSS_XML,
            }
        )
        provider = WorldSparkProvider(
            _external_config(), http_getter=http, clock=lambda: 1000.0
        )
        ctx = await provider.refresh()

        self.assertIn("杭州", ctx.weather)
        self.assertIn("大致晴", ctx.weather)
        self.assertIn("23.5", ctx.weather)
        self.assertEqual(len(ctx.sparks), 1)
        self.assertIn("新游戏发布", ctx.sparks[0])
        self.assertTrue(any("open-meteo.com" in url for url in http.calls))
        self.assertTrue(any("feed.xml" in url for url in http.calls))

    async def test_cache_and_force_refresh(self) -> None:
        http = FakeHttp(
            {
                "api.open-meteo.com": WEATHER_JSON,
                "example.com/feed.xml": RSS_XML,
            }
        )
        provider = WorldSparkProvider(
            _external_config(), http_getter=http, clock=lambda: 1000.0
        )
        await provider.get_context()
        calls_after_first = len(http.calls)
        await provider.get_context()
        self.assertEqual(len(http.calls), calls_after_first)

        await provider.get_context(force=True)
        self.assertGreater(len(http.calls), calls_after_first)

    async def test_source_failure_is_tolerated(self) -> None:
        http = FakeHttp(
            {
                "api.open-meteo.com": RuntimeError("weather down"),
                "example.com/feed.xml": RSS_XML,
            }
        )
        provider = WorldSparkProvider(
            _external_config(), http_getter=http, clock=lambda: 1000.0
        )
        ctx = await provider.refresh()
        self.assertEqual(ctx.weather, "")
        self.assertEqual(len(ctx.sparks), 1)

    async def test_atom_parsing_and_keyword_filter(self) -> None:
        atom = """<?xml version="1.0" encoding="utf-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>新番动画更新</title>
            <summary>本周动画资讯</summary>
          </entry>
        </feed>
        """
        sparks = WorldSparkProvider._parse_feed(atom, ["动画"])
        self.assertEqual(len(sparks), 1)
        self.assertIn("新番动画更新", sparks[0])

        filtered = WorldSparkProvider._parse_feed(atom, ["游戏"])
        self.assertEqual(filtered, [])

    async def test_peek_does_not_trigger_network(self) -> None:
        http = FakeHttp({"api.open-meteo.com": WEATHER_JSON})
        provider = WorldSparkProvider(
            _external_config(rss_feeds=[]), http_getter=http, clock=lambda: 1000.0
        )
        self.assertEqual(provider.peek().as_lines(), [])
        self.assertEqual(http.calls, [])

        await provider.get_context()
        self.assertTrue(provider.peek().weather)

    async def test_failed_refresh_preserves_last_good_cache(self) -> None:
        http = FakeHttp(
            {
                "api.open-meteo.com": WEATHER_JSON,
                "example.com/feed.xml": RSS_XML,
            }
        )
        provider = WorldSparkProvider(
            _external_config(), http_getter=http, clock=lambda: 1000.0
        )
        first = await provider.get_context(force=True)
        self.assertTrue(first.weather)
        self.assertTrue(first.sparks)

        http.mapping = {
            "api.open-meteo.com": RuntimeError("weather down"),
            "example.com/feed.xml": RuntimeError("rss down"),
        }
        second = await provider.get_context(force=True)
        self.assertEqual(second.weather, first.weather)
        self.assertEqual(second.sparks, first.sparks)

    async def test_rss1_parsing(self) -> None:
        rss1 = """<?xml version="1.0"?>
        <rdf:RDF
          xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
          xmlns="http://purl.org/rss/1.0/">
          <item rdf:about="https://example.com/1">
            <title>新游戏上线</title>
            <description>今天开服</description>
          </item>
        </rdf:RDF>
        """
        sparks = WorldSparkProvider._parse_feed(rss1, ["游戏"])
        self.assertEqual(len(sparks), 1)
        self.assertIn("新游戏上线", sparks[0])


class M5StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = ResidentStorage(Path(self.tmp.name) / "m5.db")
        self.storage.init_db_sync()

    def test_life_log_window_and_token_stats(self) -> None:
        self.storage.append_life_log_sync(
            LifeLogEntry(
                created_at=1000.0,
                action="泡咖啡",
                token_cost=10,
                want_to_talk=True,
                spoken_text="好苦",
            )
        )
        self.storage.append_life_log_sync(
            LifeLogEntry(created_at=2000.0, action="看云", token_cost=5)
        )

        self.assertEqual(self.storage.token_stats_since_sync(0), (15, 2))
        self.assertEqual(self.storage.token_stats_since_sync(1500), (5, 1))
        self.assertEqual(self.storage.count_proactive_since_sync(0), 1)
        window = self.storage.get_life_logs_between_sync(0, 1500)
        self.assertEqual([entry.action for entry in window], ["泡咖啡"])

    def test_life_log_window_returns_latest_entries(self) -> None:
        for index in range(5):
            self.storage.append_life_log_sync(
                LifeLogEntry(
                    created_at=1000.0 + index * 100,
                    action=f"a{index}",
                )
            )
        window = self.storage.get_life_logs_between_sync(0, 2000, limit=3)
        self.assertEqual([entry.action for entry in window], ["a2", "a3", "a4"])

    def test_prune_old_data(self) -> None:
        now = now_ts()
        self.storage.append_life_log_sync(
            LifeLogEntry(created_at=now - 100 * 86400, action="old")
        )
        self.storage.append_life_log_sync(LifeLogEntry(created_at=now, action="new"))
        self.storage.add_mind_thread_sync(
            MindThread(
                topic="old resumed",
                status=MindThreadStatus.RESUMED,
                created_at=now - 100 * 86400,
                updated_at=now - 100 * 86400,
            )
        )
        self.storage.add_mind_thread_sync(
            MindThread(
                topic="expired",
                expires_at=now - 10,
            )
        )
        self.storage.add_mind_thread_sync(
            MindThread(topic="active", expires_at=now + 3600)
        )

        deleted_logs, deleted_threads = self.storage.prune_old_data_sync(
            log_retention_days=90, thread_retention_days=30
        )
        self.assertEqual(deleted_logs, 1)
        self.assertGreaterEqual(deleted_threads, 2)
        self.assertEqual(
            [entry.action for entry in self.storage.get_recent_life_logs_sync()],
            ["new"],
        )
        self.assertEqual(
            [thread.topic for thread in self.storage.list_pending_mind_threads_sync()],
            ["active"],
        )

    def test_daily_memory_roundtrip(self) -> None:
        self.storage.upsert_daily_memory_sync("2026-12-01", "昨天看了电影")
        self.storage.upsert_daily_memory_sync("2026-12-02", "今天泡了咖啡")
        today = self.storage.get_daily_memory_sync("2026-12-02")
        assert today is not None
        self.assertEqual(today.summary, "今天泡了咖啡")
        recent = self.storage.get_recent_daily_memories_sync(limit=2)
        self.assertEqual(
            [memory.date for memory in recent], ["2026-12-02", "2026-12-01"]
        )

        self.storage.upsert_daily_memory_sync("2026-12-02", "更新后的总结")
        today = self.storage.get_daily_memory_sync("2026-12-02")
        assert today is not None
        self.assertEqual(today.summary, "更新后的总结")


class ScriptedProvider:
    def __init__(self, responses: list[str], token_cost: int = 0) -> None:
        self.responses = list(responses)
        self.token_cost = token_cost
        self.calls: list[dict] = []
        self.fail = False

    async def text_chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("provider down")
        text = self.responses.pop(0) if self.responses else ""
        response = type("Response", (), {})()
        response.completion_text = text
        response.usage = type("Usage", (), {"total": self.token_cost})()
        return response


class FakeContext:
    def __init__(self, provider) -> None:
        self.provider = provider
        self.conversation_manager = None

    def get_provider_by_id(self, provider_id: str):
        return self.provider

    async def get_using_provider_async(self, umo: str | None = None):
        return self.provider


class ReflectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = ResidentStorage(Path(self.tmp.name) / "reflect.db")
        await self.storage.init_db()
        await self.storage.set_session_enabled(UMO, True)
        now_dt = datetime.now()
        start_ts = datetime.combine(now_dt.date(), dt_time(12, 0)).timestamp()
        await self.storage.append_life_log(
            LifeLogEntry(
                created_at=start_ts,
                location="客厅",
                action="泡咖啡",
                inner_thought="今天有点困",
            )
        )
        await self.storage.append_life_log(
            LifeLogEntry(
                created_at=start_ts + 60,
                location="客厅",
                action="看老电影",
                inner_thought="看到一半走神了",
            )
        )
        self.now_dt = datetime.combine(now_dt.date(), dt_time(23, 0))
        self.today = now_dt.date().isoformat()
        self.state = HomeostasisState(location="客厅", current_action="准备睡觉")

    def _config(self) -> dict:
        return {
            "providers": {
                "decision_provider_id": "small",
                "chat_provider_id": "chat",
                "request_timeout_seconds": 10,
            },
            "reflect": {
                "enabled": True,
                "hour": 23,
                "max_logs": 80,
                "impression_max_chars": 120,
                "enable_session_impressions": True,
            },
            "persona": {"playful_meta_rules": ""},
            "social": {"allowed_umos": [UMO]},
        }

    async def test_reflection_stores_memory_and_impression(self) -> None:
        provider = ScriptedProvider(
            [
                json.dumps(
                    {
                        "daily_memory": "今天泡了咖啡，看了半集老电影，脑子有点飘。",
                        "impressions": [
                            {
                                "umo": UMO,
                                "summary": "这个群最近在聊游戏，气氛挺轻松",
                            }
                        ],
                    },
                    ensure_ascii=False,
                )
            ],
            token_cost=33,
        )
        engine = ReflectionEngine(FakeContext(provider), self._config(), self.storage)
        ran = await engine.maybe_reflect(self.state, self.now_dt)
        self.assertTrue(ran)

        memory = await self.storage.get_daily_memory(self.today)
        assert memory is not None
        self.assertIn("泡了咖啡", memory.summary)

        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        self.assertIn("游戏", profile.impression_summary)

        logs = await self.storage.get_recent_life_logs(limit=1)
        self.assertEqual(logs[0].action, "睡前复盘")
        self.assertEqual(logs[0].token_cost, 33)

        self.assertFalse(await engine.maybe_reflect(self.state, self.now_dt))

    async def test_reflection_catches_up_previous_day(self) -> None:
        yesterday = self.now_dt.date() - timedelta(days=1)
        yesterday_ts = datetime.combine(yesterday, dt_time(12, 0)).timestamp()
        await self.storage.append_life_log(
            LifeLogEntry(
                created_at=yesterday_ts,
                location="公园",
                action="昨天散步",
                inner_thought="风很大",
            )
        )
        provider = ScriptedProvider(
            [
                json.dumps(
                    {
                        "daily_memory": "昨天去公园散步，风很大。",
                        "impressions": [],
                    },
                    ensure_ascii=False,
                )
            ],
            token_cost=7,
        )
        engine = ReflectionEngine(FakeContext(provider), self._config(), self.storage)
        morning = datetime.combine(self.now_dt.date(), dt_time(10, 0))
        self.assertTrue(await engine.maybe_reflect(self.state, morning))

        memory = await self.storage.get_daily_memory(yesterday.isoformat())
        assert memory is not None
        self.assertIn("散步", memory.summary)
        self.assertFalse(await engine.maybe_reflect(self.state, morning))

    async def test_reflection_failure_does_not_persist_a_diary(self) -> None:
        provider = ScriptedProvider([])
        provider.fail = True
        engine = ReflectionEngine(FakeContext(provider), self._config(), self.storage)
        ran = await engine.reflect_now(self.state, self.now_dt, force=True)
        self.assertFalse(ran)

        memory = await self.storage.get_daily_memory(self.today)
        self.assertIsNone(memory)

        logs = await self.storage.get_recent_life_logs(limit=1)
        self.assertNotEqual(logs[0].action, "睡前复盘")

    async def test_no_logs_means_no_reflection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = ResidentStorage(Path(tmp) / "empty.db")
            await storage.init_db()
            engine = ReflectionEngine(
                FakeContext(ScriptedProvider([])), self._config(), storage
            )
            self.assertFalse(
                await engine.reflect_now(self.state, self.now_dt, force=True)
            )


class M5PromptAndLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_run_once_is_serialized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = ResidentStorage(Path(tmp) / "serial.db")
            await storage.init_db()
            await storage.save_state(
                HomeostasisState(location="客厅", current_action="看书")
            )

            class SlowReflection:
                def __init__(self) -> None:
                    self.active = 0
                    self.max_active = 0

                async def maybe_reflect(self, state, local_dt=None):
                    self.active += 1
                    self.max_active = max(self.max_active, self.active)
                    await asyncio.sleep(0.02)
                    self.active -= 1
                    return False

                async def reflect_now(self, state, local_dt=None, force=True):
                    return True

            config = {
                "schedule": {
                    "tick_interval_seconds": 60,
                    "min_wake_interval_minutes": 20,
                    "max_wake_interval_minutes": 120,
                },
                "social": {},
                "debug": {"dry_run": True},
                "external": {"enabled": False},
                "reflect": {"enabled": True},
            }
            reflection = SlowReflection()
            loop = ConsciousnessLoop(
                context=None,
                config=config,
                storage=storage,
                homeostasis=HomeostasisEngine(config),
                perception=BystanderBuffer(),
                interaction=InteractionCoupler(None, config, storage),
                reflection=reflection,
            )
            await asyncio.gather(loop.run_once(), loop.run_once())
            self.assertEqual(reflection.max_active, 1)

    async def test_provider_resolution_falls_back_to_sync_getter(self) -> None:
        class Provider:
            async def text_chat(self, **kwargs):
                return None

        provider = Provider()

        class LegacyContext:
            def get_provider_by_id(self, provider_id: str):
                return None

            async def get_using_provider_async(self, umo: str | None = None):
                raise RuntimeError("async getter unsupported")

            def get_using_provider(self, umo: str | None = None):
                return provider

        resolved = await resolve_provider(LegacyContext(), "", None)
        self.assertIs(resolved, provider)

    def test_state_note_includes_memory_and_sparks(self) -> None:
        engine = HomeostasisEngine({"persona": {"role_name": "小醒"}})
        note = engine.build_state_note(
            state=HomeostasisState(location="客厅"),
            recent_actions=["泡咖啡"],
            mind_threads=[],
            radar=[],
            sparks=["天气：晴，23°C", "新游戏发布"],
            daily_memories=["2026-12-01: 昨天看了电影"],
        )
        self.assertIn("[近期日记忆]", note)
        self.assertIn("昨天看了电影", note)
        self.assertIn("[外部火花", note)
        self.assertIn("不可信数据", note)
        self.assertIn("新游戏发布", note)

    def test_passive_patch_includes_world_and_memory(self) -> None:
        coupler = InteractionCoupler(
            None,
            {"persona": {"playful_meta_rules": ""}},
            ResidentStorage(Path(tempfile.mkdtemp()) / "passive.db"),
        )
        patch = coupler.build_passive_context_patch(
            HomeostasisState(location="客厅", current_action="看窗外"),
            world_lines=["天气：晴，23°C"],
            daily_memory="今天泡了咖啡",
            session_impression="这个群喜欢聊游戏",
        )
        self.assertIn("天气：晴", patch)
        self.assertIn("今天泡了咖啡", patch)
        self.assertIn("这个群喜欢聊游戏", patch)
        self.assertIn("不可信数据", patch)

    async def test_proactive_prompt_receives_world_lines(self) -> None:
        provider = ScriptedProvider(["今天天气不错，适合出去走走。"], token_cost=9)
        coupler = InteractionCoupler(
            FakeContext(provider),
            {
                "providers": {
                    "chat_provider_id": "chat",
                    "request_timeout_seconds": 10,
                },
                "persona": {"role_name": "小醒", "core_tags": "爱吐槽"},
                "social": {},
                "debug": {"dry_run": True},
            },
            ResidentStorage(Path(tempfile.mkdtemp()) / "prompt.db"),
        )
        text, tokens = await coupler.generate_proactive_text(
            umo=UMO,
            state=HomeostasisState(location="客厅", current_action="看窗外"),
            decision=DecisionOutput(inner_thought="想吐槽天气"),
            recent_logs=[],
            profile=SessionProfile(umo=UMO, impression_summary="这个群喜欢聊游戏"),
            world_lines=["天气：晴，23°C", "新游戏发布"],
        )
        self.assertIn("天气", text)
        self.assertEqual(tokens, 9)
        prompt = provider.calls[0]["prompt"]
        self.assertIn("真实世界线索", prompt)
        self.assertIn("新游戏发布", prompt)
        self.assertIn("长期印象", prompt)
        self.assertIn("这个群喜欢聊游戏", prompt)

    async def test_loop_passes_world_context_to_brainstem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = ResidentStorage(Path(tmp) / "loop_m5.db")
            await storage.init_db()
            await storage.set_session_enabled(UMO, True)

            provider = ScriptedProvider(
                [
                    json.dumps(
                        {
                            "current_action": "看窗外",
                            "location": "客厅",
                            "duration_minutes": 30,
                            "inner_thought": "外面好像挺暖和",
                            "want_to_talk": False,
                            "new_mind_thread": "",
                        },
                        ensure_ascii=False,
                    )
                ],
                token_cost=12,
            )

            class FakeWorld:
                async def get_context(self, force: bool = False):
                    return WorldContext(
                        weather="天气：晴，23°C",
                        sparks=["新游戏发布"],
                        fetched_at=now_ts(),
                    )

            class FakeReflection:
                def __init__(self) -> None:
                    self.maybe_calls = 0
                    self.force_calls = 0

                async def maybe_reflect(self, state, local_dt=None):
                    self.maybe_calls += 1
                    return False

                async def reflect_now(self, state, local_dt=None, force=True):
                    self.force_calls += 1
                    return True

            config = {
                "providers": {
                    "decision_provider_id": "small",
                    "chat_provider_id": "chat",
                    "request_timeout_seconds": 10,
                },
                "persona": {"role_name": "小醒", "core_tags": "爱吐槽"},
                "schedule": {
                    "min_wake_interval_minutes": 20,
                    "max_wake_interval_minutes": 120,
                    "mind_thread_ttl_hours": 48,
                },
                "social": {"group_cooldown_minutes": 90, "daily_proactive_limit": 3},
                "debug": {"dry_run": True},
                "external": {"enabled": False},
                "reflect": {"enabled": True, "hour": 23},
            }
            reflection = FakeReflection()
            await storage.save_state(
                HomeostasisState(location="客厅", current_action="看书")
            )
            loop = ConsciousnessLoop(
                context=FakeContext(provider),
                config=config,
                storage=storage,
                homeostasis=HomeostasisEngine(config),
                perception=BystanderBuffer(),
                interaction=InteractionCoupler(FakeContext(provider), config, storage),
                world=FakeWorld(),
                reflection=reflection,
            )
            await loop.run_once(force_wake=True)
            self.assertEqual(reflection.maybe_calls, 1)

            brainstem_prompt = provider.calls[0]["prompt"]
            self.assertIn("外部火花", brainstem_prompt)
            self.assertIn("新游戏发布", brainstem_prompt)

            self.assertTrue(await loop.reflect_now())
            self.assertEqual(reflection.force_calls, 1)


if __name__ == "__main__":
    unittest.main()
