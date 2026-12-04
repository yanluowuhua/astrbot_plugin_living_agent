"""Session absence gradation awareness for long-quiet conversations."""

from __future__ import annotations

import time
from typing import Any, Mapping, Optional

SHORT_GAP_SECONDS = 2 * 3600
HALF_DAY_SECONDS = 8 * 3600
DAY_SECONDS = 24 * 3600
MULTI_DAY_SECONDS = 3 * 24 * 3600


def format_elapsed(seconds: float) -> str:
    """Format elapsed seconds into a compact Chinese duration string."""
    total_seconds = int(max(0, seconds))
    total_minutes = total_seconds // 60
    sec = total_seconds % 60
    if total_minutes == 0:
        return f"{sec} 秒"
    if total_minutes < 60:
        if sec == 0:
            return f"{total_minutes} 分钟"
        return f"{total_minutes} 分 {sec} 秒"
    total_hours = total_minutes // 60
    minutes = total_minutes % 60
    if total_hours < 24:
        if minutes == 0:
            return f"{total_hours} 小时"
        return f"{total_hours} 小时 {minutes} 分钟"
    days = total_hours // 24
    hours = total_hours % 24
    if hours == 0:
        return f"{days} 天"
    return f"{days} 天 {hours} 小时"


def build_absence_text(elapsed_seconds: float, elapsed_text: str) -> str:
    """Generate a neutral five-tier factual description of session silence duration."""
    if elapsed_seconds < SHORT_GAP_SECONDS:
        return f"当前会话距离上次互动已间隔 {elapsed_text}（短间隔）。"
    if elapsed_seconds < HALF_DAY_SECONDS:
        return f"当前会话距离上次互动已间隔 {elapsed_text}（数小时未互动）。"
    if elapsed_seconds < DAY_SECONDS:
        return f"当前会话距离上次互动已间隔 {elapsed_text}（超过半天未互动）。"
    if elapsed_seconds < MULTI_DAY_SECONDS:
        return f"当前会话距离上次互动已间隔 {elapsed_text}（跨日未互动）。"
    return f"当前会话距离上次互动已间隔 {elapsed_text}（多日未互动）。"


def wrap_absence_block(text: str) -> str:
    """Wrap the factual session-silence notice neutrally without prescribing tone."""
    return (
        f"[会话时间背景] {text}\n"
        "以上仅作客观时间参考，是否提及或如何看待这段间隔完全由你自行决定，不必刻意迎合或机械报时。"
    )


def classify_elapsed(elapsed_seconds: Optional[float]) -> Optional[float]:
    """Normalize None or negative intervals to None so callers skip injection."""
    if elapsed_seconds is None or elapsed_seconds < 0:
        return None
    return elapsed_seconds


def make_temp_text_part(text: str) -> Any:
    """Return an unsaved temp TextPart when AstrBot is present, or a dict fallback."""
    try:
        from astrbot.core.agent.message import TextPart

        return TextPart(text=text).mark_as_temp()
    except Exception:  # noqa: BLE001 - standalone test fallback
        return {"type": "text", "text": text, "_no_save": True}


def _coerce_float(value: Any, default: float, minimum: float = 0.0) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, parsed)


def _coerce_int(value: Any, default: int, minimum: int = 0) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, parsed)


class SessionAbsenceTracker:
    """Tracks per-UMO last_seen timestamps and N-round suppression windows."""

    def __init__(self) -> None:
        self._last_seen: dict[str, float] = {}
        self._inject_rounds: dict[str, int] = {}
        self._dirty_umos: set[str] = set()

    def load_from_map(self, saved: Mapping[str, float]) -> None:
        """Merge persisted last_seen timestamps without overwriting newer in-memory hits."""
        for umo, ts in saved.items():
            key = str(umo).strip()
            if not key:
                continue
            try:
                val = float(ts)
            except (TypeError, ValueError):
                continue
            if val <= 0.0:
                continue
            current = self._last_seen.get(key, 0.0)
            if val > current:
                self._last_seen[key] = val

    def get_last_seen(self, umo: str) -> Optional[float]:
        return self._last_seen.get(umo)

    def mark_seen(self, umo: str, current_ts: Optional[float] = None) -> None:
        """Refresh ``last_seen`` (e.g. after proactive delivery) without triggering prompt injection."""
        if not umo:
            return
        now = float(current_ts) if current_ts is not None else time.time()
        if now > self._last_seen.get(umo, 0.0):
            self._last_seen[umo] = now
            self._dirty_umos.add(umo)

    def process_request(
        self,
        umo: str,
        config: Mapping[str, Any] | None,
        current_ts: Optional[float] = None,
    ) -> str:
        """Evaluate session absence for ``umo`` and update in-memory last_seen.

        Returns the wrapped prompt block when the session was silent longer than
        ``min_interval_seconds``, or an empty string when disabled, within the
        suppression window, first-ever seen, or below ``min_interval_seconds``.
        """
        cfg = config or {}
        absence_cfg = cfg.get("session_absence")
        if not isinstance(absence_cfg, Mapping):
            absence_cfg = {}

        if not bool(absence_cfg.get("enabled", True)):
            return ""

        now = float(current_ts) if current_ts is not None else time.time()
        previous = self._last_seen.get(umo)

        if umo in self._inject_rounds and self._inject_rounds[umo] > 0:
            self._last_seen[umo] = now
            self._dirty_umos.add(umo)
            self._inject_rounds[umo] -= 1
            return ""

        min_interval = _coerce_float(
            absence_cfg.get("min_interval_seconds", 3600.0), 3600.0, minimum=0.0
        )
        repeat_rounds = _coerce_int(absence_cfg.get("repeat_rounds", 3), 3, minimum=0)

        elapsed = classify_elapsed((now - previous) if previous is not None else None)
        block = ""
        if elapsed is not None and elapsed >= min_interval:
            text = build_absence_text(elapsed, format_elapsed(elapsed))
            block = wrap_absence_block(text)
            self._inject_rounds[umo] = repeat_rounds

        self._last_seen[umo] = now
        self._dirty_umos.add(umo)
        return block

    def pop_dirty(self) -> dict[str, float]:
        """Extract dirty ``{umo: last_seen_at}`` entries for batched persistence."""
        if not self._dirty_umos:
            return {}
        batch = {
            umo: self._last_seen[umo]
            for umo in self._dirty_umos
            if umo in self._last_seen
        }
        self._dirty_umos.clear()
        return batch

    def restore_dirty(self, umos: Mapping[str, float] | set[str] | list[str]) -> None:
        """Re-mark UMOs as dirty if a persistence flush failed."""
        for umo in umos:
            if umo in self._last_seen:
                self._dirty_umos.add(umo)
