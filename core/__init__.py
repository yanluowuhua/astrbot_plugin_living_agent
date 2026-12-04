"""Core subsystems for the Resident Consciousness AstrBot plugin."""

from .attention_drift import (
    ANCHOR_POLICY_RULES,
    DRIFT_LEVEL_RULES,
    REACTION_STYLE_RULES,
    build_attention_drift_block_for_chat,
    build_attention_drift_prompt_block,
    infer_is_group_from_event,
    infer_is_group_from_umo,
)
from .consciousness import ConsciousnessLoop, compact_recent_actions, parse_decision_json
from .homeostasis import HomeostasisEngine
from .interaction import InteractionCoupler
from .llm import NativePersona, call_text_chat, resolve_native_persona, resolve_provider
from .models import (
    AgentSelfProfile,
    BystanderMessage,
    DailyMemory,
    DecisionOutput,
    EmotionQuadrant,
    HomeostasisState,
    LifeLogEntry,
    LifeMemory,
    MindThread,
    MindThreadStatus,
    SessionProfile,
    SessionRadarSummary,
)
from .session_absence import (
    SessionAbsenceTracker,
    build_absence_text,
    classify_elapsed,
    format_elapsed,
    make_temp_text_part,
    wrap_absence_block,
)
from .perception import BystanderBuffer, SignalClassifier, extract_keywords
from .reflection import ReflectionEngine
from .storage import ResidentStorage
from .world import WorldContext, WorldSparkProvider

__all__ = [
    "ANCHOR_POLICY_RULES",
    "AgentSelfProfile",
    "BystanderBuffer",
    "BystanderMessage",
    "ConsciousnessLoop",
    "DRIFT_LEVEL_RULES",
    "DailyMemory",
    "DecisionOutput",
    "EmotionQuadrant",
    "HomeostasisEngine",
    "HomeostasisState",
    "InteractionCoupler",
    "LifeLogEntry",
    "LifeMemory",
    "MindThread",
    "MindThreadStatus",
    "NativePersona",
    "REACTION_STYLE_RULES",
    "ReflectionEngine",
    "ResidentStorage",
    "SessionAbsenceTracker",
    "SessionProfile",
    "SessionRadarSummary",
    "SignalClassifier",
    "WorldContext",
    "WorldSparkProvider",
    "build_absence_text",
    "build_attention_drift_block_for_chat",
    "build_attention_drift_prompt_block",
    "call_text_chat",
    "classify_elapsed",
    "compact_recent_actions",
    "extract_keywords",
    "format_elapsed",
    "infer_is_group_from_event",
    "infer_is_group_from_umo",
    "make_temp_text_part",
    "parse_decision_json",
    "resolve_native_persona",
    "resolve_provider",
    "wrap_absence_block",
]
