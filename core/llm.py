"""Duck-typed helpers for invoking AstrBot LLM providers from plugin code.

The plugin intentionally talks to providers through ``text_chat`` instead of
importing concrete provider classes, so the same code works with any
OpenAI-compatible / Anthropic / Gemini provider configured in AstrBot.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger("astrbot")


@dataclass(slots=True)
class NativePersona:
    """Resolved AstrBot native persona (with optional legacy config fallback)."""

    persona_id: str = ""
    name: str = ""
    prompt: str = ""
    legacy_tags: str = ""
    legacy_lifestyle: str = ""
    legacy_meta_rules: str = ""

    def compact_summary(self, max_chars: int = 160) -> str:
        """Compact one-line summary suitable for the ~400-token brainstem note."""
        if self.legacy_tags:
            return self.legacy_tags[:max_chars]
        flat = " ".join((self.prompt or "").split())
        if not flat:
            return ""
        return flat[:max_chars]


def _read_persona_fields(persona: Any, fallback_id: str = "") -> tuple[str, str]:
    if persona is None:
        return "", ""
    if isinstance(persona, dict):
        name = str(persona.get("name") or persona.get("persona_id") or fallback_id or "").strip()
        prompt = str(persona.get("prompt") or persona.get("system_prompt") or "").strip()
        return name, prompt
    name = str(
        getattr(persona, "name", None)
        or getattr(persona, "persona_id", None)
        or fallback_id
        or ""
    ).strip()
    prompt = str(
        getattr(persona, "prompt", None)
        or getattr(persona, "system_prompt", None)
        or ""
    ).strip()
    return name, prompt


async def resolve_native_persona(
    context: Any,
    umo: str | None = None,
    fallback_config: dict[str, Any] | None = None,
) -> NativePersona:
    """Resolve AstrBot's active native persona for ``umo`` (or default).

    Falls back cleanly to legacy ``config['persona']`` only when AstrBot's
    ``persona_manager`` is unavailable (e.g., isolated unit tests).
    """
    persona_mgr = getattr(context, "persona_manager", None) if context is not None else None
    if persona_mgr is not None:
        conv_persona_id: str | None = None
        conv_mgr = getattr(context, "conversation_manager", None)
        if umo and conv_mgr is not None:
            try:
                cid = await conv_mgr.get_curr_conversation_id(umo)
                if cid:
                    conv = await conv_mgr.get_conversation(umo, cid)
                    if conv is not None:
                        conv_persona_id = getattr(conv, "persona_id", None)
            except Exception as exc:  # noqa: BLE001 - best-effort lookup
                logger.debug("Could not read conversation persona_id for %s: %s", umo, exc)

        platform_name = str(umo).split(":", 1)[0] if umo and ":" in str(umo) else ""
        resolve_fn = getattr(persona_mgr, "resolve_selected_persona", None)
        if umo and callable(resolve_fn):
            try:
                selected_id, persona_obj, _, _ = await resolve_fn(
                    umo=umo,
                    conversation_persona_id=conv_persona_id,
                    platform_name=platform_name,
                )
                if selected_id == "[%None]":
                    return NativePersona(persona_id="[%None]")
                name, prompt = _read_persona_fields(persona_obj, str(selected_id or ""))
                if name or prompt:
                    return NativePersona(
                        persona_id=str(selected_id or name),
                        name=name,
                        prompt=prompt,
                    )
            except Exception as exc:  # noqa: BLE001 - fallback below
                logger.debug("resolve_selected_persona failed for %s: %s", umo, exc)

        default_fn = getattr(persona_mgr, "get_default_persona_v3", None)
        if callable(default_fn):
            try:
                persona_obj = await default_fn(umo=umo)
                name, prompt = _read_persona_fields(persona_obj)
                if name or prompt:
                    return NativePersona(persona_id=name, name=name, prompt=prompt)
            except Exception as exc:  # noqa: BLE001 - best-effort fallback
                logger.debug("get_default_persona_v3 failed: %s", exc)

    legacy = (fallback_config or {}).get("persona", {}) or {}
    if isinstance(legacy, dict) and legacy:
        role_name = str(legacy.get("role_name") or "").strip()
        core_tags = str(legacy.get("core_tags") or "").strip()
        full_persona = str(legacy.get("full_persona") or "").strip()
        lifestyle = str(legacy.get("lifestyle_notes") or "").strip()
        meta_rules = str(legacy.get("playful_meta_rules") or "").strip()
        return NativePersona(
            persona_id=role_name,
            name=role_name,
            prompt=full_persona,
            legacy_tags=core_tags,
            legacy_lifestyle=lifestyle,
            legacy_meta_rules=meta_rules,
        )

    return NativePersona()


async def resolve_provider(
    context: Any,
    provider_id: str = "",
    umo: str | None = None,
) -> Any | None:
    """Resolve a text-generation provider by config ID with a safe fallback.

    Args:
        context: AstrBot ``Context`` (duck-typed for tests).
        provider_id: Configured provider ID; empty string means "use default".
        umo: Session origin used to honour per-session provider preferences.

    Returns:
        A provider instance exposing ``text_chat``, or ``None``.
    """
    if context is None:
        return None

    provider = None
    pid = (provider_id or "").strip()
    if pid:
        getter = getattr(context, "get_provider_by_id", None)
        if callable(getter):
            try:
                provider = getter(pid)
            except Exception as exc:  # noqa: BLE001 - provider lookup is best-effort
                logger.warning("Failed to resolve provider %s: %s", pid, exc)

    if provider is None:
        async_getter = getattr(context, "get_using_provider_async", None)
        if callable(async_getter):
            try:
                provider = await async_getter(umo=umo)
            except Exception as exc:  # noqa: BLE001 - try the legacy getter below
                logger.warning("Async default provider lookup failed: %s", exc)
                provider = None
        if provider is None:
            sync_getter = getattr(context, "get_using_provider", None)
            if callable(sync_getter):
                try:
                    provider = sync_getter(umo)
                except Exception as exc:  # noqa: BLE001 - fall back to rest
                    logger.warning("Default provider lookup failed: %s", exc)
                    provider = None

    if provider is not None and not hasattr(provider, "text_chat"):
        logger.warning(
            "Resolved provider %r does not support text_chat; ignoring it.",
            type(provider).__name__,
        )
        return None
    return provider


async def call_text_chat(
    provider: Any,
    prompt: str,
    system_prompt: str,
    *,
    timeout_seconds: float = 60.0,
    session_id: str | None = None,
) -> tuple[str, int]:
    """Call ``provider.text_chat`` with a timeout and extract text/token usage.

    Returns:
        ``(completion_text, token_cost)``. Token cost is 0 when the provider
        does not report usage.
    """
    kwargs: dict[str, Any] = {
        "prompt": prompt,
        "contexts": [],
        "system_prompt": system_prompt,
    }
    if session_id:
        kwargs["session_id"] = session_id

    response = await asyncio.wait_for(
        provider.text_chat(**kwargs),
        timeout=max(5.0, float(timeout_seconds)),
    )

    text = getattr(response, "completion_text", "") or ""
    usage = getattr(response, "usage", None)
    tokens = 0
    if usage is not None:
        try:
            tokens = int(getattr(usage, "total", 0) or 0)
        except (TypeError, ValueError):
            tokens = 0
    return str(text), max(0, tokens)
