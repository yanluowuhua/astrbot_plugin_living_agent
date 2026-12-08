"""AstrBot Resident Consciousness Agent plugin entry point."""

from __future__ import annotations

import asyncio
from datetime import datetime
from datetime import time as dt_time
from pathlib import Path
from typing import Any

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import ProviderRequest
from astrbot.api.star import Context, Star, StarTools, register

from .core import (
    BystanderBuffer,
    BystanderMessage,
    ConsciousnessLoop,
    HomeostasisEngine,
    InteractionCoupler,
    ResidentStorage,
    SessionAbsenceTracker,
    SignalClassifier,
    build_attention_drift_block_for_chat,
    extract_keywords,
    infer_is_group_from_event,
    make_temp_text_part,
)
from .core.models import LifeLogEntry, now_ts
from .core.page_api import PluginPageApi


@register(
    "astrbot_plugin_living_agent",
    "ResidentConsciousness",
    "AstrBot 常驻意识流插件：24h 后台生命时钟、双环解耦与知情共玩体验",
    "0.4.0",
)
class ResidentConsciousnessPlugin(Star):
    """Main AstrBot Star class orchestrating resident consciousness lifecycle."""

    _ADMIN_ONLY = filter.permission_type(filter.PermissionType.ADMIN)

    def __init__(
        self,
        context: Context,
        config: AstrBotConfig | dict[str, Any] | None = None,
    ) -> None:
        super().__init__(context)
        self.config: AstrBotConfig | dict[str, Any] = (
            config if config is not None else {}
        )

        # StarTools.get_data_dir() inspects caller frame; resolve it here in main.py.
        data_dir: Path = StarTools.get_data_dir()
        self.storage = ResidentStorage(data_dir / "resident_consciousness.db")
        self.storage.init_db_sync()

        self.perception = BystanderBuffer()
        self.classifier = SignalClassifier()
        self.homeostasis = HomeostasisEngine(self.config)
        self.absence_tracker = SessionAbsenceTracker()
        self.interaction = InteractionCoupler(
            context, self.config, self.storage, absence_tracker=self.absence_tracker
        )
        self.loop = ConsciousnessLoop(
            context=context,
            config=self.config,
            storage=self.storage,
            homeostasis=self.homeostasis,
            perception=self.perception,
            interaction=self.interaction,
            offline_tracker=self.absence_tracker,
        )
        self._blocked_umos: set[str] = {
            str(u).strip()
            for u in (self.config.get("social", {}).get("blocked_umos") or [])
            if str(u).strip()
        }
        self._known_enabled_umos: set[str] = set()
        self._last_passive_anchor_at: dict[str, float] = {}
        self._boot_synced = False
        self.page_api = PluginPageApi(self)
        self.page_api.register()
        logger.info(
            "ResidentConsciousnessPlugin constructed (db=%s); awaiting activation.",
            self.storage.db_path,
        )

    async def _ensure_boot_sync(self) -> None:
        """Run one-time boot DB sync off the event loop."""
        if self._boot_synced:
            return
        (
            self._blocked_umos,
            self._known_enabled_umos,
            last_seen_map,
        ) = await asyncio.to_thread(self._sync_sessions_on_boot)
        self.absence_tracker.load_from_map(last_seen_map)
        self._boot_synced = True
        logger.info(
            "ResidentConsciousness boot sync done (active_umos=%d, blocked_umos=%d).",
            len(self._known_enabled_umos),
            len(self._blocked_umos),
        )

    def _sync_sessions_on_boot(self) -> tuple[set[str], set[str], dict[str, float]]:
        """Apply the configured blacklist over persisted session profiles."""
        blocked = {
            str(u).strip()
            for u in (self.config.get("social", {}).get("blocked_umos") or [])
            if str(u).strip()
        }
        for umo in blocked:
            self.storage.set_session_enabled_sync(umo, False)
        enabled: set[str] = set()
        for profile in self.storage.list_enabled_sessions_sync():
            if profile.umo in blocked:
                self.storage.set_session_enabled_sync(profile.umo, False)
            else:
                enabled.add(profile.umo)
        last_seen_map = self.storage.load_session_last_seen_sync()
        return blocked, enabled, last_seen_map

    def is_session_blocked(self, umo: str) -> bool:
        """Return True when ``umo`` is in the do-not-disturb blacklist."""
        return not umo or umo in self._blocked_umos

    async def _ensure_session_active(self, umo: str) -> bool:
        """Auto-register any non-blocked session that interacts with the bot."""
        if self.is_session_blocked(umo):
            return False
        if umo not in self._known_enabled_umos:
            try:
                await self.storage.set_session_enabled(umo, True)
            except Exception as exc:  # noqa: BLE001 - best-effort discovery
                logger.warning("Failed to auto-register session %s: %s", umo, exc)
                return False
            self._known_enabled_umos.add(umo)
        return True

    def _save_config_if_supported(self) -> None:
        save_fn = getattr(self.config, "save_config", None)
        if callable(save_fn):
            save_fn()

    @staticmethod
    def _is_command_text(text: str) -> bool:
        """Return True for command-style messages that must bypass sleep mute."""
        stripped = str(text or "").lstrip()
        # Group commands are often sent as "@bot /rc status"; inspect the first
        # couple of tokens instead of only the very first character.
        tokens = stripped.split()
        return any(token.startswith(("/", "／")) for token in tokens[:2])

    @staticmethod
    def _is_admin_event(event: AstrMessageEvent) -> bool:
        """Best-effort admin check for the sleep-time command bypass."""
        checker = getattr(event, "is_admin", None)
        if not callable(checker):
            return False
        try:
            return bool(checker())
        except Exception:  # noqa: BLE001 - never let permission checks crash events
            return False

    async def initialize(self) -> None:
        """AstrBot activation/reload hook: sync boot state and start the loop."""
        await self._ensure_boot_sync()
        if not self.config.get("enabled", True):
            logger.info("ResidentConsciousnessPlugin is disabled via config.")
            return
        await self.loop.start()

    @filter.on_astrbot_loaded()
    async def on_astrbot_loaded(self) -> None:
        """Compatibility hook for AstrBot versions that only fire on boot."""
        await self._ensure_boot_sync()
        if not self.config.get("enabled", True):
            logger.info("ResidentConsciousnessPlugin is disabled via config.")
            return
        await self.loop.start()

    async def terminate(self) -> None:
        """Gracefully cancel the background consciousness loop and flush SQLite."""
        await self.loop.stop()
        batch = self.absence_tracker.pop_dirty()
        if batch:
            try:
                await self.storage.batch_update_last_seen(batch)
            except Exception as exc:  # noqa: BLE001 - best-effort shutdown flush
                self.absence_tracker.restore_dirty(batch)
                logger.warning(
                    "Failed to flush session last_seen on terminate: %s", exc
                )

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def on_bystander_message(self, event: AstrMessageEvent) -> None:
        """0-LLM bystander listener for all non-blacklisted sessions."""
        if not self.config.get("enabled", True):
            return
        if not self.config.get("social", {}).get("enable_bystander_listener", True):
            return
        umo = event.unified_msg_origin
        if self.is_session_blocked(umo):
            return
        await self._ensure_session_active(umo)

        msg = BystanderMessage(
            umo=umo,
            sender_id=str(event.get_sender_id() or ""),
            sender_name=str(event.get_sender_name() or ""),
            text=str(event.message_str or ""),
            is_at_bot=bool(getattr(event, "is_at_or_wake_command", False)),
            is_group=bool(event.get_group_id()),
        )
        self.perception.push(msg)
        try:
            sends_enabled = (
                int(self.config.get("social", {}).get("daily_proactive_limit", 3)) != 0
            )
        except (TypeError, ValueError):
            sends_enabled = True
        can_defer = (
            self.loop.state.is_initialized
            and sends_enabled
            and not self.config.get("debug", {}).get("dry_run", True)
        )
        if msg.is_at_bot and can_defer:
            is_admin_cmd = self._is_command_text(msg.text) and self._is_admin_event(
                event
            )
            sleeping = self.loop.state.is_sleeping
            if sleeping:
                # AI 自主睡眠期间被 @：先挂进待办，等醒来后的心跳补回。
                # 管理员指令仍然放行，避免夜里无法运维。
                suppress = bool(
                    self.config.get("social", {}).get("sleep_suppress_replies", True)
                )
                if suppress and not is_admin_cmd:
                    try:
                        await self.storage.append_pending_mention(umo, msg.text)
                    except Exception as exc:  # noqa: BLE001 - DB failure must not mute the bot
                        logger.warning(
                            "Failed to queue sleep mention for %s: %s", umo, exc
                        )
                    else:
                        event.stop_event()
            elif not is_admin_cmd:
                # 清醒态也拥有自由意志：社交电量见底或专注高唤醒时可自主挂起，晚点再回。
                reply_now, defer_reason = (
                    self.interaction.evaluate_awake_reply_disposition(
                        self.loop.state, is_group=msg.is_group
                    )
                )
                if not reply_now:
                    try:
                        await self.storage.append_pending_mention(umo, msg.text)
                    except Exception as exc:  # noqa: BLE001 - DB failure must not mute the bot
                        logger.warning(
                            "Failed to defer awake mention for %s: %s", umo, exc
                        )
                    else:
                        logger.debug("Awake @ deferred for %s: %s", umo, defer_reason)
                        event.stop_event()
                else:
                    # 即刻回复时清掉旧的待办，避免后续重复补回。
                    try:
                        await self.storage.clear_pending_mentions(umo)
                    except Exception as exc:  # noqa: BLE001 - best-effort cleanup
                        logger.warning(
                            "Failed to clear pending mentions for %s: %s", umo, exc
                        )
        deltas = self.classifier.classify(msg)
        state = self.loop.state
        if not state.is_initialized:
            return
        state.boredom += deltas.get("boredom", 0.0)
        state.arousal += deltas.get("arousal", 0.0)
        state.valence += deltas.get("valence", 0.0)
        state.social_battery += deltas.get("social_battery", 0.0)
        state.normalize()

    async def _record_passive_life_anchor(
        self,
        event: AstrMessageEvent,
        umo: str,
        msg_text: str,
        keywords: list[str],
    ) -> None:
        """Record a throttled AI-perspective anchor in life_logs for passive replies."""
        if not self.loop.state.is_initialized:
            return
        if not msg_text.strip() or self._is_command_text(msg_text):
            return
        try:
            cooldown_min = int(
                self.config.get("social", {}).get("passive_life_anchor_minutes", 15)
            )
        except (TypeError, ValueError):
            cooldown_min = 15
        if cooldown_min <= 0:
            return

        now = now_ts()
        last_at = self._last_passive_anchor_at.get(umo, 0.0)
        if last_at > 0.0 and (now - last_at) < cooldown_min * 60.0:
            return

        state = self.loop.state
        is_group = False
        getter = getattr(event, "get_group_id", None)
        if callable(getter):
            try:
                is_group = bool(getter())
            except Exception:  # noqa: BLE001 - best-effort flag
                is_group = False
        scene_label = "群聊里" if is_group else "私聊里"
        topic = "、".join(keywords[:3]) if keywords else "闲聊"
        entry = LifeLogEntry(
            created_at=now,
            location=state.location,
            action=f"在{scene_label}聊了会「{topic}」"[:80],
            inner_thought=(
                f"({umo}) 当时心情{state.emotion_label().value}，精力{state.energy:.0%}"
            )[:300],
            mood_label=state.emotion_label().value,
            want_to_talk=False,
            target_umo=umo,
            spoken_text="",
            token_cost=0,
        )
        try:
            await self.storage.append_life_log(entry)
            self._last_passive_anchor_at[umo] = now
        except Exception as exc:  # noqa: BLE001 - anchor is best-effort
            logger.debug("Failed to record passive life anchor for %s: %s", umo, exc)

    @filter.on_llm_request()
    async def on_llm_request(
        self, event: AstrMessageEvent, req: ProviderRequest
    ) -> None:
        """Inject subtle live state, attention drift & offline gradation into passive replies."""
        if not self.config.get("enabled", True):
            return
        await self._ensure_boot_sync()
        umo = event.unified_msg_origin
        if self.is_session_blocked(umo):
            return
        await self._ensure_session_active(umo)

        msg_text = str(getattr(event, "message_str", "") or "")
        keywords = extract_keywords(msg_text, limit=4)
        # The host's after_message_sent hook can run even after adapter errors.
        # Commit only after the adapter's actual send coroutine succeeds. Keep
        # candidates on the event so failed requests leave no database row or
        # global pending entries, and repeated LLM turns do not wrap send again.
        event._rc_anchor_candidate = (umo, msg_text, keywords)
        if not getattr(event, "_rc_anchor_wrapped", False):
            original_send = getattr(event, "send", None)
            if callable(original_send):

                async def confirmed_send(message, *args, **kwargs):
                    try:
                        result = await original_send(message, *args, **kwargs)
                    except BaseException:
                        event._rc_anchor_candidate = None
                        raise
                    candidate = getattr(event, "_rc_anchor_candidate", None)
                    if (
                        result is not False
                        and candidate
                        and getattr(message, "chain", None)
                        and not getattr(event, "_rc_anchor_streaming", False)
                    ):
                        event._rc_anchor_candidate = None
                        if self.config.get(
                            "enabled", True
                        ) and not self.is_session_blocked(candidate[0]):
                            await self._record_passive_life_anchor(event, *candidate)
                    return result

                event.send = confirmed_send
            original_stream = getattr(event, "send_streaming", None)
            if callable(original_stream):

                async def confirmed_stream(stream, *args, **kwargs):
                    has_content = False

                    async def observed_stream():
                        nonlocal has_content
                        async for chunk in stream:
                            if getattr(chunk, "chain", None) and getattr(
                                chunk, "type", ""
                            ) not in {
                                "break",
                                "reasoning",
                                "audio_chunk",
                                "tool_call",
                                "agent_stats",
                            }:
                                has_content = True
                            yield chunk

                    event._rc_anchor_streaming = True
                    try:
                        result = await original_stream(
                            observed_stream(), *args, **kwargs
                        )
                    except BaseException:
                        event._rc_anchor_candidate = None
                        raise
                    finally:
                        event._rc_anchor_streaming = False
                    candidate = getattr(event, "_rc_anchor_candidate", None)
                    if has_content and candidate and result is not False:
                        event._rc_anchor_candidate = None
                        if self.config.get(
                            "enabled", True
                        ) and not self.is_session_blocked(candidate[0]):
                            await self._record_passive_life_anchor(event, *candidate)
                    return result

                event.send_streaming = confirmed_stream
            event._rc_anchor_wrapped = True

        if self.loop.state.is_initialized and self.config.get("social", {}).get(
            "enable_passive_state_injection", True
        ):
            memories = []
            profile = None
            self_profile = None
            recalled_memories: list[str] = []
            use_impressions = bool(
                self.config.get("reflect", {}).get("enable_session_impressions", False)
            )
            try:
                memories = await self.storage.get_recent_daily_memories(limit=1)
                if use_impressions:
                    profile = await self.storage.get_session_profile(umo)
                self_profile = await self.storage.load_self_profile()
                if keywords:
                    recalled_memories = await self.storage.search_inner_memories(
                        " ".join(keywords), limit=2
                    )
            except Exception as exc:  # noqa: BLE001 - context injection is best-effort
                logger.warning("Failed to load passive context: %s", exc)
            daily_memory = memories[0].summary if memories else ""
            patch = self.interaction.build_passive_context_patch(
                self.loop.state,
                world_lines=self.loop.world.peek().as_lines(),
                daily_memory=daily_memory,
                session_impression=profile.impression_summary if profile else "",
                self_profile=self_profile,
                recalled_memories=recalled_memories,
            )
            req.system_prompt = f"{req.system_prompt or ''}\n\n{patch}".strip()

        drift_block = build_attention_drift_block_for_chat(
            self.config, infer_is_group_from_event(event)
        )
        if drift_block:
            req.system_prompt = (
                f"{req.system_prompt or ''}\n\n{drift_block.strip()}".strip()
            )

        absence_block = self.absence_tracker.process_request(umo, self.config)
        if absence_block:
            extra_parts = getattr(req, "extra_user_content_parts", None)
            if isinstance(extra_parts, list):
                extra_parts.append(make_temp_text_part(absence_block))

    # ------------------------------------------------------------------
    # Admin management & debug commands (/rc ...)
    # ------------------------------------------------------------------

    @filter.command_group("rc")
    @filter.permission_type(filter.PermissionType.ADMIN)
    def rc(self) -> None:
        """常驻意识流插件管理指令组。"""

    @_ADMIN_ONLY
    @rc.command("status")
    async def rc_status(self, event: AstrMessageEvent):
        """查看当前常驻意识流状态与黑名单状态。"""
        state = self.loop.state
        umo = event.unified_msg_origin
        is_blocked = self.is_session_blocked(umo)
        if not state.is_initialized:
            yield event.plain_result(
                "【常驻意识流状态】\n等待模型依据当前人格生成首次状态，尚未开始生活演进。"
            )
            return
        next_wake_str = (
            datetime.fromtimestamp(state.next_wake_at).strftime("%H:%M:%S")
            if state.next_wake_at > 0
            else "待安排"
        )
        awake_hours = (
            max(0.0, (now_ts() - state.awake_since) / 3600.0)
            if not state.is_sleeping and state.awake_since > 0
            else 0.0
        )
        sleep_status = (
            f"自主睡眠中（预计 {next_wake_str} 醒来）"
            if state.is_sleeping
            else f"清醒（已连续清醒 {awake_hours:.1f} 小时）"
        )
        drift_on = bool(self.config.get("attention_drift", {}).get("enabled", True))
        absence_on = bool(self.config.get("session_absence", {}).get("enabled", True))
        text = (
            f"【常驻意识流状态】\n"
            f"- 后台循环：{'运行中' if self.loop.is_running else '未运行'}\n"
            f"- 作息状态：{sleep_status}\n"
            f"- 当前场景：{state.location}\n"
            f"- 当前状态：{state.current_action}\n"
            f"- 情绪象限：{state.emotion_label().value} (v={state.valence:.2f}, a={state.arousal:.2f})\n"
            f"- 精力/社交/无聊：{state.energy:.2f} / {state.social_battery:.2f} / {state.boredom:.2f}\n"
            f"- 下次脉冲：{next_wake_str}\n"
            f"- 感知增强：注意力漂移={'开启' if drift_on else '关闭'} | 会话久别感知={'开启' if absence_on else '关闭'}\n"
            f"- 活跃互动会话：{len(self._known_enabled_umos)} 个 | 黑名单屏蔽：{len(self._blocked_umos)} 个（当前会话：{'黑名单·一般回复模式' if is_blocked else '已放行接入意识流'}）"
        )
        yield event.plain_result(text)

    async def _set_session_blocked(self, umo: str, blocked: bool) -> None:
        if blocked:
            await self.storage.set_session_enabled(umo, False)
            self._blocked_umos.add(umo)
            self._known_enabled_umos.discard(umo)
        else:
            self._blocked_umos.discard(umo)
            await self.storage.set_session_enabled(umo, True)
            self._known_enabled_umos.add(umo)

        social_cfg = self.config.setdefault("social", {})
        items = [
            str(u).strip()
            for u in (social_cfg.get("blocked_umos") or [])
            if str(u).strip()
        ]
        if blocked and umo not in items:
            items.append(umo)
        elif not blocked:
            items = [u for u in items if u != umo]
        social_cfg["blocked_umos"] = items
        self._save_config_if_supported()

    @_ADMIN_ONLY
    @rc.command("mute")
    async def rc_mute(self, event: AstrMessageEvent):
        """将当前会话加入免打扰黑名单（仅走 AstrBot 一般回复流程）。"""
        umo = event.unified_msg_origin
        await self._set_session_blocked(umo, True)
        yield event.plain_result(
            f"已将会话 `{umo}` 加入黑名单：不再旁听、不主动发言、不延迟拦截，进入一般回复流程。"
        )

    @_ADMIN_ONLY
    @rc.command("unmute")
    async def rc_unmute(self, event: AstrMessageEvent):
        """将当前会话移出黑名单，重新纳入常驻意识流。"""
        umo = event.unified_msg_origin
        await self._set_session_blocked(umo, False)
        yield event.plain_result(f"已将会话 `{umo}` 移出黑名单，恢复接入常驻意识流。")

    @_ADMIN_ONLY
    @rc.command("bind")
    async def rc_bind(self, event: AstrMessageEvent):
        """兼容指令：移出黑名单并接入常驻意识流（等同 /rc unmute）。"""
        umo = event.unified_msg_origin
        await self._set_session_blocked(umo, False)
        yield event.plain_result(
            f"已放行会话 `{umo}` 接入常驻意识流（默认已放行所有互动会话）。"
        )

    @_ADMIN_ONLY
    @rc.command("unbind")
    async def rc_unbind(self, event: AstrMessageEvent):
        """兼容指令：加入黑名单并切回一般回复流程（等同 /rc mute）。"""
        umo = event.unified_msg_origin
        await self._set_session_blocked(umo, True)
        yield event.plain_result(f"已将会话 `{umo}` 加入黑名单，切回一般回复流程。")

    @_ADMIN_ONLY
    @rc.command("tick")
    async def rc_tick(self, event: AstrMessageEvent):
        """手动触发一次脉冲心跳（调试用）。"""
        woke = await self.loop.run_once(force_wake=True)
        if not woke:
            yield event.plain_result(
                "模型本次未返回有效状态，未生成生活记录；请检查提供商配置与运行日志。"
            )
            return
        logs = await self.storage.get_recent_life_logs(limit=1)
        latest = logs[0].inner_thought if logs else "无记录"
        yield event.plain_result(
            f"已执行一次手动心跳（woke={woke}）。\n"
            f"当前动作：{self.loop.state.current_action}\n"
            f"最新内心记录：{latest}"
        )

    @_ADMIN_ONLY
    @rc.command("diary")
    async def rc_diary(self, event: AstrMessageEvent):
        """查看最近内心日记与日记忆。"""
        logs = await self.storage.get_recent_life_logs(limit=8)
        memories = await self.storage.get_recent_daily_memories(limit=2)
        lines = ["【最近内心日记】"]
        if memories:
            lines.append("· 日记忆")
            for memory in memories:
                lines.append(f"  [{memory.date}] {memory.summary[:150]}")
        if not logs:
            lines.append("- 暂无生活记录")
        for entry in logs:
            stamp = datetime.fromtimestamp(entry.created_at).strftime("%m-%d %H:%M")
            line = f"- {stamp} [{entry.location}] {entry.action}"
            if entry.inner_thought:
                line += f"：{entry.inner_thought[:90]}"
            if entry.spoken_text:
                line += f"（说：{entry.spoken_text[:60]}）"
            lines.append(line)
        yield event.plain_result("\n".join(lines))

    @_ADMIN_ONLY
    @rc.command("stats")
    async def rc_stats(self, event: AstrMessageEvent):
        """查看 Token 消费与主动发言统计。"""
        today_start = datetime.combine(datetime.now().date(), dt_time.min).timestamp()
        total_tokens, total_logs = await self.storage.token_stats_since(0)
        today_tokens, today_logs = await self.storage.token_stats_since(today_start)
        proactive_today = await self.storage.count_proactive_since(today_start)
        yield event.plain_result(
            f"【常驻意识流统计】\n"
            f"- 累计脉冲记录：{total_logs} 条\n"
            f"- 累计 Token：{total_tokens}\n"
            f"- 今日脉冲记录：{today_logs} 条\n"
            f"- 今日 Token：{today_tokens}\n"
            f"- 今日主动发言：{proactive_today} 条"
        )

    @_ADMIN_ONLY
    @rc.command("resetcooldown")
    async def rc_reset_cooldown(self, event: AstrMessageEvent):
        """重置当前会话的主动发言冷却与今日计数（调试用）。"""
        umo = event.unified_msg_origin
        profile = await self.storage.get_session_profile(umo)
        if profile is None:
            yield event.plain_result(f"当前会话 `{umo}` 尚未绑定，无需重置。")
            return
        profile.last_proactive_at = 0.0
        profile.proactive_count_today = 0
        profile.proactive_date = ""
        await self.storage.upsert_session_profile(profile)
        yield event.plain_result(f"已重置会话 `{umo}` 的主动发言冷却与今日计数。")

    @_ADMIN_ONLY
    @rc.command("sparks")
    async def rc_sparks(self, event: AstrMessageEvent):
        """查看当前缓存的外部灵感火花。"""
        world_ctx = await self.loop.world.get_context()
        lines = world_ctx.as_lines()
        body = (
            "\n".join(f"- {line}" for line in lines)
            if lines
            else "暂无外部线索（未配置天气/RSS，或刷新失败）"
        )
        yield event.plain_result(f"【外部灵感火花】\n{body}")

    @_ADMIN_ONLY
    @rc.command("reflect")
    async def rc_reflect(self, event: AstrMessageEvent):
        """手动触发一次睡前复盘（会覆盖今日已有日记忆）。"""
        ok = await self.loop.reflect_now()
        if ok:
            memory = await self.storage.get_daily_memory(
                datetime.now().date().isoformat()
            )
            summary = memory.summary if memory else "无"
            yield event.plain_result(f"已完成今日复盘：\n{summary}")
        else:
            yield event.plain_result(
                "本次未生成复盘：可能没有生活日志或模型调用失败，请查看运行日志。"
            )

    @_ADMIN_ONLY
    @rc.command("self")
    async def rc_self(self, event: AstrMessageEvent):
        """查看 AI 当前自主演化出的性格微调、作息漂移与近期惦记。"""
        profile = await self.storage.load_self_profile()
        if profile.is_empty():
            yield event.plain_result("当前还没有自主演化记录，仍完全沿用初始配置。")
            return
        lines = ["【AI 自主演化档案】"]
        if profile.evolved_traits.strip():
            lines.append(f"- 性格微调：{profile.evolved_traits.strip()}")
        if profile.evolved_habits.strip():
            lines.append(f"- 习惯漂移：{profile.evolved_habits.strip()}")
        if profile.current_obsessions.strip():
            lines.append(f"- 最近惦记：{profile.current_obsessions.strip()}")
        yield event.plain_result("\n".join(lines))

    @_ADMIN_ONLY
    @rc.command("resetself")
    async def rc_reset_self(self, event: AstrMessageEvent):
        """清空 AI 自主演化档案，恢复初始配置状态。"""
        await self.storage.reset_self_profile()
        yield event.plain_result("已重置 AI 自主演化档案，恢复为初始人设配置。")

    @_ADMIN_ONLY
    @rc.command("memory")
    async def rc_memory(self, event: AstrMessageEvent):
        """查看 AI 自己的长期生命印记与近期日记忆。"""
        life_memories = await self.storage.list_life_memories(limit=8)
        daily_memories = await self.storage.get_recent_daily_memories(limit=3)
        use_impressions = bool(
            self.config.get("reflect", {}).get("enable_session_impressions", False)
        )
        lines = [
            f"【AI 自身生命记忆】（会话印象：{'开启' if use_impressions else '已让渡给外部记忆插件'}）"
        ]
        lines.append("· 长期生命印记")
        if life_memories:
            for mem in life_memories:
                lines.append(f"  - [{mem.kind} | {mem.salience:.2f}] {mem.content}")
        else:
            lines.append("  - 暂无长期生命印记")
        lines.append("· 近期日记忆")
        if daily_memories:
            for dm in daily_memories:
                lines.append(f"  - [{dm.date}] {dm.summary}")
        else:
            lines.append("  - 暂无日记忆")
        yield event.plain_result("\n".join(lines))
