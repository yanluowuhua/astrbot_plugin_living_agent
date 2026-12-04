"""Attention drift style prompt injection (ported from astrbot_plugin_attention_drift)."""

from __future__ import annotations

from typing import Any, Mapping, Optional

DRIFT_LEVEL_RULES: dict[str, dict[str, str]] = {
    "subtle": {
        "zh-CN": "漂移档位：轻微漂移。仅在最近消息出现非常自然的关联点时才允许轻微延伸，其余保持当前话题。",
        "en-US": "Drift level: subtle. Allow only a light aside when recent messages provide a very natural hook; otherwise stay on the current topic.",
        "ja-JP": "ドリフト段階：軽め。直近メッセージにとても自然な接点がある時だけわずかに連想を許し、基本は現在の話題に沿ってかまいません。",
    },
    "active": {
        "zh-CN": "漂移档位：活跃联想。允许你根据最近消息里的细节自由发散或联想，但表达需清晰且能从上下文理解。",
        "en-US": "Drift level: active. You may freely associate from details in recent messages, while keeping the reply clear and understandable from context.",
        "ja-JP": "ドリフト段階：活発な連想。直近メッセージの細部から自由に連想してよいですが、返信は明確で文脈から理解できる範囲に保ってください。",
    },
    "scattered": {
        "zh-CN": "漂移档位：明显发散。允许你的思路被当前对话里的某个细节或分支自然带开并展开联想，但仍需保持与上下文的可理解关联。",
        "en-US": "Drift level: scattered. Your train of thought may follow a detail or side branch from the current conversation, while keeping an understandable link to the context.",
        "ja-JP": "ドリフト段階：はっきり発散。会話中の細部や枝葉へ思考が広がってもかまいませんが、文脈とのつながりが分かる状態を保ってください。",
    },
    "wild": {
        "zh-CN": "漂移档位：强烈跳跃。允许你对聊天中的任一细节做较大跨度的自由联想；但每轮最多一次明显跳跃，不能无视明确提问，且需能看出所回应的消息依据。",
        "en-US": "Drift level: wild. You may make a wide free association from any detail in the chat; allow at most one obvious jump per turn, do not ignore direct questions, and keep the reply traceable to a recent message.",
        "ja-JP": "ドリフト段階：強めのジャンプ。会話内の任意の細部から大きな飛躍を伴う連想をしてよいですが、1回の返信で明確なジャンプは最大1度とし、明確な質問は無視せず、どのメッセージへの応答か分かるようにしてください。",
    },
}

ANCHOR_POLICY_RULES: dict[str, dict[str, str]] = {
    "strict": {
        "zh-CN": "回钩策略：严格回钩。若产生联想或延伸，需及时回到当前正在聊的主题或回应对象。",
        "en-US": "Anchor policy: strict. If you make an aside or association, promptly return to the current topic or reply target.",
        "ja-JP": "アンカー方針：厳格。連想や寄り道をした場合は、速やかに現在の話題または返信対象へ戻ってください。",
    },
    "balanced": {
        "zh-CN": "回钩策略：自然回钩。可短暂顺着联想展开，整体主旨仍宜回到当前聊天。",
        "en-US": "Anchor policy: balanced. You may briefly follow an association, while generally bringing the main point back to the current chat.",
        "ja-JP": "アンカー方針：自然。連想に沿って少し広げてもよいですが、全体の主旨は現在の会話へ戻してください。",
    },
    "loose": {
        "zh-CN": "回钩策略：宽松关联。可以保留更自由的相关联想，但不能凭空换话题，也不能无视明确提问。",
        "en-US": "Anchor policy: loose. You may keep a freer related association, but do not switch topics out of nowhere or ignore direct questions.",
        "ja-JP": "アンカー方針：ゆるめ。より自由な関連連想を残してもよいですが、唐突に話題を変えたり、明確な質問を無視したりしないでください。",
    },
}

REACTION_STYLE_RULES: dict[str, dict[str, str]] = {
    "reserved": {
        "zh-CN": "短反应风格：少量短反应。仅在合适时附带简短反应，不强求固定表达形式。",
        "en-US": "Short reaction style: reserved. Include a brief reaction only when appropriate, with no fixed opening format required.",
        "ja-JP": "短い反応スタイル：控えめ。自然な場面でのみ短い反応を添え、決まった書き出しは強制しません。",
    },
    "natural": {
        "zh-CN": "短反应风格：自然短反应。可根据语境自然决定是否先做简短反应再继续回复，不作强制。",
        "en-US": "Short reaction style: natural. Decide naturally from context whether to open with a brief reaction before continuing your reply.",
        "ja-JP": "短い反応スタイル：自然。文脈に応じて短い反応から入るかどうかを自然に決めてよく、強制はしません。",
    },
    "lively": {
        "zh-CN": "短反应风格：活泼短反应。允许更灵活地加入简短即时反应，但不要把回复拆得太碎，也不要形成固定套路。",
        "en-US": "Short reaction style: lively. You have more latitude to include brief spontaneous reactions, without over-fragmenting replies or repeating a formula.",
        "ja-JP": "短い反応スタイル：活発。短い即興の反応を柔軟に入れてもよいですが、返信を細かく分けすぎず定型化しないでください。",
    },
}


def build_attention_drift_prompt_block(
    is_group_chat: Optional[bool],
    *,
    locale: str = "zh-CN",
    enabled: bool = True,
    drift_level: str = "active",
    anchor_policy: str = "balanced",
    reaction_style: str = "natural",
) -> str:
    """Build the attention-drift style prompt block for a chat type."""
    if not enabled or is_group_chat is None:
        return ""
    if drift_level not in DRIFT_LEVEL_RULES:
        return ""
    if anchor_policy not in ANCHOR_POLICY_RULES or reaction_style not in REACTION_STYLE_RULES:
        return ""

    def _t(texts: Mapping[str, str]) -> str:
        return texts.get(locale, texts["zh-CN"])

    drift_rule = _t(DRIFT_LEVEL_RULES[drift_level])
    anchor_rule = _t(ANCHOR_POLICY_RULES[anchor_policy])
    reaction_rule = _t(REACTION_STYLE_RULES[reaction_style])

    if locale == "en-US":
        head = (
            "Attention drift style:\n"
            "- The settings below only describe the permitted latitude and boundaries for association; whether and how to associate is entirely up to your own persona and the current context.\n"
            "- Any association or topic shift must remain grounded in recent messages rather than changing subjects out of nowhere.\n"
            "- Maintain normal helpfulness and task execution; do not deliberately delay, ignore explicit requests, or scatter tool use to act distracted.\n"
            "- Do not medicalize this style, do not call yourself ADHD, and do not announce that you are distracted.\n"
        )
    elif locale == "ja-JP":
        head = (
            "注意ドリフトスタイル：\n"
            "- 以下は連想の許容範囲と境界の目安であり、実際にどう連想し表現するかはあなた自身の人格と文脈に委ねられます。\n"
            "- 連想や話題の広がりは直近メッセージに根拠がある範囲にとどめ、文脈から唐突に切り離さないでください。\n"
            "- 通常の理解力とタスク遂行能力は維持し、気が散ったふりのために遅延・明確な依頼の無視・ツール呼び出しの散乱を起こさないでください。\n"
            "- このスタイルを医学化せず、自分を ADHD と呼ばず、気が散っていると宣言しないでください。\n"
        )
    else:
        head = (
            "注意力漂移风格：\n"
            "- 以下仅为你可参考的联想自由度与边界说明，具体如何联想和表达完全由你根据自身性格与当下语境自行决定。\n"
            "- 若产生联想或话题偏移，需能从最近消息中找到依据，不可凭空脱离上下文。\n"
            "- 保持正常的理解与任务完成能力，不要为了表现分心而故意拖延、忽略明确请求或打散正常步骤。\n"
            "- 不要医学化描述这种风格，不要自称 ADHD，也不要主动声明自己分心。\n"
        )
    return head + f"- {drift_rule}\n- {anchor_rule}\n- {reaction_rule}\n"


def get_runtime_locale() -> str:
    """Resolve AstrBot's configured UI/prompt language, defaulting to zh-CN."""
    try:
        from astrbot.core.config import DEFAULT_CONFIG

        return str(DEFAULT_CONFIG.get("language", "zh-CN") or "zh-CN")
    except Exception:  # noqa: BLE001 - AstrBot may not be imported in unit tests
        return "zh-CN"


def infer_is_group_from_umo(umo: str | None) -> Optional[bool]:
    """Best-effort inference of group vs private chat from an AstrBot UMO string."""
    raw = str(umo or "")
    if not raw:
        return None
    if ":GroupMessage:" in raw:
        return True
    if ":FriendMessage:" in raw or ":PrivateMessage:" in raw:
        return False
    return None


def infer_is_group_from_event(event: Any) -> Optional[bool]:
    """Determine whether an AstrBot event comes from a group or private chat."""
    is_private_fn = getattr(event, "is_private_chat", None)
    if callable(is_private_fn):
        try:
            return not bool(is_private_fn())
        except Exception:  # noqa: BLE001
            pass

    get_group_fn = getattr(event, "get_group_id", None)
    if callable(get_group_fn):
        try:
            return bool(get_group_fn())
        except Exception:  # noqa: BLE001
            pass

    return infer_is_group_from_umo(getattr(event, "unified_msg_origin", None))


def build_attention_drift_block_for_chat(
    config: Mapping[str, Any] | None,
    is_group_chat: Optional[bool],
    locale: Optional[str] = None,
) -> str:
    """Read plugin attention_drift settings and build the prompt block."""
    if is_group_chat is None:
        return ""
    cfg = config or {}
    drift_cfg = cfg.get("attention_drift")
    if not isinstance(drift_cfg, Mapping):
        drift_cfg = {}

    # Feature-level switch: defaults to True.
    if not bool(drift_cfg.get("enabled", True)):
        return ""

    scope_key = "group" if is_group_chat else "private"
    nested_scope = drift_cfg.get(scope_key)
    scope_map = nested_scope if isinstance(nested_scope, Mapping) else {}

    defaults = (
        {
            "enabled": True,
            "drift_level": "active",
            "anchor_policy": "balanced",
            "reaction_style": "natural",
        }
        if is_group_chat
        else {
            "enabled": True,
            "drift_level": "subtle",
            "anchor_policy": "strict",
            "reaction_style": "reserved",
        }
    )

    def _pick(field: str) -> Any:
        flat_key = f"{scope_key}_{field}"
        if flat_key in drift_cfg:
            return drift_cfg[flat_key]
        if field in scope_map:
            return scope_map[field]
        return defaults[field]

    return build_attention_drift_prompt_block(
        is_group_chat,
        locale=locale or get_runtime_locale(),
        enabled=bool(_pick("enabled")),
        drift_level=str(_pick("drift_level") or defaults["drift_level"]),
        anchor_policy=str(_pick("anchor_policy") or defaults["anchor_policy"]),
        reaction_style=str(_pick("reaction_style") or defaults["reaction_style"]),
    )
