"""Core subsystems for the Resident Consciousness AstrBot plugin."""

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
from .perception import BystanderBuffer, SignalClassifier, extract_keywords
from .reflection import ReflectionEngine
from .storage import ResidentStorage
from .world import WorldContext, WorldSparkProvider

__all__ = [
    "AgentSelfProfile",
    "BystanderBuffer",
    "BystanderMessage",
    "ConsciousnessLoop",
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
    "ReflectionEngine",
    "ResidentStorage",
    "SessionProfile",
    "SessionRadarSummary",
    "SignalClassifier",
    "WorldContext",
    "WorldSparkProvider",
    "call_text_chat",
    "compact_recent_actions",
    "extract_keywords",
    "parse_decision_json",
    "resolve_native_persona",
    "resolve_provider",
]
