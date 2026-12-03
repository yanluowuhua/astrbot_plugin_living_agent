"""Layer 1: 0-LLM bystander perception buffer and signal classifier (M2)."""

from __future__ import annotations

import re
from collections import deque

from .models import BystanderMessage, SessionRadarSummary, now_ts

_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_MENTION_RE = re.compile(r"@[^\s，。！？!?,、:：]+")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+#.-]{1,19}")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_EMOJI_RE = re.compile(
    "[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff]"
)
_LAUGH_RE = re.compile(r"(?:哈{2,}|h{3,}|233+|嘿嘿|笑死|草{2,})", re.IGNORECASE)

# Characters so common in Chinese chat that bigrams containing them carry little signal.
_STOP_CHARS = set(
    "的了是在有我你他她它们这那有和就不都也还又很到把被给跟同与及等吧啊呢吗哦呀嘛嗯喂诶唉哪"
    "一二三四五六七八九十百千万个两些次遍位"
)
_BIGRAM_STOPWORDS = {
    "今晚",
    "今天",
    "明天",
    "昨天",
    "现在",
    "刚刚",
    "已经",
    "这个",
    "那个",
    "这些",
    "那些",
    "什么",
    "怎么",
    "可以",
    "我们",
    "你们",
    "他们",
    "就是",
    "但是",
    "因为",
    "所以",
    "然后",
    "一起",
    "一直",
    "一个",
    "没有",
    "不是",
    "还是",
    "知道",
    "觉得",
    "感觉",
    "时候",
    "东西",
    "事情",
    "问题",
    "一下",
    "真的",
    "好像",
    "可能",
    "应该",
    "需要",
    "哈哈",
    "嘿嘿",
    "笑死",
}
_EN_STOPWORDS = {
    "the",
    "and",
    "you",
    "for",
    "this",
    "that",
    "with",
    "from",
    "http",
    "https",
    "www",
    "com",
    "not",
    "are",
    "was",
    "were",
    "have",
    "has",
    "but",
    "what",
    "when",
    "where",
    "who",
    "why",
    "how",
}
# Common conversational tail phrases that are not topics themselves.
_TRAILING_FILLERS = (
    "也不错吧",
    "也不错",
    "也行",
    "不错",
    "好吧",
    "好呀",
    "好啊",
    "了吧",
    "了吗",
    "的吧",
    "了啊",
    "就是",
    "真的",
    "呢",
    "哦",
    "噢",
    "呀",
    "啦",
    "咯",
    "呗",
    "哈",
    "嘛",
    "鸭",
    "欸",
    "诶",
    "嗯",
    "吧",
    "啊",
    "了",
    "的",
    "吗",
)
_NEGATIVE_WORDS = (
    "烦",
    "累",
    "难受",
    "生气",
    "恶心",
    "无语",
    "崩溃",
    "焦虑",
    "难过",
    "想哭",
    "破防",
    "麻了",
    "寄了",
    "吵死",
)
_POSITIVE_WORDS = (
    "开心",
    "好耶",
    "喜欢",
    "不错",
    "舒服",
    "好爽",
    "可爱",
    "厉害",
    "期待",
    "赞",
)


def _strip_trailing_fillers(text: str) -> str:
    """Remove stacked conversational tail particles such as "也不错吧"."""
    changed = True
    while changed and text:
        changed = False
        for filler in _TRAILING_FILLERS:
            if text.endswith(filler):
                text = text[: -len(filler)]
                changed = True
                break
    return text


def extract_keywords(text: str, limit: int = 5) -> list[str]:
    """Extract compact keywords from chat text without any LLM call.

    Uses English tokens, emoji and Chinese character bigrams. This is a
    deliberately lightweight heuristic: it favours recall over linguistic
    accuracy and is only used to hint at what a session is currently about.

    Args:
        text: Raw chat message text.
        limit: Maximum number of keywords to return.

    Returns:
        Keywords ordered by rough salience, most useful first.
    """
    if not text:
        return []

    cleaned = _URL_RE.sub(" ", text)
    cleaned = _MENTION_RE.sub(" ", cleaned)

    scores: dict[str, int] = {}

    def add(token: str, weight: int) -> None:
        scores[token] = scores.get(token, 0) + weight

    for match in _WORD_RE.finditer(cleaned):
        token = match.group(0).lower()
        if token not in _EN_STOPWORDS:
            add(token, 2)

    for emoji in _EMOJI_RE.findall(cleaned):
        add(emoji, 2)

    def is_valid(bigram: str) -> bool:
        if bigram in _BIGRAM_STOPWORDS:
            return False
        if bigram[0] in _STOP_CHARS or bigram[1] in _STOP_CHARS:
            return False
        return _LAUGH_RE.search(bigram) is None

    for run in _CJK_RE.findall(cleaned):
        # Trim leading/trailing function characters so the right-anchored
        # chunking is not thrown off by particles like "也不错".
        run = _strip_trailing_fillers(run)
        start = 0
        end = len(run)
        while start < end and run[start] in _STOP_CHARS:
            start += 1
        while end > start and run[end - 1] in _STOP_CHARS:
            end -= 1
        run = run[start:end]
        length = len(run)
        if length < 2:
            continue

        # Anchor non-overlapping bigrams from the right: Chinese topics often
        # sit at the end of a clause ("一起打游戏" -> "游戏").
        rank = 0
        end = length
        while end >= 2:
            bigram = run[end - 2 : end]
            if is_valid(bigram):
                add(bigram, 2 if rank == 0 else 1)
                rank += 1
            end -= 2

        # Also keep sliding bigrams so words straddling chunk boundaries survive.
        for index in range(length - 1):
            bigram = run[index : index + 2]
            if is_valid(bigram):
                add(bigram, 1)

    # dict preserves insertion order, so ties keep first-seen order.
    ranked = sorted(scores.items(), key=lambda item: -item[1])
    return [token for token, _ in ranked[: max(1, limit)]]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


class SignalClassifier:
    """0-LLM physical and lexical signal classifier.

    Converts raw bystander chat snapshots into lightweight somatic deltas
    without invoking any language model. Tracks per-UMO message rate so that
    spam bursts can be detected while sessions stay isolated from each other.
    """

    _DELTA_BOUNDS = {
        "boredom": (-0.12, 0.02),
        "arousal": (0.0, 0.25),
        "valence": (-0.12, 0.12),
        "social_battery": (-0.06, 0.005),
    }

    def __init__(
        self,
        spam_window_seconds: float = 60.0,
        spam_message_threshold: int = 6,
    ) -> None:
        self.spam_window_seconds = max(1.0, float(spam_window_seconds))
        self.spam_message_threshold = max(2, int(spam_message_threshold))
        self._recent: dict[str, deque[float]] = {}
        self._last_seen: dict[str, float] = {}

    def classify(self, message: BystanderMessage) -> dict[str, float]:
        """Compute somatic delta hints for a single observed message.

        Args:
            message: Captured bystander message snapshot.

        Returns:
            Mapping of state delta keys (boredom, arousal, valence, social_battery).
        """
        ts = message.timestamp or now_ts()
        recent = self._recent.setdefault(message.umo, deque())
        while recent and ts - recent[0] > self.spam_window_seconds:
            recent.popleft()
        recent.append(ts)

        previous = self._last_seen.get(message.umo)
        silence_gap = ts - previous if previous is not None else None
        self._last_seen[message.umo] = ts

        text = (message.text or "").strip()
        exclaims = text.count("!") + text.count("！")
        questions = text.count("?") + text.count("？")
        laughs = len(_LAUGH_RE.findall(text))
        emojis = len(_EMOJI_RE.findall(text))
        negative_hits = sum(text.count(word) for word in _NEGATIVE_WORDS)
        positive_hits = sum(text.count(word) for word in _POSITIVE_WORDS)

        if message.is_at_bot:
            delta = {
                "boredom": -0.10,
                "arousal": 0.14,
                "valence": 0.05,
                "social_battery": -0.03,
            }
        else:
            delta = {
                "boredom": -0.015,
                "arousal": 0.02,
                "valence": 0.005,
                "social_battery": -0.004,
            }

        # 私聊比群聊的社交拉扯更直接一些。
        if not message.is_group:
            delta["arousal"] += 0.02
            delta["social_battery"] -= 0.006

        # 刷屏：短时间高频消息让人烦躁、耗电。
        recent_count = len(recent)
        if recent_count >= self.spam_message_threshold:
            spam_factor = min(2.0, recent_count / self.spam_message_threshold)
            delta["arousal"] += 0.03 * spam_factor
            delta["valence"] -= 0.015 * spam_factor
            delta["social_battery"] -= 0.008 * spam_factor

        # 长时间安静后突然有人说话，会把注意力拽过去。
        if silence_gap is not None and silence_gap >= 900 and not message.is_at_bot:
            delta["arousal"] += 0.02
            delta["boredom"] -= 0.01

        # 轻量词法信号：感叹、疑问、笑声、Emoji、正负情绪词。
        delta["arousal"] += min(0.06, 0.015 * exclaims)
        delta["arousal"] += min(0.03, 0.01 * questions)
        delta["valence"] += min(0.06, 0.03 * laughs)
        delta["valence"] += min(0.03, 0.01 * emojis)
        if negative_hits:
            delta["valence"] -= min(0.09, 0.03 * negative_hits)
            delta["arousal"] += 0.015
        if positive_hits:
            delta["valence"] += min(0.05, 0.02 * positive_hits)

        # 长消息通常承载更多信息，轻微拉高唤醒。
        if len(text) >= 80:
            delta["arousal"] += 0.01

        return {
            key: _clamp(value, *self._DELTA_BOUNDS[key])
            for key, value in delta.items()
        }


class BystanderBuffer:
    """Per-UMO bounded sliding window with a consumer cursor.

    Each session UMO is strictly isolated so private/group snippets never leak
    across sessions when building the compressed radar summary.
    """

    def __init__(self, max_per_session: int = 40) -> None:
        self._max_per_session = max(5, max_per_session)
        self._queues: dict[str, deque[BystanderMessage]] = {}
        self._cursors: dict[str, float] = {}
        self._pending_cursors: dict[str, float] = {}
        self._last_seen: dict[str, float] = {}

    def push(self, message: BystanderMessage) -> None:
        """Append a message into its isolated UMO buffer."""
        queue = self._queues.get(message.umo)
        if queue is None:
            queue = deque(maxlen=self._max_per_session)
            self._queues[message.umo] = queue
        queue.append(message)
        self._last_seen[message.umo] = message.timestamp

    def consume_radar(
        self,
        allowed_umos: list[str] | None = None,
        advance: bool = True,
    ) -> list[SessionRadarSummary]:
        """Consume unread messages since last cursor and return compact radar summaries.

        Args:
            allowed_umos: Sessions to include; ``None`` means every buffered UMO.
            advance: Whether to move consumer cursors forward. Set False when the
                caller may fail before acting on the radar and wants to retry.
        """
        now = now_ts()
        target_umos = (
            allowed_umos if allowed_umos is not None else list(self._queues.keys())
        )
        summaries: list[SessionRadarSummary] = []
        for umo in target_umos:
            queue = self._queues.get(umo)
            last_cursor = self._cursors.get(umo, 0.0)
            unread = (
                [msg for msg in queue if msg.timestamp > last_cursor]
                if queue
                else []
            )
            last_seen = self._last_seen.get(umo, 0.0)
            silence = max(0.0, now - last_seen) if last_seen > 0 else float("inf")
            has_at = any(msg.is_at_bot for msg in unread)
            keywords = (
                extract_keywords(
                    "\n".join(msg.text for msg in unread[-8:] if msg.text),
                    limit=5,
                )
                if unread
                else []
            )
            if unread:
                snapshot_cursor = unread[-1].timestamp
                if advance:
                    self._cursors[umo] = snapshot_cursor
                    self._pending_cursors.pop(umo, None)
                else:
                    # Remember how far this radar snapshot actually reached.
                    # Messages arriving during the LLM call stay unread.
                    self._pending_cursors[umo] = snapshot_cursor
            activity = float(len(unread)) + (3.0 if has_at else 0.0)
            activity += min(2.0, sum(len(msg.text) for msg in unread) / 200.0)
            snippets: list[str] = []
            for msg in unread[-2:]:
                body = " ".join((msg.text or "").split())[:45]
                if not body:
                    continue
                sender = " ".join((msg.sender_name or "").split())[:12]
                snippets.append(f"{sender}: {body}" if sender else body)
            summaries.append(
                SessionRadarSummary(
                    umo=umo,
                    message_count=len(unread),
                    silence_seconds=silence,
                    has_at_bot=has_at,
                    keywords=keywords,
                    activity_score=activity,
                    recent_snippets=snippets,
                )
            )
        return summaries

    def commit_radar(self, allowed_umos: list[str] | None = None) -> None:
        """Commit only the cursor reached by the last radar snapshot.

        Messages that arrived while the decision model was running remain
        unread for the next pulse.
        """
        target_umos = (
            allowed_umos if allowed_umos is not None else list(self._pending_cursors)
        )
        for umo in target_umos:
            snapshot_cursor = self._pending_cursors.pop(umo, 0.0)
            if snapshot_cursor > self._cursors.get(umo, 0.0):
                self._cursors[umo] = snapshot_cursor
