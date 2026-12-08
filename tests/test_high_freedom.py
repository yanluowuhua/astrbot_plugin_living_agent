"""Unit tests for high-freedom autonomous capabilities."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from core.consciousness import ConsciousnessLoop, parse_decision_json
from core.homeostasis import HomeostasisEngine
from core.interaction import InteractionCoupler
from core.llm import resolve_native_persona
from core.models import (
    BystanderMessage,
    HomeostasisState,
    LifeLogEntry,
    LifeMemory,
    SessionProfile,
    now_ts,
)
from core.perception import BystanderBuffer
from core.reflection import (
    ReflectionEngine,
    compact_logs_for_reflection,
    split_log_chunks,
)
from core.storage import ResidentStorage
from core.world import WorldSparkProvider

from tests.test_m2_m3 import (
    FakeContext,
    FakeConversationManager,
    FakeProvider,
    install_fake_astrbot_event,
    restore_modules,
)
from tests.test_m5 import RSS_XML, FakeHttp

UMO = "qq:GroupMessage:2001"


class HighFreedomTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = ResidentStorage(Path(self.tmp.name) / "freedom.db")
        await self.storage.init_db()
        await self.storage.set_session_enabled(UMO, True)
        await self.storage.save_state(
            HomeostasisState(location="客厅", current_action="看书")
        )

    def _base_config(self, **overrides) -> dict:
        cfg = {
            "providers": {
                "decision_provider_id": "small",
                "chat_provider_id": "chat",
                "request_timeout_seconds": 10,
            },
            "persona": {
                "role_name": "小醒",
                "core_tags": "慢热、爱吐槽",
                "full_persona": "喜欢半夜翻东西",
                "playful_meta_rules": "顺势接梗",
            },
            "schedule": {
                "min_wake_interval_minutes": 10,
                "max_wake_interval_minutes": 180,
                "mind_thread_ttl_hours": 48,
            },
            "social": {
                "group_cooldown_minutes": 0,
                "daily_proactive_limit": -1,
                "free_will_reply": True,
                "allow_bystander_chime_in": True,
                "multi_bubble_enabled": True,
                "bubble_delay_seconds": 0.0,
            },
            "external": {
                "enabled": True,
                "weather_enabled": False,
                "rss_feeds": ["https://example.com/feed.xml"],
                "interest_keywords": ["编程"],
                "refresh_minutes": 30,
                "max_sparks": 5,
                "request_timeout_seconds": 5,
            },
            "reflect": {
                "enabled": True,
                "hour": 23,
                "enable_self_evolution": True,
            },
            "debug": {"dry_run": False, "log_heartbeat": False},
        }
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(cfg.get(key), dict):
                cfg[key].update(value)
            else:
                cfg[key] = value
        return cfg

    async def test_self_evolution_persistence_and_prompt_injection(self) -> None:
        await self.storage.append_life_log(
            LifeLogEntry(location="客厅", action="打游戏", inner_thought="又熬到两点了")
        )
        reflect_json = json.dumps(
            {
                "daily_memory": "今天半夜还在联机打游戏。",
                "impressions": [{"umo": UMO, "summary": "挺能接梗的"}],
                "self_evolution": {
                    "traits": "最近说话更懒散毒舌了一点",
                    "habits": "彻底变成凌晨三点才困的夜猫子",
                    "obsessions": "想把那关Boss无伤过了",
                },
            },
            ensure_ascii=False,
        )
        chat = FakeProvider([reflect_json], token_cost=30)
        engine = ReflectionEngine(
            FakeContext({"chat": chat}), self._base_config(), self.storage
        )
        ok = await engine.reflect_now(HomeostasisState(), local_dt=datetime.now())
        self.assertTrue(ok)

        self_profile = await self.storage.load_self_profile()
        self.assertIn("懒散毒舌", self_profile.evolved_traits)
        self.assertIn("凌晨三点", self_profile.evolved_habits)
        self.assertIn("Boss", self_profile.current_obsessions)

        note = HomeostasisEngine(self._base_config()).build_state_note(
            state=HomeostasisState(),
            recent_actions=[],
            mind_threads=[],
            radar=[],
            self_profile=self_profile,
        )
        self.assertIn("[自我演化]", note)
        self.assertIn("凌晨三点", note)

        coupler = InteractionCoupler(FakeContext(), self._base_config(), self.storage)
        patch = coupler.build_passive_context_patch(
            HomeostasisState(), self_profile=self_profile
        )
        self.assertIn("近期自我演化", patch)
        self.assertIn("懒散毒舌", patch)

        # Explicit clear keyword clears obsessions while keeping untouched fields
        clear_json = json.dumps(
            {
                "daily_memory": "终于过了。",
                "impressions": [],
                "self_evolution": {"traits": "", "habits": "", "obsessions": "无"},
            },
            ensure_ascii=False,
        )
        chat.responses = [clear_json]
        await engine.reflect_now(
            HomeostasisState(), local_dt=datetime.now(), force=True
        )
        updated = await self.storage.load_self_profile()
        self.assertEqual(updated.current_obsessions, "")
        self.assertIn("懒散毒舌", updated.evolved_traits)

        await self.storage.reset_self_profile()
        self.assertTrue((await self.storage.load_self_profile()).is_empty())

    async def test_bystander_snippets_and_unprompted_chime_in(self) -> None:
        buf = BystanderBuffer()
        t0 = now_ts()
        buf.push(
            BystanderMessage(
                UMO, "u1", "阿伟", "今晚吃啥夜宵好呢", is_at_bot=False, timestamp=t0 + 1
            )
        )
        radar = buf.consume_radar([UMO], advance=False)
        self.assertEqual(len(radar[0].recent_snippets), 1)
        self.assertIn("阿伟: 今晚吃啥夜宵好呢", radar[0].recent_snippets[0])

        note = HomeostasisEngine().build_state_note(
            state=HomeostasisState(),
            recent_actions=[],
            mind_threads=[],
            radar=radar,
        )
        self.assertIn("刚刚有人说=", note)
        self.assertIn("今晚吃啥夜宵好呢", note)

        decision = json.dumps(
            {
                "current_action": "凑过去看群里聊夜宵",
                "want_to_talk": True,
                "inner_thought": "听到夜宵忍不住插嘴",
            },
            ensure_ascii=False,
        )
        small = FakeProvider([decision], token_cost=10)
        chat = FakeProvider(["半夜聊吃的太犯规了|||我也想点烧烤"], token_cost=20)
        manager = FakeConversationManager()
        ctx = FakeContext({"small": small, "chat": chat}, manager)
        loop = ConsciousnessLoop(
            context=ctx,
            config=self._base_config(),
            storage=self.storage,
            homeostasis=HomeostasisEngine(self._base_config()),
            perception=buf,
            interaction=InteractionCoupler(ctx, self._base_config(), self.storage),
        )
        saved = install_fake_astrbot_event()
        try:
            await loop.run_once(force_wake=True)
        finally:
            restore_modules(saved)

        self.assertEqual(
            ctx.sent,
            [(UMO, "半夜聊吃的太犯规了"), (UMO, "我也想点烧烤")],
        )
        assert manager.updated is not None
        self.assertEqual(
            manager.updated[2][-1],
            {"role": "assistant", "content": "半夜聊吃的太犯规了\n我也想点烧烤"},
        )

    async def test_autonomous_explore_query_searches_world_and_logs(self) -> None:
        await self.storage.append_life_log(
            LifeLogEntry(
                location="卧室", action="搜八卦", inner_thought="听说某明星刚上热搜"
            )
        )
        http = FakeHttp({"example.com/feed.xml": RSS_XML})
        world = WorldSparkProvider(
            self._base_config(), http_getter=http, clock=lambda: 1000.0
        )
        decision = json.dumps(
            {
                "current_action": "翻一下八卦和游戏新闻",
                "want_to_talk": True,
                "target_umo": UMO,
                "inner_thought": "突然好奇那件事怎么样了",
                "explore_query": "游戏 明星",
            },
            ensure_ascii=False,
        )
        parsed = parse_decision_json(decision)
        self.assertEqual(parsed.explore_query, "游戏 明星")

        small = FakeProvider([decision], token_cost=10)
        chat = FakeProvider(["刚顺手翻到有新游戏上线了。"], token_cost=15)
        ctx = FakeContext({"small": small, "chat": chat}, FakeConversationManager())
        # Keep the 23:00 reflection from consuming the single fake chat response
        # when this test runs late at night.
        cfg = self._base_config(reflect={"enabled": False})
        loop = ConsciousnessLoop(
            context=ctx,
            config=cfg,
            storage=self.storage,
            homeostasis=HomeostasisEngine(cfg),
            perception=BystanderBuffer(),
            interaction=InteractionCoupler(ctx, cfg, self.storage),
            world=world,
        )
        saved = install_fake_astrbot_event()
        try:
            await loop.run_once(force_wake=True)
        finally:
            restore_modules(saved)

        # Even though static interest_keywords=["编程"], explore_query found "新游戏发布" & memory!
        chat_prompt = chat.calls[0]["prompt"]
        self.assertIn("新游戏发布", chat_prompt)
        self.assertIn("过往经历", chat_prompt)

    async def test_unlimited_daily_limit_and_awake_free_will_deferral(self) -> None:
        cfg = self._base_config(
            social={"group_cooldown_minutes": 0, "daily_proactive_limit": -1}
        )
        coupler = InteractionCoupler(None, cfg, self.storage)
        profile = SessionProfile(
            umo=UMO,
            enabled=True,
            proactive_count_today=99,
            proactive_date=datetime.now().date().isoformat(),
        )
        self.assertTrue(coupler.can_proactively_speak(profile))

        low_battery = HomeostasisState(social_battery=0.08, energy=0.7)
        reply_now, reason = coupler.evaluate_awake_reply_disposition(low_battery)
        self.assertFalse(reply_now)
        self.assertIn("社交电量", reason)

        focused = HomeostasisState(
            social_battery=0.25,
            energy=0.6,
            arousal=0.85,
            current_action="打Boss",
            action_until=now_ts() + 600,
        )
        reply_now_focus, _ = coupler.evaluate_awake_reply_disposition(
            focused, is_group=True
        )
        self.assertFalse(reply_now_focus)

        disabled_cfg = self._base_config(social={"free_will_reply": False})
        coupler_off = InteractionCoupler(None, disabled_cfg, self.storage)
        self.assertTrue(coupler_off.evaluate_awake_reply_disposition(low_battery)[0])

    async def test_native_astrbot_persona_is_used_without_plugin_persona_config(
        self,
    ) -> None:
        class FakePersonaManager:
            def __init__(self, selected_id: str | None, name: str, prompt: str) -> None:
                self.selected_id = selected_id
                self.name = name
                self.prompt = prompt

            async def resolve_selected_persona(
                self, *, umo, conversation_persona_id, platform_name
            ):
                if self.selected_id == "[%None]":
                    return "[%None]", None, None, False
                return (
                    self.selected_id,
                    {"name": self.name, "prompt": self.prompt},
                    None,
                    False,
                )

            async def get_default_persona_v3(self, umo=None):
                return {"name": self.name, "prompt": self.prompt}

        cfg = self._base_config()
        cfg.pop("persona", None)

        ctx = FakeContext(
            providers={
                "small": FakeProvider(
                    [
                        json.dumps(
                            {
                                "current_action": "靠在窗边看雨",
                                "want_to_talk": True,
                                "target_umo": UMO,
                                "inner_thought": "想找群友说句废话",
                            },
                            ensure_ascii=False,
                        )
                    ]
                ),
                "chat": FakeProvider(["下雨了，懒得出门。"]),
            },
            conversation_manager=FakeConversationManager(),
        )
        ctx.persona_manager = FakePersonaManager(
            "nyx", "Nyx", "你是说话毒舌但很护短的夜班电台主播。"
        )

        resolved = await resolve_native_persona(ctx, UMO, cfg)
        self.assertEqual(resolved.name, "Nyx")
        self.assertIn("夜班电台主播", resolved.prompt)

        loop = ConsciousnessLoop(
            context=ctx,
            config=cfg,
            storage=self.storage,
            homeostasis=HomeostasisEngine(cfg),
            perception=BystanderBuffer(),
            interaction=InteractionCoupler(ctx, cfg, self.storage),
        )
        saved = install_fake_astrbot_event()
        try:
            await loop.run_once(force_wake=True)
        finally:
            restore_modules(saved)

        brainstem_prompt = ctx.providers["small"].calls[0]["prompt"]
        self.assertIn("Nyx", brainstem_prompt)
        self.assertIn("夜班电台主播", brainstem_prompt)

        chat_sys = ctx.providers["chat"].calls[0]["system_prompt"]
        self.assertIn("# Persona Instructions", chat_sys)
        self.assertIn("夜班电台主播", chat_sys)

        # [%None] disables persona cleanly even if legacy config existed
        ctx.persona_manager = FakePersonaManager("[%None]", "", "")
        blank = await resolve_native_persona(ctx, UMO, cfg)
        self.assertEqual(blank.persona_id, "[%None]")
        self.assertEqual(blank.prompt, "")

    def test_auto_discovery_and_blacklist_normal_flow(self) -> None:
        import asyncio
        import importlib.util
        import sys
        import types

        saved = {
            name: sys.modules.get(name)
            for name in (
                "astrbot",
                "astrbot.api",
                "astrbot.api.event",
                "astrbot.api.provider",
                "astrbot.api.star",
            )
        }
        try:
            astrbot_mod = types.ModuleType("astrbot")
            api_mod = types.ModuleType("astrbot.api")
            event_mod = types.ModuleType("astrbot.api.event")
            provider_mod = types.ModuleType("astrbot.api.provider")
            star_mod = types.ModuleType("astrbot.api.star")

            class _FakeLogger:
                def info(self, *args, **kwargs):
                    pass

                def warning(self, *args, **kwargs):
                    pass

                def debug(self, *args, **kwargs):
                    pass

                def exception(self, *args, **kwargs):
                    pass

            class _Filter:
                class PermissionType:
                    ADMIN = "admin"

                class EventMessageType:
                    ALL = "all"

                @staticmethod
                def permission_type(*args, **kwargs):
                    return lambda fn: fn

                @staticmethod
                def on_astrbot_loaded(*args, **kwargs):
                    return lambda fn: fn

                @staticmethod
                def event_message_type(*args, **kwargs):
                    return lambda fn: fn

                @staticmethod
                def on_llm_request(*args, **kwargs):
                    return lambda fn: fn

                @staticmethod
                def command_group(*args, **kwargs):
                    def decorator(fn):
                        fn.command = lambda *a, **kw: lambda sub: sub
                        return fn

                    return decorator

            class _Star:
                def __init__(self, context):
                    self.context = context

            data_dir = Path(self.tmp.name) / "plugin_data"

            class _StarTools:
                @staticmethod
                def get_data_dir():
                    return data_dir

            api_mod.AstrBotConfig = dict
            api_mod.logger = _FakeLogger()
            event_mod.AstrMessageEvent = object
            event_mod.filter = _Filter
            provider_mod.ProviderRequest = object
            star_mod.Context = object
            star_mod.Star = _Star
            star_mod.StarTools = _StarTools
            star_mod.register = lambda *args, **kwargs: lambda cls: cls

            sys.modules["astrbot"] = astrbot_mod
            sys.modules["astrbot.api"] = api_mod
            sys.modules["astrbot.api.event"] = event_mod
            sys.modules["astrbot.api.provider"] = provider_mod
            sys.modules["astrbot.api.star"] = star_mod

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

            blocked_umo = "qq:GroupMessage:9999"
            open_umo = "qq:GroupMessage:8888"
            plugin = main_mod.ResidentConsciousnessPlugin(
                context=object(),
                config={
                    "enabled": True,
                    "social": {
                        "blocked_umos": [blocked_umo],
                        "sleep_suppress_replies": True,
                    },
                    "debug": {"dry_run": False},
                },
            )

            class FakeEvent:
                def __init__(self, umo: str, text: str, at_bot: bool) -> None:
                    self.unified_msg_origin = umo
                    self.message_str = text
                    self.is_at_or_wake_command = at_bot
                    self.stopped = False

                def get_sender_id(self) -> str:
                    return "u1"

                def get_sender_name(self) -> str:
                    return "路人"

                def get_group_id(self) -> str:
                    return self.unified_msg_origin.split(":")[-1]

                def stop_event(self) -> None:
                    self.stopped = True

                async def send(self, message) -> None:
                    return None

            class FakeReq:
                def __init__(self) -> None:
                    self.system_prompt = "BASE"

            async def _run() -> None:
                await plugin._ensure_boot_sync()
                plugin.loop.state.is_sleeping = True
                plugin.loop.state.location = "卧室"
                plugin.loop.state.current_action = "睡觉"

                # 1. Blacklisted session goes straight through normal reply flow:
                # not captured, not stopped even during sleep @, no prompt patch.
                ev_blocked = FakeEvent(blocked_umo, "@bot 查天气", at_bot=True)
                await plugin.on_bystander_message(ev_blocked)
                self.assertFalse(ev_blocked.stopped)
                blocked_profile = await plugin.storage.get_session_profile(blocked_umo)
                self.assertTrue(blocked_profile is None or not blocked_profile.enabled)
                self.assertEqual(
                    plugin.perception.consume_radar([blocked_umo])[0].message_count, 0
                )

                req_blocked = FakeReq()
                await plugin.on_llm_request(ev_blocked, req_blocked)
                self.assertEqual(req_blocked.system_prompt, "BASE")

                # 2. Non-blacklisted interacted session is auto-registered and active!
                ev_open_chat = FakeEvent(open_umo, "今天群里好热闹", at_bot=False)
                await plugin.on_bystander_message(ev_open_chat)
                profile = await plugin.storage.get_session_profile(open_umo)
                assert profile is not None
                self.assertTrue(profile.enabled)

                ev_open_at = FakeEvent(open_umo, "@bot 睡着了吗", at_bot=True)
                await plugin.on_bystander_message(ev_open_at)
                self.assertTrue(ev_open_at.stopped)

                req_open = FakeReq()
                await plugin.on_llm_request(ev_open_chat, req_open)
                self.assertIn("[后台生活背景音", req_open.system_prompt)

                # 3. Passive anchors require a successful send and remain throttled.
                await plugin.on_llm_request(ev_open_chat, req_open)
                self.assertEqual(
                    await plugin.storage.get_recent_life_logs(limit=10), []
                )
                await ev_open_chat.send(type("Chain", (), {"chain": ["reply"]})())
                all_logs = await plugin.storage.get_recent_life_logs(limit=10)
                anchors = [log for log in all_logs if log.target_umo == open_umo]
                self.assertEqual(len(anchors), 1)
                self.assertFalse(anchors[0].want_to_talk)
                self.assertEqual(anchors[0].spoken_text, "")
                self.assertIn("聊了会", anchors[0].action)
                self.assertNotIn("今天群里好热闹", anchors[0].inner_thought)

                # 4. /rc mute puts open_umo into blacklist and disables it
                await plugin._set_session_blocked(open_umo, True)
                self.assertTrue(plugin.is_session_blocked(open_umo))
                self.assertIn(open_umo, plugin.config["social"]["blocked_umos"])
                muted_profile = await plugin.storage.get_session_profile(open_umo)
                assert muted_profile is not None
                self.assertFalse(muted_profile.enabled)

            asyncio.run(_run())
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

    async def test_inner_life_memories_conflict_free_and_associative_recall(
        self,
    ) -> None:
        # Conflict-free default: enable_session_impressions=False does not touch session impressions
        local_dt = datetime(2026, 12, 6, 23)
        await self.storage.append_life_log(
            LifeLogEntry(
                created_at=local_dt.replace(hour=12).timestamp(),
                location="天台",
                action="淋雨发呆",
                inner_thought="半夜下暴雨突然想通了一些事",
            )
        )
        reflect_json = json.dumps(
            {
                "daily_memory": "半夜在天台淋雨，突然没那么焦虑了。",
                "life_memories": [
                    {
                        "content": "半夜天台暴雨夜彻底想通了一件纠结很久的事",
                        "salience": 0.9,
                        "kind": "turning_point",
                    },
                    {
                        "content": "半夜天台暴雨夜彻底想通了一件纠结很久的事",
                        "salience": 0.95,
                        "kind": "turning_point",
                    },
                ],
                "impressions": [{"umo": UMO, "summary": "不应该被写入的用户印象"}],
                "self_evolution": {
                    "traits": "心态更松弛了",
                    "habits": "",
                    "obsessions": "",
                },
            },
            ensure_ascii=False,
        )
        chat = FakeProvider([reflect_json], token_cost=22)
        cfg = self._base_config(
            reflect={"enabled": True, "enable_session_impressions": False}
        )
        engine = ReflectionEngine(FakeContext({"chat": chat}), cfg, self.storage)
        ok = await engine.reflect_now(HomeostasisState(), local_dt=local_dt)
        self.assertTrue(ok)

        # User impressions must remain untouched (empty) in conflict-free mode
        profile = await self.storage.get_session_profile(UMO)
        assert profile is not None
        self.assertEqual(profile.impression_summary, "")

        # Deduplicated life memory stored with higher salience
        memories = await self.storage.list_life_memories(limit=5)
        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0].salience, 0.95)
        self.assertIn("暴雨", memories[0].content)

        # Salience pruning keeps highest-salience items within max_items
        await self.storage.add_life_memory(
            LifeMemory(content="普通琐事A", salience=0.2), max_items=2
        )
        await self.storage.add_life_memory(
            LifeMemory(content="重要转折B", salience=0.8), max_items=2
        )
        kept = await self.storage.list_life_memories(limit=5)
        self.assertEqual(len(kept), 2)
        self.assertNotIn("普通琐事A", [m.content for m in kept])

        # Associative recall searches across life_memories + daily_memories + life_logs
        hits = await self.storage.search_inner_memories("暴雨 天台", limit=4)
        self.assertTrue(any(h.startswith("[生命印记]") for h in hits))
        self.assertTrue(any(h.startswith("[日记忆") for h in hits))

        # Brainstem state note includes [自身生命印记]
        note = HomeostasisEngine(cfg).build_state_note(
            state=HomeostasisState(),
            recent_actions=[],
            mind_threads=[],
            radar=[],
            life_memories=[m.content for m in kept],
        )
        self.assertIn("[自身生命印记]", note)

        # Passive context patch includes associative inner memories without conflicting impressions
        patch = InteractionCoupler(
            FakeContext(), cfg, self.storage
        ).build_passive_context_patch(
            HomeostasisState(),
            recalled_memories=hits,
        )
        self.assertIn("被当下话题勾起的自身过往回忆", patch)
        self.assertNotIn("长期印象", patch)

    async def test_episode_aware_chunking_and_map_reduce_reflection(self) -> None:
        base_dt = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
        t0 = base_dt.timestamp()
        # 1. Idle logs get compacted, while interactive anchors/speech stay separate
        raw_logs = [
            LifeLogEntry(
                created_at=t0, location="卧室", action="发呆", inner_thought="刚醒"
            ),
            LifeLogEntry(
                created_at=t0 + 600,
                location="卧室",
                action="发呆",
                inner_thought="还在赖床",
            ),
            LifeLogEntry(
                created_at=t0 + 1200,
                location="卧室",
                action="发呆",
                inner_thought="准备起来",
            ),
            LifeLogEntry(
                created_at=t0 + 1800,
                location="卧室",
                action="在群聊里聊了会「早饭」",
                target_umo=UMO,
                want_to_talk=False,
            ),
        ]
        compacted = compact_logs_for_reflection(raw_logs)
        self.assertEqual(len(compacted), 2)
        self.assertIn("连续3次", compacted[0].action)
        self.assertIn("早饭", compacted[1].action)

        # 2. Episode-aware splitting prefers scene switch / time gap instead of blind cut
        episode_logs = [
            LifeLogEntry(created_at=t0 + 0, location="卧室", action="上午事件1"),
            LifeLogEntry(created_at=t0 + 600, location="卧室", action="上午事件2"),
            LifeLogEntry(created_at=t0 + 1200, location="卧室", action="上午事件3"),
            LifeLogEntry(created_at=t0 + 1800, location="客厅", action="中午换地点1"),
            LifeLogEntry(created_at=t0 + 2400, location="客厅", action="中午换地点2"),
            LifeLogEntry(created_at=t0 + 7200, location="客厅", action="晚上大跨度1"),
            LifeLogEntry(created_at=t0 + 7800, location="客厅", action="晚上大跨度2"),
        ]
        chunks = split_log_chunks(episode_logs, max_chars=2000, max_items=4)
        self.assertGreaterEqual(len(chunks), 2)
        # First chunk should split right at the scene switch (3 items in 卧室), not mid-客厅!
        self.assertEqual([e.location for e in chunks[0]], ["卧室", "卧室", "卧室"])

        # 3. End-to-end Map-Reduce reflection with model-generated chunk summaries.
        for idx, entry in enumerate(episode_logs):
            await self.storage.append_life_log(entry)

        # Configure chunk_max_items=3 -> 3 chunks (Map x3) + 1 Reduce = 4 calls.
        map_reduce_responses = [
            json.dumps(
                {"chunk_summary": "上午事件：在卧室准备起床。"}, ensure_ascii=False
            ),
            json.dumps(
                {
                    "chunk_summary": "中午在客厅歇了会儿。",
                    "life_memories": [
                        {
                            "content": "中午决定好好休息",
                            "salience": 0.85,
                            "kind": "milestone",
                        }
                    ],
                    "evolution_hints": "午后更慵懒了",
                },
                ensure_ascii=False,
            ),
            json.dumps(
                {
                    "chunk_summary": "晚上精神又回来了。",
                    "life_memories": [],
                    "evolution_hints": "",
                },
                ensure_ascii=False,
            ),
            json.dumps(
                {
                    "daily_memory": "上午在卧室磨蹭，中午去客厅休息，晚上终于回血了。",
                    "life_memories": [
                        {
                            "content": "中午决定好好休息",
                            "salience": 0.85,
                            "kind": "milestone",
                        }
                    ],
                    "self_evolution": {
                        "traits": "更松弛从容",
                        "habits": "",
                        "obsessions": "",
                    },
                },
                ensure_ascii=False,
            ),
        ]
        chat = FakeProvider(map_reduce_responses, token_cost=10)
        cfg = self._base_config(
            reflect={
                "enabled": True,
                "hour": 23,
                "max_logs": 400,
                "chunk_max_items": 3,
                "chunk_max_chars": 4000,
                "enable_session_impressions": False,
                "enable_self_evolution": True,
            }
        )
        engine = ReflectionEngine(FakeContext({"chat": chat}), cfg, self.storage)
        ok = await engine.reflect_now(
            HomeostasisState(), local_dt=base_dt.replace(hour=23), force=True
        )
        self.assertTrue(ok)
        # 3 map calls + 1 reduce call
        self.assertEqual(len(chat.calls), 4)
        # Chunk 2 received 2-item overlap from chunk 1
        self.assertIn("[上文前情", chat.calls[1]["prompt"])
        # Reduce received all 3 model-generated time segments.
        reduce_prompt = chat.calls[3]["prompt"]
        self.assertIn("上午事件", reduce_prompt)
        self.assertIn("中午在客厅", reduce_prompt)
        self.assertIn("晚上精神又回来了", reduce_prompt)

        saved_mem = await self.storage.get_daily_memory(base_dt.date().isoformat())
        assert saved_mem is not None
        self.assertIn("上午在卧室磨蹭", saved_mem.summary)
        self.assertIn("晚上终于回血了", saved_mem.summary)
        milestones = await self.storage.list_life_memories(limit=5)
        self.assertEqual(milestones[0].content, "中午决定好好休息")
        self.assertEqual(
            (await self.storage.load_self_profile()).evolved_traits, "更松弛从容"
        )

    async def test_universal_search_api_replaces_rss_across_formats(self) -> None:
        recorded: list[tuple[str, str, dict[str, str], dict | None]] = []

        def fake_requester(method, url, headers, body, timeout):
            parsed_body = json.loads(body.decode("utf-8")) if body else None
            recorded.append((method, url, headers, parsed_body))
            if "bochaai.com" in url:
                return 200, json.dumps(
                    {
                        "data": {
                            "webPages": {
                                "value": [
                                    {"name": "博查结果", "snippet": "今天更新了新版本"}
                                ]
                            }
                        }
                    },
                    ensure_ascii=False,
                )
            if "serper.dev" in url:
                return 200, json.dumps(
                    {"organic": [{"title": "Serper新闻", "snippet": "独立游戏大卖"}]},
                    ensure_ascii=False,
                )
            if "searx" in url:
                return 200, json.dumps(
                    {"results": [{"title": "SearXNG条目", "content": "开源社区热议"}]},
                    ensure_ascii=False,
                )
            if "fallback405.example" in url:
                if method == "POST":
                    return 405, "Method Not Allowed"
                return 200, json.dumps(
                    {"answer": "降级GET成功拿到摘要"}, ensure_ascii=False
                )
            return 200, json.dumps(
                {"results": [{"title": "Tavily新闻", "content": "AI新动态"}]},
                ensure_ascii=False,
            )

        # 1. POST JSON (Tavily) + rotating interest_keywords on refresh (no RSS feeds)
        cfg_tavily = self._base_config(
            external={
                "enabled": True,
                "weather_enabled": False,
                "rss_feeds": [],
                "interest_keywords": ["AI", "游戏"],
                "search_api_url": "https://api.tavily.com/search",
                "search_api_key": "tvly-test-key",
                "search_api_method": "auto",
                "max_sparks": 5,
                "refresh_minutes": 30,
                "request_timeout_seconds": 5,
            }
        )
        world = WorldSparkProvider(
            cfg_tavily, http_requester=fake_requester, clock=lambda: 1000.0
        )
        ctx1 = await world.refresh()
        self.assertEqual(ctx1.sparks, ["Tavily新闻 — AI新动态"])
        self.assertEqual(recorded[-1][0], "POST")
        self.assertEqual(recorded[-1][2]["Authorization"], "Bearer tvly-test-key")
        self.assertEqual(recorded[-1][3]["query"], "AI")

        await world.refresh()
        self.assertEqual(recorded[-1][3]["query"], "游戏")

        # 2. On-demand explore via search_sparks (Bocha nested format)
        cfg_bocha = self._base_config(
            external={
                "enabled": True,
                "rss_feeds": [],
                "search_api_url": "https://api.bochaai.com/v1/web-search",
                "search_api_key": "bocha-key",
                "max_sparks": 3,
                "request_timeout_seconds": 5,
            }
        )
        bocha_world = WorldSparkProvider(cfg_bocha, http_requester=fake_requester)
        hits = await bocha_world.search_sparks("新版本", limit=2)
        self.assertEqual(hits, ["博查结果 — 今天更新了新版本"])
        self.assertEqual(recorded[-1][3]["count"], 2)

        # 3. Serper format (uses q + X-API-KEY)
        cfg_serper = self._base_config(
            external={
                "enabled": True,
                "rss_feeds": [],
                "search_api_url": "https://google.serper.dev/search",
                "search_api_key": "serper-key",
                "request_timeout_seconds": 5,
            }
        )
        serper_world = WorldSparkProvider(cfg_serper, http_requester=fake_requester)
        self.assertEqual(
            await serper_world.search_sparks("独立游戏", limit=2),
            ["Serper新闻 — 独立游戏大卖"],
        )
        self.assertEqual(recorded[-1][2]["X-API-KEY"], "serper-key")
        self.assertEqual(recorded[-1][3]["q"], "独立游戏")

        # 4. SearXNG GET auto-detection + format=json
        cfg_searx = self._base_config(
            external={
                "enabled": True,
                "rss_feeds": [],
                "search_api_url": "https://searx.local/search",
                "search_api_key": "",
                "request_timeout_seconds": 5,
            }
        )
        searx_world = WorldSparkProvider(cfg_searx, http_requester=fake_requester)
        self.assertEqual(
            await searx_world.search_sparks("开源", limit=2),
            ["SearXNG条目 — 开源社区热议"],
        )
        self.assertEqual(recorded[-1][0], "GET")
        self.assertIn("format=json", recorded[-1][1])

        # 5. POST 405 auto-falls back to GET
        cfg_405 = self._base_config(
            external={
                "enabled": True,
                "rss_feeds": [],
                "search_api_url": "https://fallback405.example/api",
                "search_api_key": "",
                "request_timeout_seconds": 5,
            }
        )
        world_405 = WorldSparkProvider(cfg_405, http_requester=fake_requester)
        self.assertEqual(
            await world_405.search_sparks("测试", limit=2),
            ["降级GET成功拿到摘要"],
        )
        self.assertEqual(recorded[-2][0], "POST")
        self.assertEqual(recorded[-1][0], "GET")

    async def test_all_prompts_are_neutral_without_behavioral_bias(self) -> None:
        from core.attention_drift import build_attention_drift_prompt_block
        from core.consciousness import BRAINSTEM_SYSTEM_PROMPT
        from core.interaction import _PROACTIVE_SYSTEM_PROMPT
        from core.reflection import (
            CHUNK_REFLECT_PROMPT,
            REFLECT_SYSTEM_PROMPT,
            REFLECT_WITH_IMPRESSIONS_PROMPT,
        )
        from core.session_absence import wrap_absence_block

        biased_phrases = (
            "吐槽",
            "发牢骚",
            "犯懒",
            "三分钟热度",
            "半途而废",
            "熬夜打游戏",
            "想敷衍就短回",
            "脑子突然亮了一下",
            "碎碎念",
            "补刀",
            "插一嘴",
            "口癖",
            "沉迷",
            "发呆放空",
        )

        drift_blocks = [
            build_attention_drift_prompt_block(
                True,
                locale=locale,
                drift_level=drift,
                anchor_policy=anchor,
                reaction_style=reaction,
            )
            for locale in ("zh-CN", "en-US", "ja-JP")
            for drift in ("subtle", "active", "scattered", "wild")
            for anchor in ("strict", "balanced", "loose")
            for reaction in ("reserved", "natural", "lively")
        ]

        neutral_cfg = self._base_config(social={"multi_bubble_enabled": False})
        neutral_cfg["persona"] = {
            "role_name": "测试角色",
            "core_tags": "",
            "full_persona": "",
            "playful_meta_rules": "",
        }
        coupler_no_bubble = InteractionCoupler(
            FakeContext({"chat": FakeProvider(["你好"])}),
            neutral_cfg,
            self.storage,
        )
        await coupler_no_bubble.generate_proactive_text(
            umo=UMO,
            state=HomeostasisState(),
            decision=parse_decision_json(
                '{"current_action":"看书","want_to_talk":true}'
            ),
            recent_logs=[],
            world_lines=["天气：晴"],
        )
        proactive_prompt_no_bubble = coupler_no_bubble.context.providers["chat"].calls[
            0
        ]["prompt"]
        proactive_sys_no_bubble = coupler_no_bubble.context.providers["chat"].calls[0][
            "system_prompt"
        ]
        self.assertNotIn("|||", proactive_prompt_no_bubble)
        self.assertNotIn("|||", proactive_sys_no_bubble)

        passive_patch = coupler_no_bubble.build_passive_context_patch(
            HomeostasisState(), world_lines=["天气：晴"]
        )
        state_note = HomeostasisEngine().build_state_note(
            state=HomeostasisState(),
            recent_actions=[],
            mind_threads=[],
            radar=[],
            sparks=["天气：晴"],
        )

        all_texts = [
            BRAINSTEM_SYSTEM_PROMPT,
            _PROACTIVE_SYSTEM_PROMPT,
            REFLECT_SYSTEM_PROMPT,
            REFLECT_WITH_IMPRESSIONS_PROMPT,
            CHUNK_REFLECT_PROMPT,
            wrap_absence_block("测试间隔"),
            passive_patch,
            state_note,
            proactive_prompt_no_bubble,
            proactive_sys_no_bubble,
            *drift_blocks,
        ]
        for text in all_texts:
            for phrase in biased_phrases:
                self.assertNotIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
