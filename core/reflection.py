"""M5: daily reflection that compresses life logs and updates impressions."""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, time as dt_time, timedelta
from typing import TYPE_CHECKING, Any

from .llm import call_text_chat, resolve_provider
from .models import (
    AgentSelfProfile,
    HomeostasisState,
    LifeLogEntry,
    LifeMemory,
    SessionProfile,
    clamp01,
)
from .storage import ResidentStorage

if TYPE_CHECKING:
    from astrbot.api.star import Context

logger = logging.getLogger("astrbot")

REFLECT_SYSTEM_PROMPT = """你是常驻角色扮演 Agent 的“自身生命记忆整理与自我演化器”。
你只负责整理【角色自己】的经历、心境变化、长期生活印记与自身状态演变；不要记录“某位用户叫什么/喜欢什么”等外部用户档案（这些由专门的记忆插件管理）。
只输出一个合法 JSON 对象，不要 Markdown 代码块，不要任何解释。字段：
{
  "daily_memory": "用角色第一人称写的 2-4 句当天自身生活回顾，如实反映当天经历与感受，不要流水账",
  "life_memories": [
    {"content": "可选：今天发生的值得长期记住的自身重要经历或心境转折（不超过80字）", "salience": 0.8, "kind": "milestone"}
  ],
  "self_evolution": {
    "traits": "可选：近期性格或社交态度的自然微调（无变化留空，不超过80字）",
    "habits": "可选：近期作息或生活习惯的自然变化（无变化留空，不超过80字）",
    "obsessions": "可选：近期持续关注或在意的事情（无变化留空，不再关注填无，不超过80字）"
  }
}

规则：
- 只根据提供的当天日志总结，不要编造没发生的事。
- life_memories 宁缺毋滥：只记录确实值得日后保留的自身重要事件或心境转折，日常琐事不要写入，没有就输出空数组。
- self_evolution 应客观反映近期经历带来的自然演变，没有明显变化就留空。
"""

REFLECT_WITH_IMPRESSIONS_PROMPT = """你是常驻角色扮演 Agent 的记忆整理与自我演化器。
只输出一个合法 JSON 对象，不要 Markdown 代码块，不要任何解释。字段：
{
  "daily_memory": "用角色第一人称写的 2-4 句当天生活回顾，如实反映当天经历与感受，不要流水账",
  "life_memories": [
    {"content": "可选：今天发生的值得长期记住的自身重要经历或心境转折（不超过80字）", "salience": 0.8, "kind": "milestone"}
  ],
  "impressions": [
    {"umo": "会话 umo", "summary": "对这个会话的客观印象更新，不超过60字"}
  ],
  "self_evolution": {
    "traits": "可选：近期性格或社交态度的自然微调（无变化留空，不超过80字）",
    "habits": "可选：近期作息或生活习惯的自然变化（无变化留空，不超过80字）",
    "obsessions": "可选：近期持续关注或在意的事情（无变化留空，不再关注填无，不超过80字）"
  }
}

规则：
- 只根据提供的当天日志总结，不要编造没发生的事。
- life_memories 宁缺毋滥：只记录角色自己的重要生活节点或心境转折，日常琐事输出空数组。
- 印象要渐进式更新，可以保留旧印象里的合理部分，不要轻易下绝对结论；impressions 只填日志里实际出现过的 umo。
- self_evolution 应客观反映近期经历带来的自然演变，没有明显变化就留空。
"""

CHUNK_REFLECT_PROMPT = """你是常驻角色扮演 Agent 的“分段日志整理器”。
现在只提供一天当中某一段时间的日志，请把它整理成结构化阶段摘要，供稍后合并成全天记忆。
只输出一个合法 JSON 对象，不要 Markdown 代码块，不要任何解释。字段：
{
  "chunk_summary": "1-3句第一人称阶段总结，概括这一时段做过什么、聊过什么以及状态变化",
  "life_memories": [
    {"content": "可选：本时段值得长期记住的自身重要经历或转折（没有就空数组）", "salience": 0.8, "kind": "milestone"}
  ],
  "evolution_hints": "可选：本时段体现出的性格、作息或持续关注点的变化线索（没有留空）",
  "impressions": [
    {"umo": "可选：仅当需要记录会话印象时填写", "summary": "本时段对该会话的印象"}
  ]
}

规则：
- 若提供了“[上文前情]”，仅用于理解因果衔接，不要把上文重复写进 chunk_summary。
- 只根据本段日志总结，不要编造没发生的事。
"""

_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")


def _format_log_line(entry: LifeLogEntry) -> str:
    stamp = datetime.fromtimestamp(entry.created_at).strftime("%H:%M")
    line = f"- {stamp} [{entry.location}] {entry.action}"
    if entry.inner_thought:
        line += f"：{entry.inner_thought}"
    if entry.spoken_text:
        line += f"（主动说：{entry.spoken_text}）"
    return line[:160]


def compact_logs_for_reflection(logs: list[LifeLogEntry]) -> list[LifeLogEntry]:
    """Merge consecutive identical idle logs without dropping speech/anchors."""
    if not logs:
        return []
    compacted: list[LifeLogEntry] = []
    run_count = 0
    for entry in logs:
        is_interactive = bool(entry.spoken_text.strip() or entry.target_umo.strip())
        if compacted and not is_interactive:
            prev = compacted[-1]
            prev_interactive = bool(prev.spoken_text.strip() or prev.target_umo.strip())
            base_action = prev.action.rsplit("（连续", 1)[0]
            if (
                not prev_interactive
                and entry.location == prev.location
                and entry.action == base_action
            ):
                run_count += 1
                thought = entry.inner_thought.strip() or prev.inner_thought
                compacted[-1] = LifeLogEntry(
                    id=prev.id,
                    created_at=entry.created_at,
                    location=prev.location,
                    action=f"{base_action}（连续{run_count}次）",
                    inner_thought=thought,
                    mood_label=entry.mood_label or prev.mood_label,
                )
                continue
        run_count = 1
        compacted.append(entry)
    return compacted


def split_log_chunks(
    logs: list[LifeLogEntry],
    max_chars: int = 4200,
    max_items: int = 45,
) -> list[list[LifeLogEntry]]:
    """Split logs along natural episode boundaries instead of arbitrary counts."""
    if not logs:
        return []
    budget_chars = max(400, int(max_chars))
    budget_items = max(3, int(max_items))
    lengths = [len(_format_log_line(entry)) + 1 for entry in logs]
    if sum(lengths) <= budget_chars and len(logs) <= budget_items:
        return [list(logs)]

    chunks: list[list[LifeLogEntry]] = []
    start = 0
    total = len(logs)
    while start < total:
        end = start
        used_chars = 0
        while end < total:
            next_len = lengths[end]
            if end > start and (
                used_chars + next_len > budget_chars
                or (end - start) >= budget_items
            ):
                break
            used_chars += next_len
            end += 1

        if end >= total:
            chunks.append(logs[start:total])
            break

        min_split = start + max(1, int((end - start) * 0.6))
        best_split = end
        best_score = -1
        for k in range(min_split, end + 1):
            prev_entry = logs[k - 1]
            curr_entry = logs[k]
            gap = curr_entry.created_at - prev_entry.created_at
            if gap >= 2700:
                score = 3
            elif (curr_entry.location or "") != (prev_entry.location or ""):
                score = 2
            elif prev_entry.spoken_text.strip() or prev_entry.target_umo.strip():
                score = 1
            else:
                score = 0
            if score >= best_score:
                best_score = score
                best_split = k

        chunks.append(logs[start:best_split])
        start = best_split

    return chunks


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Best-effort JSON object extraction from a model response."""
    if not raw_text:
        return None
    cleaned = _FENCE_RE.sub("", raw_text.strip()).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            return None
    return data if isinstance(data, dict) else None


def _deterministic_summary(logs: list[LifeLogEntry]) -> str:
    """0-LLM fallback summary so reflection survives model failures."""
    actions: list[str] = []
    for entry in logs:
        action = entry.action.strip()
        if action and action not in actions:
            actions.append(action)
    parts: list[str] = []
    if actions:
        parts.append("今天" + "、".join(actions[-6:]) + "。")
    thoughts = [entry.inner_thought.strip() for entry in logs if entry.inner_thought.strip()]
    if thoughts:
        parts.append(f"最后脑子里想的是：{thoughts[-1][:80]}")
    return (" ".join(parts) or "今天过得很安静，没什么特别的事。")[:300]


class ReflectionEngine:
    """Coordinates the once-per-day sleep-time reflection pulse."""

    def __init__(
        self,
        context: Context | None,
        config: dict[str, Any],
        storage: ResidentStorage,
    ) -> None:
        self.context = context
        self.config = config
        self.storage = storage

    @property
    def _cfg(self) -> dict[str, Any]:
        return self.config.get("reflect", {}) or {}

    @property
    def enabled(self) -> bool:
        return bool(self._cfg.get("enabled", True))

    def _reflect_hour(self) -> int:
        try:
            hour = int(self._cfg.get("hour", 23))
        except (TypeError, ValueError):
            hour = 23
        return hour % 24

    def _max_logs(self) -> int:
        try:
            return max(10, min(2000, int(self._cfg.get("max_logs", 400))))
        except (TypeError, ValueError):
            return 400

    def _chunk_max_chars(self) -> int:
        try:
            return max(500, min(12000, int(self._cfg.get("chunk_max_chars", 4200))))
        except (TypeError, ValueError):
            return 4200

    def _chunk_max_items(self) -> int:
        try:
            return max(3, min(200, int(self._cfg.get("chunk_max_items", 45))))
        except (TypeError, ValueError):
            return 45

    def _impression_max_chars(self) -> int:
        try:
            return max(30, min(300, int(self._cfg.get("impression_max_chars", 120))))
        except (TypeError, ValueError):
            return 120

    def _enable_session_impressions(self) -> bool:
        return bool(self._cfg.get("enable_session_impressions", False))

    def _max_life_memories(self) -> int:
        try:
            return max(5, min(200, int(self._cfg.get("max_life_memories", 40))))
        except (TypeError, ValueError):
            return 40

    def _target_date(self, now_dt: datetime) -> date:
        """Pick the day that should be reflected at ``now_dt``.

        Before the configured hour we still try to catch up yesterday, so a
        restart at 00:30 or 10:00 does not silently lose the previous day.
        """
        reflect_hour = self._reflect_hour()
        if reflect_hour == 0:
            # A midnight reflection summarises the day that just ended.
            return now_dt.date() - timedelta(days=1)
        if now_dt.hour >= reflect_hour:
            return now_dt.date()
        return now_dt.date() - timedelta(days=1)

    async def maybe_reflect(
        self,
        state: HomeostasisState,
        local_dt: datetime | None = None,
    ) -> bool:
        """Run reflection when its configured window is due, with catch-up."""
        if not self.enabled:
            return False
        now_dt = local_dt or datetime.now()
        target_date = self._target_date(now_dt)
        if await self.storage.get_daily_memory(target_date.isoformat()) is not None:
            return False
        return await self.reflect_now(
            state, now_dt, force=False, target_date=target_date
        )

    async def reflect_now(
        self,
        state: HomeostasisState,
        local_dt: datetime | None = None,
        force: bool = True,
        target_date: date | None = None,
    ) -> bool:
        """Compress one day's logs into a daily memory and update impressions.

        Args:
            state: Current homeostasis state (used for log metadata).
            local_dt: Local datetime override for deterministic testing.
            force: Overwrite an existing daily memory when True.
            target_date: Day to reflect; defaults to today for manual calls.
        """
        now_dt = local_dt or datetime.now()
        if target_date is None:
            target_date = now_dt.date()
        target_str = target_date.isoformat()
        if not force and await self.storage.get_daily_memory(target_str) is not None:
            return False

        start_ts = datetime.combine(target_date, dt_time.min).timestamp()
        if target_date == now_dt.date():
            end_ts = now_dt.timestamp()
        else:
            end_ts = datetime.combine(
                target_date, dt_time(23, 59, 59, 999999)
            ).timestamp()
        logs = await self.storage.get_life_logs_between(
            start_ts, end_ts, limit=self._max_logs()
        )
        if not logs:
            return False

        use_impressions = self._enable_session_impressions()
        sessions = (
            await self.storage.list_enabled_sessions() if use_impressions else []
        )
        self_profile = await self.storage.load_self_profile()
        existing_memories = await self.storage.list_life_memories(limit=6)
        summary, impressions, evolution, new_memories, tokens = await self._generate(
            today=target_str,
            logs=logs,
            sessions=sessions,
            self_profile=self_profile,
            existing_memories=existing_memories,
            use_impressions=use_impressions,
        )
        if not summary:
            summary = _deterministic_summary(logs)

        await self.storage.upsert_daily_memory(target_str, summary)

        if use_impressions:
            max_chars = self._impression_max_chars()
            for profile in sessions:
                new_impression = impressions.get(profile.umo)
                if not new_impression:
                    continue
                profile.impression_summary = new_impression[:max_chars]
                await self.storage.upsert_session_profile(profile)

        for item in new_memories:
            await self.storage.add_life_memory(
                item, max_items=self._max_life_memories()
            )

        if bool(self._cfg.get("enable_self_evolution", True)) and evolution:
            self._apply_self_evolution(self_profile, evolution)
            await self.storage.save_self_profile(self_profile)

        await self.storage.append_life_log(
            LifeLogEntry(
                created_at=end_ts,
                location=state.location,
                action="睡前复盘",
                inner_thought=summary,
                mood_label=state.emotion_label().value,
                token_cost=tokens,
            )
        )
        logger.info("Daily reflection stored for %s (tokens=%d).", target_str, tokens)
        return True

    @staticmethod
    def _apply_self_evolution(
        profile: AgentSelfProfile, evolution: dict[str, str]
    ) -> None:
        clear_tokens = {"无", "清空", "none", "clear"}
        mapping = {
            "traits": "evolved_traits",
            "habits": "evolved_habits",
            "obsessions": "current_obsessions",
        }
        for key, attr in mapping.items():
            raw = str(evolution.get(key) or "").strip()
            if not raw:
                continue
            if raw.lower() in clear_tokens:
                setattr(profile, attr, "")
            else:
                setattr(profile, attr, raw[:200])

    async def _generate(
        self,
        today: str,
        logs: list[LifeLogEntry],
        sessions: list[SessionProfile],
        self_profile: AgentSelfProfile | None = None,
        existing_memories: list[LifeMemory] | None = None,
        use_impressions: bool = False,
    ) -> tuple[str, dict[str, str], dict[str, str], list[LifeMemory], int]:
        """Ask the chat (or decision) model for a reflection; fall back safely."""
        providers_cfg = self.config.get("providers", {})
        provider_id = str(providers_cfg.get("chat_provider_id") or "").strip()
        if not provider_id:
            provider_id = str(providers_cfg.get("decision_provider_id") or "").strip()
        umo = sessions[0].umo if sessions else None
        provider = await resolve_provider(self.context, provider_id, umo)
        if provider is None:
            logger.warning("No provider available for reflection; using fallback summary.")
            return _deterministic_summary(logs), {}, {}, [], 0

        compacted = compact_logs_for_reflection(logs)
        chunks = split_log_chunks(
            compacted,
            max_chars=self._chunk_max_chars(),
            max_items=self._chunk_max_items(),
        )
        if len(chunks) <= 1:
            return await self._generate_single(
                provider=provider,
                today=today,
                logs=compacted,
                sessions=sessions,
                self_profile=self_profile,
                existing_memories=existing_memories,
                use_impressions=use_impressions,
            )

        return await self._generate_map_reduce(
            provider=provider,
            today=today,
            chunks=chunks,
            sessions=sessions,
            self_profile=self_profile,
            existing_memories=existing_memories,
            use_impressions=use_impressions,
        )

    def _parse_reflection_payload(
        self,
        data: dict[str, Any],
        logs_for_fallback: list[LifeLogEntry],
        sessions: list[SessionProfile],
        use_impressions: bool,
    ) -> tuple[str, dict[str, str], dict[str, str], list[LifeMemory]]:
        summary = str(data.get("daily_memory") or "").strip()
        if not summary:
            summary = _deterministic_summary(logs_for_fallback)

        impressions: dict[str, str] = {}
        if use_impressions:
            allowed_umos = {profile.umo for profile in sessions}
            raw_impressions = data.get("impressions")
            if isinstance(raw_impressions, list):
                for item in raw_impressions:
                    if not isinstance(item, dict):
                        continue
                    umo = str(item.get("umo") or "").strip()
                    text = str(item.get("summary") or "").strip()
                    if umo in allowed_umos and text:
                        impressions[umo] = text[: self._impression_max_chars()]

        evolution: dict[str, str] = {}
        raw_evo = data.get("self_evolution")
        if isinstance(raw_evo, dict):
            for key in ("traits", "habits", "obsessions"):
                val = str(raw_evo.get(key) or "").strip()
                if val:
                    evolution[key] = val[:200]

        new_memories = self._parse_life_memories(data.get("life_memories"))
        return summary[:400], impressions, evolution, new_memories

    @staticmethod
    def _parse_life_memories(raw_memories: Any) -> list[LifeMemory]:
        parsed: list[LifeMemory] = []
        if not isinstance(raw_memories, list):
            return parsed
        for item in raw_memories[:3]:
            if isinstance(item, str):
                text = item.strip()
                if text:
                    parsed.append(LifeMemory(content=text[:200]))
            elif isinstance(item, dict):
                text = str(item.get("content") or "").strip()
                if not text:
                    continue
                try:
                    salience = clamp01(float(item.get("salience", 0.7)))
                except (TypeError, ValueError):
                    salience = 0.7
                kind = str(item.get("kind") or "milestone").strip()[:24] or "milestone"
                parsed.append(
                    LifeMemory(content=text[:200], kind=kind, salience=salience)
                )
        return parsed

    async def _generate_single(
        self,
        provider: Any,
        today: str,
        logs: list[LifeLogEntry],
        sessions: list[SessionProfile],
        self_profile: AgentSelfProfile | None,
        existing_memories: list[LifeMemory] | None,
        use_impressions: bool,
    ) -> tuple[str, dict[str, str], dict[str, str], list[LifeMemory], int]:
        prompt = self._build_prompt(
            today,
            logs,
            sessions,
            self_profile=self_profile,
            existing_memories=existing_memories,
            use_impressions=use_impressions,
        )
        system_prompt = (
            REFLECT_WITH_IMPRESSIONS_PROMPT
            if use_impressions
            else REFLECT_SYSTEM_PROMPT
        )
        try:
            raw_text, tokens = await call_text_chat(
                provider,
                prompt=prompt,
                system_prompt=system_prompt,
                timeout_seconds=self._request_timeout(),
                session_id="resident_consciousness_reflect",
            )
        except Exception as exc:  # noqa: BLE001 - reflection must not break the loop
            logger.warning("Reflection LLM call failed: %s", exc)
            return _deterministic_summary(logs), {}, {}, [], 0

        data = _extract_json_object(raw_text)
        if data is None:
            logger.warning("Reflection returned unparseable JSON; using fallback summary.")
            return _deterministic_summary(logs), {}, {}, [], tokens

        summary, impressions, evolution, new_memories = self._parse_reflection_payload(
            data, logs, sessions, use_impressions
        )
        return summary, impressions, evolution, new_memories, tokens

    async def _generate_map_reduce(
        self,
        provider: Any,
        today: str,
        chunks: list[list[LifeLogEntry]],
        sessions: list[SessionProfile],
        self_profile: AgentSelfProfile | None,
        existing_memories: list[LifeMemory] | None,
        use_impressions: bool,
    ) -> tuple[str, dict[str, str], dict[str, str], list[LifeMemory], int]:
        """Map each episode chunk to a summary with 2-item overlap, then merge."""
        total_tokens = 0
        chunk_summaries: list[str] = []
        candidate_memories: list[LifeMemory] = []
        evolution_hints: list[str] = []
        impression_hints: dict[str, str] = {}
        allowed_umos = {profile.umo for profile in sessions}

        for idx, chunk in enumerate(chunks):
            overlap = chunks[idx - 1][-2:] if idx > 0 else []
            start_stamp = datetime.fromtimestamp(chunk[0].created_at).strftime("%H:%M")
            end_stamp = datetime.fromtimestamp(chunk[-1].created_at).strftime("%H:%M")
            span = f"{start_stamp}-{end_stamp}"

            lines = [f"[日期] {today}", f"[时段] 第 {idx + 1}/{len(chunks)} 段（{span}）"]
            if overlap:
                lines.extend(["", "[上文前情（仅作衔接参考，不要重复总结）]"])
                lines.extend(_format_log_line(entry) for entry in overlap)
            lines.extend(["", "[本段日志]"])
            lines.extend(_format_log_line(entry) for entry in chunk)
            if use_impressions and sessions:
                lines.extend(
                    ["", "[可选会话列表]", ", ".join(p.umo for p in sessions[:15])]
                )
            lines.extend(["", "请总结这一时间段的经历与变化。只输出 JSON。"])

            chunk_text = ""
            try:
                raw_text, tokens = await call_text_chat(
                    provider,
                    prompt="\n".join(lines),
                    system_prompt=CHUNK_REFLECT_PROMPT,
                    timeout_seconds=self._request_timeout(),
                    session_id="resident_consciousness_reflect_chunk",
                )
                total_tokens += tokens
                data = _extract_json_object(raw_text)
                if data is not None:
                    chunk_text = str(
                        data.get("chunk_summary") or data.get("daily_memory") or ""
                    ).strip()
                    candidate_memories.extend(
                        self._parse_life_memories(data.get("life_memories"))
                    )
                    hint = str(data.get("evolution_hints") or "").strip()
                    if hint:
                        evolution_hints.append(f"[{span}] {hint[:120]}")
                    if use_impressions and isinstance(data.get("impressions"), list):
                        for item in data["impressions"]:
                            if not isinstance(item, dict):
                                continue
                            u = str(item.get("umo") or "").strip()
                            s = str(item.get("summary") or "").strip()
                            if u in allowed_umos and s:
                                impression_hints[u] = s[: self._impression_max_chars()]
            except Exception as exc:  # noqa: BLE001 - partial chunk failure survives
                logger.warning("Reflection chunk %d/%d failed: %s", idx + 1, len(chunks), exc)

            if not chunk_text:
                chunk_text = _deterministic_summary(chunk)
            chunk_summaries.append(f"- [{span}] {chunk_text[:220]}")

        # Reduce phase: merge all time segments into unified daily reflection.
        reduce_lines = [
            f"[日期] {today}",
            "",
            "[全天分段经历摘要（按时间先后，请均衡保留早/中/晚经历）]",
            *chunk_summaries,
        ]
        if candidate_memories:
            reduce_lines.extend(["", "[各段提炼出的长期印记候选]"])
            for mem in candidate_memories[:8]:
                reduce_lines.append(f"- ({mem.kind}, {mem.salience:.2f}) {mem.content}")
        if evolution_hints:
            reduce_lines.extend(["", "[各段自我演化线索]", *evolution_hints[:6]])
        if existing_memories:
            reduce_lines.extend(["", "[已记住的长期生命印记（避免重复）]"])
            for mem in existing_memories[:6]:
                reduce_lines.append(f"- {mem.content[:120]}")
        if self_profile is not None and not self_profile.is_empty():
            reduce_lines.extend(["", "[当前自我演化档案]"])
            if self_profile.evolved_traits.strip():
                reduce_lines.append(f"- 性格微调：{self_profile.evolved_traits.strip()}")
            if self_profile.evolved_habits.strip():
                reduce_lines.append(f"- 习惯漂移：{self_profile.evolved_habits.strip()}")
            if self_profile.current_obsessions.strip():
                reduce_lines.append(f"- 最近惦记：{self_profile.current_obsessions.strip()}")
        if use_impressions and sessions:
            reduce_lines.extend(["", "[当前群友/会话印象]"])
            for profile in sessions[:15]:
                base_imp = impression_hints.get(profile.umo) or profile.impression_summary.strip() or "（还没有印象）"
                reduce_lines.append(f"- {profile.umo}：{base_imp[:120]}")
        reduce_lines.extend(
            ["", "请将全天各分段整合成最终的日记忆、长期生命印记与自我演化。只输出 JSON。"]
        )

        system_prompt = (
            REFLECT_WITH_IMPRESSIONS_PROMPT
            if use_impressions
            else REFLECT_SYSTEM_PROMPT
        )
        try:
            raw_merge, merge_tokens = await call_text_chat(
                provider,
                prompt="\n".join(reduce_lines),
                system_prompt=system_prompt,
                timeout_seconds=self._request_timeout(),
                session_id="resident_consciousness_reflect_merge",
            )
            total_tokens += merge_tokens
            merged_data = _extract_json_object(raw_merge)
            if merged_data is not None:
                all_logs = [entry for chunk in chunks for entry in chunk]
                summary, impressions, evolution, new_memories = (
                    self._parse_reflection_payload(
                        merged_data, all_logs, sessions, use_impressions
                    )
                )
                if not new_memories and candidate_memories:
                    new_memories = candidate_memories[:3]
                if use_impressions and not impressions and impression_hints:
                    impressions = impression_hints
                return summary, impressions, evolution, new_memories, total_tokens
        except Exception as exc:  # noqa: BLE001 - merge fallback preserves chunk work
            logger.warning("Reflection merge call failed: %s", exc)

        fallback_summary = " ".join(
            line.split("] ", 1)[-1] for line in chunk_summaries
        )[:400]
        return (
            fallback_summary or _deterministic_summary([e for c in chunks for e in c]),
            impression_hints if use_impressions else {},
            {},
            candidate_memories[:3],
            total_tokens,
        )

    def _build_prompt(
        self,
        today: str,
        logs: list[LifeLogEntry],
        sessions: list[SessionProfile],
        self_profile: AgentSelfProfile | None = None,
        existing_memories: list[LifeMemory] | None = None,
        use_impressions: bool = False,
    ) -> str:
        lines = [
            f"[日期] {today}",
            "",
            "[当天日志]",
        ]
        for entry in logs:
            lines.append(_format_log_line(entry))

        if existing_memories:
            lines.extend(["", "[已记住的长期生命印记（避免重复）]"])
            for mem in existing_memories[:6]:
                lines.append(f"- {mem.content[:120]}")

        if self_profile is not None and not self_profile.is_empty():
            lines.extend(["", "[当前自我演化档案]"])
            if self_profile.evolved_traits.strip():
                lines.append(f"- 性格微调：{self_profile.evolved_traits.strip()}")
            if self_profile.evolved_habits.strip():
                lines.append(f"- 习惯漂移：{self_profile.evolved_habits.strip()}")
            if self_profile.current_obsessions.strip():
                lines.append(f"- 最近惦记：{self_profile.current_obsessions.strip()}")

        if use_impressions and sessions:
            lines.extend(["", "[当前群友/会话印象]"])
            for profile in sessions[:15]:
                impression = profile.impression_summary.strip() or "（还没有印象）"
                lines.append(f"- {profile.umo}：{impression[:120]}")

        tail = (
            "请整理角色今天的日记忆、值得长期保留的自身生命印记，以及按需更新自我演化与会话印象。只输出 JSON。"
            if use_impressions
            else "请整理角色今天的日记忆、值得长期保留的自身生命印记，以及按需更新自我演化。只输出 JSON。"
        )
        lines.extend(["", tail])
        return "\n".join(lines)

    def _request_timeout(self) -> int:
        try:
            timeout = int(
                (self.config.get("providers", {}) or {}).get(
                    "request_timeout_seconds", 60
                )
            )
        except (TypeError, ValueError):
            timeout = 60
        return max(10, min(300, timeout))
