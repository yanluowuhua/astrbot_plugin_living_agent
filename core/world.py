"""M5: lightweight external world sparks (weather + RSS) without any LLM call.

The provider fetches at most a couple of small public endpoints, caches the
result, and pre-filters RSS items by configured interest keywords. Everything
returned here is *untrusted external data*; prompts label it as such.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field

from .models import now_ts

logger = logging.getLogger("astrbot")

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")

# WMO weather interpretation codes used by Open-Meteo.
_WMO_CODES = {
    0: "晴",
    1: "大致晴",
    2: "多云",
    3: "阴",
    45: "有雾",
    48: "雾凇",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "大毛毛雨",
    56: "冻毛毛雨",
    57: "强冻毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "强冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "雪粒",
    80: "小阵雨",
    81: "阵雨",
    82: "强阵雨",
    85: "小阵雪",
    86: "强阵雪",
    95: "雷暴",
    96: "雷暴伴小冰雹",
    99: "雷暴伴强冰雹",
}


@dataclass(slots=True)
class WorldContext:
    """Cached external-world clue set used to colour inner life."""

    weather: str = ""
    sparks: list[str] = field(default_factory=list)
    fetched_at: float = 0.0

    def as_lines(self) -> list[str]:
        lines: list[str] = []
        if self.weather:
            lines.append(self.weather)
        lines.extend(self.sparks)
        return lines


class WorldSparkProvider:
    """Fetch weather, search API sparks, and optional RSS headlines, with caching."""

    def __init__(
        self,
        config: dict,
        http_getter: Callable[[str, float], str] | None = None,
        clock: Callable[[], float] = now_ts,
        http_requester: Callable[
            [str, str, dict[str, str], bytes | None, float], tuple[int, str]
        ]
        | None = None,
    ) -> None:
        self.config = config or {}
        self._custom_http_get = http_getter is not None
        self._http_get = http_getter or self._default_http_get
        self._http_request = http_requester or self._default_http_request
        self._clock = clock
        self._context = WorldContext()
        self._keyword_cursor = 0

    @property
    def _cfg(self) -> dict:
        return self.config.get("external", {}) or {}

    @property
    def enabled(self) -> bool:
        return bool(self._cfg.get("enabled", True))

    def _ttl_seconds(self) -> float:
        try:
            minutes = int(self._cfg.get("refresh_minutes", 30))
        except (TypeError, ValueError):
            minutes = 30
        return max(5, minutes) * 60.0

    def _request_timeout(self) -> float:
        try:
            timeout = int(self._cfg.get("request_timeout_seconds", 10))
        except (TypeError, ValueError):
            timeout = 10
        return float(max(3, min(60, timeout)))

    def _max_sparks(self) -> int:
        try:
            count = int(self._cfg.get("max_sparks", 5))
        except (TypeError, ValueError):
            count = 5
        return max(1, min(10, count))

    async def get_context(self, force: bool = False) -> WorldContext:
        """Return cached world clues, refreshing when due.

        Never raises: a failed refresh keeps the previous cache.
        """
        if not self.enabled:
            return WorldContext()

        now = self._clock()
        if (
            not force
            and self._context.fetched_at > 0
            and now - self._context.fetched_at < self._ttl_seconds()
        ):
            return self._context

        try:
            self._context = await self.refresh()
        except Exception as exc:  # noqa: BLE001 - external world is optional
            logger.warning("World spark refresh failed: %s", exc)
        return self._context

    def peek(self) -> WorldContext:
        """Return the cached context without triggering any network access."""
        if not self.enabled:
            return WorldContext()
        return self._context

    async def search_sparks(self, query: str, limit: int = 3) -> list[str]:
        """Explore configured external feeds on demand for an AI curiosity query.

        Unlike ``refresh()``, this bypasses static ``interest_keywords`` so the
        agent can follow spontaneous curiosity outside pre-configured tags.
        """
        if not self.enabled:
            return []
        terms = [t.strip().lower() for t in re.split(r"[\s,，、/|]+", query or "") if t.strip()]
        if not terms:
            return []

        matches: list[str] = []
        seen: set[str] = set()

        def _collect(line: str) -> None:
            cleaned = line.strip()[:160]
            if not cleaned:
                return
            lowered = cleaned.lower()
            if lowered in seen:
                return
            if any(term in lowered for term in terms):
                seen.add(lowered)
                matches.append(cleaned)

        for cached in self.peek().as_lines():
            _collect(cached)

        if self._search_api_enabled() and len(matches) < limit:
            try:
                api_sparks = await self._fetch_search_api(query, limit=limit)
                for spark in api_sparks:
                    cleaned = spark.strip()[:160]
                    if cleaned and cleaned.lower() not in seen:
                        seen.add(cleaned.lower())
                        matches.append(cleaned)
                        if len(matches) >= limit:
                            return matches[:limit]
            except Exception as exc:  # noqa: BLE001 - search API is optional
                logger.debug("Search API explore failed for %s: %s", query, exc)

        feeds = [
            str(url).strip()
            for url in (self._cfg.get("rss_feeds") or [])
            if str(url).strip()
        ]
        if feeds and len(matches) < limit:
            timeout = self._request_timeout()
            results = await asyncio.gather(
                *(asyncio.to_thread(self._http_get, url, timeout) for url in feeds),
                return_exceptions=True,
            )
            for result in results:
                if isinstance(result, Exception):
                    continue
                for spark in self._parse_feed(str(result), keywords=[]):
                    _collect(spark)
                    if len(matches) >= limit:
                        return matches[:limit]

        return matches[:limit]

    async def refresh(self) -> WorldContext:
        """Fetch all configured sources. Individual source failures are tolerated."""
        weather = ""
        weather_failed = False
        sparks: list[str] = []
        rss_failed = False
        search_failed = False

        if self._weather_enabled():
            try:
                weather = await self._fetch_weather()
            except Exception as exc:  # noqa: BLE001 - weather is optional
                logger.debug("Weather fetch failed: %s", exc)
                weather_failed = True

        feeds = [
            str(url).strip()
            for url in (self._cfg.get("rss_feeds") or [])
            if str(url).strip()
        ]
        if feeds:
            try:
                sparks.extend(await self._fetch_rss(feeds))
            except Exception as exc:  # noqa: BLE001 - RSS is optional
                logger.debug("RSS fetch failed: %s", exc)
                rss_failed = True

        keywords = [
            str(word).strip()
            for word in (self._cfg.get("interest_keywords") or [])
            if str(word).strip()
        ]
        if self._search_api_enabled() and keywords and len(sparks) < self._max_sparks():
            topic = keywords[self._keyword_cursor % len(keywords)]
            self._keyword_cursor += 1
            try:
                search_sparks = await self._fetch_search_api(
                    topic, limit=self._max_sparks() - len(sparks)
                )
                seen = {item.lower() for item in sparks}
                for item in search_sparks:
                    if item.lower() not in seen:
                        seen.add(item.lower())
                        sparks.append(item)
            except Exception as exc:  # noqa: BLE001 - search API is optional
                logger.debug("Search API refresh failed for %s: %s", topic, exc)
                search_failed = True

        # A transient source failure must not wipe the last good cache.
        if weather_failed and self._context.weather:
            weather = self._context.weather
        if (rss_failed or search_failed) and not sparks and self._context.sparks:
            sparks = list(self._context.sparks)

        return WorldContext(
            weather=weather[:200],
            sparks=sparks[: self._max_sparks()],
            fetched_at=self._clock(),
        )

    # ------------------------------------------------------------------
    # Weather (Open-Meteo, no API key)
    # ------------------------------------------------------------------

    def _weather_enabled(self) -> bool:
        cfg = self._cfg
        if not bool(cfg.get("weather_enabled", False)):
            return False
        try:
            lat = float(cfg.get("weather_latitude", 0.0))
            lon = float(cfg.get("weather_longitude", 0.0))
        except (TypeError, ValueError):
            return False
        return not (abs(lat) < 1e-6 and abs(lon) < 1e-6)

    async def _fetch_weather(self) -> str:
        cfg = self._cfg
        lat = float(cfg.get("weather_latitude", 0.0))
        lon = float(cfg.get("weather_longitude", 0.0))
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat:.4f}&longitude={lon:.4f}"
            "&current=temperature_2m,weather_code&timezone=auto"
        )
        raw = await asyncio.to_thread(
            self._http_get, url, self._request_timeout()
        )
        data = json.loads(raw)
        current = data.get("current") or {}
        code = int(current.get("weather_code", -1))
        label = _WMO_CODES.get(code, "天气不明")
        temperature = current.get("temperature_2m")
        name = str(cfg.get("weather_location_name") or "").strip()
        prefix = f"{name} " if name else ""
        if temperature is None:
            return f"天气：{prefix}{label}"
        return f"天气：{prefix}{label}，{temperature}°C"

    # ------------------------------------------------------------------
    # RSS / Atom with 0-LLM interest pre-filtering
    # ------------------------------------------------------------------

    async def _fetch_rss(self, feeds: list[str]) -> list[str]:
        timeout = self._request_timeout()
        results = await asyncio.gather(
            *(asyncio.to_thread(self._http_get, url, timeout) for url in feeds),
            return_exceptions=True,
        )

        successes = [result for result in results if not isinstance(result, Exception)]
        if not successes:
            first_error = next(
                (result for result in results if isinstance(result, Exception)),
                RuntimeError("all RSS feeds failed"),
            )
            raise first_error

        keywords = [
            str(word).strip().lower()
            for word in (self._cfg.get("interest_keywords") or [])
            if str(word).strip()
        ]

        sparks: list[str] = []
        seen: set[str] = set()
        for result in successes:
            for spark in self._parse_feed(str(result), keywords):
                key = spark.lower()
                if key in seen:
                    continue
                seen.add(key)
                sparks.append(spark)
                if len(sparks) >= self._max_sparks():
                    return sparks
        return sparks

    @staticmethod
    def _parse_feed(text: str, keywords: list[str]) -> list[str]:
        """Parse RSS/Atom text and return matching ``title — summary`` sparks."""
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            return []

        atom_ns = "{http://www.w3.org/2005/Atom}"
        rss1_ns = "{http://purl.org/rss/1.0/}"
        items = root.findall(".//item")
        if not items:
            items = root.findall(f".//{rss1_ns}item")
        if not items:
            items = root.findall(f".//{atom_ns}entry")

        sparks: list[str] = []
        for item in items:
            title = WorldSparkProvider._child_text(item, "title")
            if not title:
                title = WorldSparkProvider._child_text(item, f"{atom_ns}title")
            if not title:
                title = WorldSparkProvider._child_text(item, f"{rss1_ns}title")
            summary = WorldSparkProvider._child_text(item, "description")
            if not summary:
                summary = WorldSparkProvider._child_text(item, "summary")
            if not summary:
                summary = WorldSparkProvider._child_text(
                    item, f"{atom_ns}summary"
                )
            if not summary:
                summary = WorldSparkProvider._child_text(
                    item, f"{atom_ns}content"
                )
            if not summary:
                summary = WorldSparkProvider._child_text(
                    item, f"{rss1_ns}description"
                )
            title = WorldSparkProvider._clean_text(title)
            summary = WorldSparkProvider._clean_text(summary)
            if not title:
                continue

            haystack = f"{title} {summary}".lower()
            if keywords and not any(word in haystack for word in keywords):
                continue

            line = title
            if summary:
                line += f" — {summary[:60]}"
            sparks.append(line[:160])
        return sparks

    @staticmethod
    def _child_text(node: ET.Element, tag: str) -> str:
        child = node.find(tag)
        if child is None or child.text is None:
            return ""
        return child.text.strip()

    @staticmethod
    def _clean_text(text: str) -> str:
        text = html.unescape(_HTML_TAG_RE.sub(" ", text or ""))
        return _WHITESPACE_RE.sub(" ", text).strip()

    # ------------------------------------------------------------------
    # Universal Search API (supports GET & POST JSON endpoints)
    # ------------------------------------------------------------------

    def _search_api_enabled(self) -> bool:
        return bool(str(self._cfg.get("search_api_url") or "").strip())

    async def _fetch_search_api(self, query: str, limit: int = 3) -> list[str]:
        raw_url = str(self._cfg.get("search_api_url") or "").strip()
        if not raw_url or not query.strip():
            return []
        api_key = str(self._cfg.get("search_api_key") or "").strip()
        method_pref = str(self._cfg.get("search_api_method") or "auto").strip().lower()
        timeout = self._request_timeout()

        has_query_placeholder = "{query}" in raw_url
        has_key_placeholder = "{api_key}" in raw_url
        url_with_placeholders = raw_url
        if has_query_placeholder:
            url_with_placeholders = url_with_placeholders.replace(
                "{query}", urllib.parse.quote_plus(query.strip())
            )
        if has_key_placeholder:
            url_with_placeholders = url_with_placeholders.replace(
                "{api_key}", urllib.parse.quote_plus(api_key)
            )

        lowered_url = raw_url.lower()
        looks_like_get = (
            has_query_placeholder
            or "format=json" in lowered_url
            or "searx" in lowered_url
            or "serpapi.com" in lowered_url
        )
        if method_pref == "get":
            use_get = True
        elif method_pref in {"post", "post_json"}:
            use_get = False
        else:
            use_get = looks_like_get

        headers: dict[str, str] = {
            "User-Agent": "AstrBot-ResidentConsciousness/0.3 (+plugin)",
            "Accept": "application/json, text/plain, */*",
        }
        if api_key and not has_key_placeholder:
            headers["Authorization"] = f"Bearer {api_key}"
            headers["X-API-KEY"] = api_key

        if use_get:
            get_url = (
                url_with_placeholders
                if has_query_placeholder
                else self._append_get_params(url_with_placeholders, query, api_key)
            )
            status, body = await asyncio.to_thread(
                self._dispatch_request, "GET", get_url, headers, None, timeout
            )
            if status >= 400:
                raise RuntimeError(f"Search API GET failed with status {status}")
            return self._parse_search_response(body, limit=limit)

        payload = self._build_search_payload(raw_url, query, limit)
        post_headers = {**headers, "Content-Type": "application/json"}
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        status, body = await asyncio.to_thread(
            self._dispatch_request, "POST", url_with_placeholders, post_headers, body_bytes, timeout
        )
        if status == 405 and method_pref == "auto":
            get_url = self._append_get_params(url_with_placeholders, query, api_key)
            status, body = await asyncio.to_thread(
                self._dispatch_request, "GET", get_url, headers, None, timeout
            )
        if status >= 400:
            raise RuntimeError(f"Search API POST failed with status {status}")
        return self._parse_search_response(body, limit=limit)

    def _dispatch_request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout: float,
    ) -> tuple[int, str]:
        if method == "GET" and self._custom_http_get:
            return 200, self._http_get(url, timeout)
        return self._http_request(method, url, headers, body, timeout)

    @staticmethod
    def _append_get_params(url: str, query: str, api_key: str) -> str:
        parsed = urllib.parse.urlparse(url)
        params = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
        if "q" not in params and "query" not in params:
            params["q"] = query.strip()
        if "searx" in url.lower() and "format" not in params:
            params["format"] = "json"
        if "serpapi.com" in url.lower() and api_key and "api_key" not in params:
            params["api_key"] = api_key
        new_query = urllib.parse.urlencode(params)
        return urllib.parse.urlunparse(parsed._replace(query=new_query))

    @staticmethod
    def _build_search_payload(url: str, query: str, limit: int) -> dict[str, Any]:
        lowered = url.lower()
        count = max(1, min(10, int(limit)))
        if "serper.dev" in lowered:
            return {"q": query, "num": count}
        if "bochaai.com" in lowered:
            return {"query": query, "count": count, "summary": True}
        if "tavily.com" in lowered:
            return {"query": query, "max_results": count, "search_depth": "basic"}
        if "exa.ai" in lowered:
            return {
                "query": query,
                "numResults": count,
                "contents": {"text": {"maxCharacters": 200}},
            }
        if "firecrawl.dev" in lowered:
            return {"query": query, "limit": count}
        if "qianfan.baidubce.com" in lowered:
            return {
                "messages": [{"role": "user", "content": query}],
                "search_source": "baidu_search_v2",
            }
        return {"query": query, "max_results": count}

    @classmethod
    def _parse_search_response(cls, raw_text: str, limit: int = 3) -> list[str]:
        """Extract normalized ``title — snippet`` sparks from diverse JSON/XML responses."""
        text = (raw_text or "").strip()
        if not text:
            return []
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return cls._parse_feed(text, keywords=[])[:limit]

        items = cls._extract_result_dicts(data)
        sparks: list[str] = []
        seen: set[str] = set()
        for item in items:
            title = cls._clean_text(
                str(
                    item.get("title")
                    or item.get("name")
                    or item.get("heading")
                    or ""
                )
            )
            snippet = cls._clean_text(
                str(
                    item.get("snippet")
                    or item.get("content")
                    or item.get("description")
                    or item.get("summary")
                    or item.get("text")
                    or item.get("abstract")
                    or ""
                )
            )
            if not title and not snippet:
                continue
            line = title if title else snippet[:80]
            if title and snippet:
                line = f"{title} — {snippet[:60]}"
            line = line[:160]
            key = line.lower()
            if key not in seen:
                seen.add(key)
                sparks.append(line)
                if len(sparks) >= limit:
                    return sparks

        if not sparks and isinstance(data, dict):
            answer = cls._clean_text(
                str(data.get("answer") or data.get("summary") or data.get("AbstractText") or "")
            )
            if answer:
                sparks.append(answer[:160])
        return sparks[:limit]

    @classmethod
    def _extract_result_dicts(cls, data: Any) -> list[dict[str, Any]]:
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if not isinstance(data, dict):
            return []

        for key in (
            "results",
            "organic",
            "organic_results",
            "references",
            "items",
            "news",
            "list",
            "value",
        ):
            val = data.get(key)
            if isinstance(val, list):
                return [item for item in val if isinstance(item, dict)]

        for container_key in ("data", "webPages", "result", "response"):
            nested = data.get(container_key)
            if isinstance(nested, list):
                return [item for item in nested if isinstance(item, dict)]
            if isinstance(nested, dict):
                found = cls._extract_result_dicts(nested)
                if found:
                    return found
        return []

    @staticmethod
    def _default_http_request(
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout: float,
    ) -> tuple[int, str]:
        request = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read(300_000)
                charset = response.headers.get_content_charset() or "utf-8"
                return int(getattr(response, "status", 200)), payload.decode(
                    charset, errors="replace"
                )
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read(50_000).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                err_body = str(exc)
            return int(exc.code), err_body

    @staticmethod
    def _default_http_get(url: str, timeout: float) -> str:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "AstrBot-ResidentConsciousness/0.3 (+plugin)",
                "Accept": "application/json, application/rss+xml, application/xml, text/xml, */*",
            },
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read(200_000)
            charset = response.headers.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace")
