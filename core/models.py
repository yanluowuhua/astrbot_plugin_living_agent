"""Data models and state contracts for the Resident Consciousness plugin."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum


def now_ts() -> float:
    """Return current UTC Unix timestamp in seconds."""
    return time.time()


def clamp01(value: float) -> float:
    """Clamp a floating-point value into [0.0, 1.0]."""
    return max(0.0, min(1.0, float(value)))


def clamp_signed(value: float) -> float:
    """Clamp a floating-point value into [-1.0, 1.0]."""
    return max(-1.0, min(1.0, float(value)))


class EmotionQuadrant(str, Enum):
    """Russell circumplex emotion quadrants mapped from valence and arousal."""

    EXCITED = "高唤醒愉悦"
    CALM = "低唤醒平和"
    TENSE = "高唤醒烦躁"
    BLUE = "低唤醒低落"

    def __str__(self) -> str:
        return self.value


class MindThreadStatus(str, Enum):
    """Lifecycle status of a suspended thought thread."""

    PENDING = "pending"
    RESUMED = "resumed"
    DROPPED = "dropped"

    def __str__(self) -> str:
        return self.value


@dataclass(slots=True)
class HomeostasisState:
    """Continuous internal state and spatiotemporal anchor of the agent."""

    energy: float = 0.8
    social_battery: float = 0.75
    boredom: float = 0.2
    valence: float = 0.15  # [-1.0, 1.0]
    arousal: float = 0.45  # [0.0, 1.0]
    location: str = ""
    current_action: str = ""
    action_until: float = 0.0
    is_sleeping: bool = False
    awake_since: float = 0.0
    next_wake_at: float = 0.0
    last_tick_at: float = field(default_factory=now_ts)
    updated_at: float = field(default_factory=now_ts)

    @property
    def is_initialized(self) -> bool:
        """Return whether the model has supplied a scene and activity."""
        return bool(self.location.strip() and self.current_action.strip())

    def normalize(self) -> None:
        """Clamp all continuous state dimensions to their valid ranges."""
        self.energy = clamp01(self.energy)
        self.social_battery = clamp01(self.social_battery)
        self.boredom = clamp01(self.boredom)
        self.valence = clamp_signed(self.valence)
        self.arousal = clamp01(self.arousal)

    def emotion_label(self) -> EmotionQuadrant:
        """Map current (valence, arousal) onto a Russell quadrant label."""
        if self.valence >= 0.0:
            return (
                EmotionQuadrant.EXCITED if self.arousal >= 0.5 else EmotionQuadrant.CALM
            )
        return EmotionQuadrant.TENSE if self.arousal >= 0.5 else EmotionQuadrant.BLUE


@dataclass(slots=True)
class LifeLogEntry:
    """A single inner-life beat or proactive speech entry."""

    created_at: float = field(default_factory=now_ts)
    location: str = ""
    action: str = ""
    inner_thought: str = ""
    mood_label: str = ""
    want_to_talk: bool = False
    target_umo: str = ""
    spoken_text: str = ""
    token_cost: int = 0
    id: int | None = None


@dataclass(slots=True)
class DailyMemory:
    """A compressed summary of one day's inner life."""

    date: str
    summary: str
    created_at: float = field(default_factory=now_ts)


@dataclass(slots=True)
class LifeMemory:
    """Long-term inner-life milestone or personal experience owned by the AI."""

    content: str
    kind: str = "milestone"
    salience: float = 0.7
    created_at: float = field(default_factory=now_ts)
    last_recalled_at: float = 0.0
    id: int | None = None


@dataclass(slots=True)
class MindThread:
    """An unfinished thought or intention kept for later callback."""

    topic: str
    context_note: str = ""
    priority: float = 0.5
    status: str = MindThreadStatus.PENDING
    created_at: float = field(default_factory=now_ts)
    updated_at: float = field(default_factory=now_ts)
    expires_at: float = 0.0
    id: int | None = None


@dataclass(slots=True)
class SessionProfile:
    """Per-session (UMO) isolation state, cooldown locks, and impressions."""

    umo: str
    enabled: bool = True
    intimacy: float = 0.2
    last_proactive_at: float = 0.0
    proactive_count_today: int = 0
    proactive_date: str = ""
    pending_mentions: list[str] = field(default_factory=list)
    pending_mention_seq: int = 0
    impression_summary: str = ""
    last_seen_at: float = 0.0
    updated_at: float = field(default_factory=now_ts)


@dataclass(slots=True)
class BystanderMessage:
    """Lightweight message snapshot captured by the 0-LLM bystander listener."""

    umo: str
    sender_id: str
    sender_name: str
    text: str
    is_at_bot: bool = False
    is_group: bool = False
    timestamp: float = field(default_factory=now_ts)


@dataclass(slots=True)
class SessionRadarSummary:
    """Compressed per-session activity summary for the brainstem prompt."""

    umo: str
    message_count: int = 0
    silence_seconds: float = 0.0
    has_at_bot: bool = False
    keywords: list[str] = field(default_factory=list)
    activity_score: float = 0.0
    pending_mentions: list[str] = field(default_factory=list)
    recent_snippets: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AgentSelfProfile:
    """Self-evolving personality traits, lifestyle shifts, and current obsessions."""

    evolved_traits: str = ""
    evolved_habits: str = ""
    current_obsessions: str = ""
    updated_at: float = field(default_factory=now_ts)

    def is_empty(self) -> bool:
        return not (
            self.evolved_traits.strip()
            or self.evolved_habits.strip()
            or self.current_obsessions.strip()
        )


@dataclass(slots=True)
class DecisionOutput:
    """Structured decision parsed from the brainstem model (with safe defaults)."""

    current_action: str = ""
    location: str = ""
    duration_minutes: int = 15
    sleep_mode: bool = False
    energy_cost_level: str = "low"
    inner_thought: str = ""
    want_to_talk: bool = False
    target_umo: str = ""
    mood_shift_valence: float = 0.0
    mood_shift_arousal: float = 0.0
    new_mind_thread: str = ""
    explore_query: str = ""
