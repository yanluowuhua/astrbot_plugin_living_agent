"""Native AstrBot control-page routes backed by the running plugin and SQLite."""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import math
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from .llm import resolve_native_persona
from .models import EmotionQuadrant, now_ts

logger = logging.getLogger("astrbot")
PLUGIN_NAME = "astrbot_plugin_living_agent"
_ROOT = Path(__file__).resolve().parent.parent
_PALETTES = {
    "calm": [("#8FA58C", "鼠尾草"), ("#EFE0C8", "奶油"), ("#8FA6B2", "雾蓝")],
    "excited": [("#D9B36C", "晨光金"), ("#E8C9A8", "杏色"), ("#C99A9A", "玫瑰")],
    "tense": [("#C99A9A", "玫瑰"), ("#D2A48E", "陶粉"), ("#B7AA9C", "暖灰")],
    "blue": [("#A79AB5", "薰衣草"), ("#8FA6B2", "雾蓝"), ("#CFC7C0", "米灰")],
}
_LIMITS = {
    "tick_interval_seconds": (10, 600),
    "min_wake_interval_minutes": (1, 180),
    "max_wake_interval_minutes": (5, 1440),
    "max_sleep_minutes": (60, 1440),
    "mind_thread_ttl_hours": (1, 720),
    "life_log_retention_days": (7, 3650),
    "mind_thread_retention_days": (1, 3650),
    "state_snapshot_interval_minutes": (0, 1440),
    "state_snapshot_retention_days": (1, 365),
    "group_cooldown_minutes": (0, 1440),
    "daily_proactive_limit": (-1, 10000),
    "bubble_delay_seconds": (0, 3),
    "passive_life_anchor_minutes": (0, 1440),
    "weather_latitude": (-90, 90),
    "weather_longitude": (-180, 180),
    "refresh_minutes": (1, 1440),
    "max_sparks": (1, 20),
    "request_timeout_seconds": (3, 300),
    "hour": (0, 23),
    "max_logs": (10, 2000),
    "max_retries": (0, 20),
    "max_life_memories": (5, 200),
    "impression_max_chars": (1, 1000),
    "min_interval_seconds": (0, 31536000),
    "repeat_rounds": (0, 10000),
}


class PluginPageApi:
    """Expose the control-page contract through AstrBot's authenticated bridge."""

    def __init__(self, plugin: Any) -> None:
        self.plugin = plugin
        self.storage = plugin.storage
        self.schema = json.loads(
            (_ROOT / "_conf_schema.json").read_text(encoding="utf-8")
        )
        self.actions = json.loads(
            (_ROOT / "views/control/actions.json").read_text(encoding="utf-8")
        )
        self._config_lock = asyncio.Lock()

    def register(self) -> None:
        """Register every declared endpoint once, including shared action routes."""
        register = getattr(self.plugin.context, "register_web_api", None)
        if not callable(register):
            return
        for method, path in sorted(
            {(a["method"], a["path"]) for a in self.actions.values()}
        ):
            register(
                f"/{PLUGIN_NAME}/{path}",
                partial(self.dispatch, method, path),
                [method],
                f"Resident consciousness: {path}",
            )

    async def dispatch(self, method: str, path: str) -> dict:
        """Read the host request and return a bridge-compatible response envelope.

        Args:
            method: Registered HTTP method.
            path: Registered endpoint relative to the plugin prefix.

        Returns:
            AstrBot success or error envelope, with page data under ``data``.
        """
        try:
            # AstrBot's native request proxy also works without a Quart app.
            try:
                from astrbot.api.web import request

                params = (
                    dict(request.query.items())
                    if method == "GET"
                    else await request.json()
                )
            except ImportError:
                from quart import request

                params = (
                    dict(request.args.items())
                    if method == "GET"
                    else await request.get_json()
                )
            if not isinstance(params, dict):
                raise ValueError("请求内容必须是 JSON 对象。")
            await self.plugin._ensure_boot_sync()
            result = (
                await self.read(path, params)
                if method == "GET"
                else await self.write(path, params)
            )
            return {"status": "ok", "data": result}
        except (ValueError, TypeError) as exc:
            return {"status": "error", "message": str(exc), "data": {}}
        except Exception:
            logger.exception(
                "Resident consciousness page request failed: %s %s", method, path
            )
            return {
                "status": "error",
                "message": "操作失败，请查看 AstrBot 日志。",
                "data": {},
            }

    async def read(self, path: str, query: dict) -> dict:
        """Build a read response from actual runtime state and persisted data.

        Args:
            path: Endpoint relative to the plugin prefix.
            query: Parsed query-string values.

        Returns:
            Page data without the host response envelope.

        Raises:
            ValueError: Query values or endpoint are invalid.
        """
        loop = self.plugin.loop
        state = asdict(loop.state)
        state["initialized"] = loop.state.is_initialized
        state["mood_label"] = (
            loop.state.emotion_label().value
            if loop.state.is_initialized
            else "待初始化"
        )
        if path in {"canvas", "overview", "config"}:
            persona = await resolve_native_persona(
                self.plugin.context, fallback_config=self.plugin.config
            )
            persona_data = {
                "name": persona.name or "常驻角色",
                "source": "AstrBot 原生人格",
            }
        if path in {"canvas", "overview"}:
            selected = (
                date.fromisoformat(str(query.get("date") or date.today().isoformat()))
                if path == "canvas"
                else date.today()
            )
            canvas = await asyncio.to_thread(self._canvas_sync, selected, state)
            canvas["persona"] = persona_data
            world = loop.world.peek()
            canvas["weather"] = world.weather if canvas["is_today"] else ""
            if path == "canvas":
                return canvas
            alerts = []
            if not loop.state.is_initialized:
                alerts.append(
                    {
                        "kind": "warn",
                        "text": "等待模型依据当前人格生成首次状态；尚未开始生活演进。",
                    }
                )
            if self.plugin.config.get("debug", {}).get("dry_run", True):
                alerts.append(
                    {
                        "kind": "warn",
                        "text": "演练模式已开启：不会实际发送主动消息，正常对话仍可回复。",
                    }
                )
            if not loop.is_running:
                alerts.append({"kind": "danger", "text": "后台意识循环已停止。"})
            providers = self.plugin.config.get("providers", {})
            return {
                "persona": persona_data,
                "now_ts": now_ts(),
                "state": {
                    **state,
                    "inner_thought": canvas["logs"][-1]["inner_thought"]
                    if canvas["logs"]
                    else "",
                },
                "loop": {
                    "running": loop.is_running,
                    "busy": loop._run_lock.locked(),
                    "dry_run": self.plugin.config.get("debug", {}).get("dry_run", True),
                    "next_pulse_at": state["next_wake_at"] if loop.is_running else 0,
                    "last_tick_at": state["last_tick_at"],
                    "tick_interval_seconds": self.plugin.config.get("schedule", {}).get(
                        "tick_interval_seconds", 60
                    ),
                },
                "today": canvas["stats"],
                "alerts": alerts,
                "recent_logs": list(reversed(canvas["logs"][-5:])),
                "trail": canvas["state_series"][-16:],
                "world": {"weather": world.weather, "sparks": world.sparks},
                "providers": {
                    "decision": providers.get("decision_provider_id") or "跟随默认",
                    "chat": providers.get("chat_provider_id") or "跟随默认",
                },
            }
        if path == "config":
            providers = [{"id": "", "label": "跟随 AstrBot 默认 Provider"}]
            getter = getattr(self.plugin.context, "get_all_providers", None)
            if callable(getter):
                for provider in getter():
                    meta = provider.meta()
                    providers.append({"id": meta.id, "label": meta.id})
            config = self._effective_config()
            return {
                "config": config,
                "providers": providers,
                "meta": {
                    "version": "0.4.0",
                    "db_path": str(self.storage.db_path),
                    "loop_running": loop.is_running,
                    "dry_run": config["debug"]["dry_run"],
                    "persona_source": f"AstrBot 原生人格「{persona_data['name']}」",
                    "snapshot_interval": config["schedule"][
                        "state_snapshot_interval_minutes"
                    ],
                    "snapshot_retention": config["schedule"][
                        "state_snapshot_retention_days"
                    ],
                },
            }
        if path == "health":
            return {
                "ok": True,
                "version": "0.4.0",
                "loop_running": loop.is_running,
                "dry_run": self.plugin.config.get("debug", {}).get("dry_run", True),
                "sse": False,
            }
        if path == "events":
            return {"mode": "poll", "interval_seconds": 5}
        return await asyncio.to_thread(self._read_storage_sync, path, query)

    def _effective_config(self) -> dict:
        """Merge schema defaults with known saved settings for the settings editor."""
        result = {}
        for key, spec in self.schema.items():
            if spec["type"] == "object":
                saved = self.plugin.config.get(key, {})
                result[key] = {
                    field: copy.deepcopy(saved.get(field, value.get("default")))
                    for field, value in spec["items"].items()
                }
            else:
                result[key] = self.plugin.config.get(key, spec.get("default"))
        return result

    def _dates_sync(self) -> list[dict]:
        """List days containing logs, memories, or samples, plus today."""
        with self.storage._connect() as conn:
            rows = conn.execute("""SELECT date FROM daily_memories UNION
                SELECT strftime('%Y-%m-%d', created_at, 'unixepoch', 'localtime') FROM life_logs UNION
                SELECT strftime('%Y-%m-%d', ts, 'unixepoch', 'localtime') FROM state_snapshots
                ORDER BY 1""").fetchall()
            memories = {r[0] for r in conn.execute("SELECT date FROM daily_memories")}
        dates = sorted({r[0] for r in rows if r[0]} | {date.today().isoformat()})
        return [{"date": day, "has_memory": day in memories} for day in dates]

    def _canvas_sync(self, selected: date, state: dict) -> dict:
        """Assemble one day's diary, actual state samples, and evolution changes."""
        if selected > date.today():
            raise ValueError("不能查看未来日期。")
        day = selected.isoformat()
        start = datetime.combine(selected, time.min).timestamp()
        end = datetime.combine(selected + timedelta(days=1), time.min).timestamp()
        today = selected == date.today()
        logs = []
        for entry in self.storage.get_life_logs_between_sync(
            start, end - 0.000001, limit=10000
        ):
            item = asdict(entry)
            item.update(ts=entry.created_at, date=day, umo_label=entry.target_umo)
            logs.append(item)
        with self.storage._connect() as conn:
            series = [
                {"ts": row["ts"], **json.loads(row["state"])}
                for row in conn.execute(
                    "SELECT * FROM state_snapshots WHERE ts >= ? AND ts < ? ORDER BY ts",
                    (start, end),
                )
            ]
            history = conn.execute(
                "SELECT * FROM evolution_history WHERE created_at >= ? AND created_at < ? ORDER BY id",
                (start, end),
            ).fetchall()
        if today and state["initialized"]:
            series.append({"ts": now_ts(), **state})
        spans = []
        awake_seconds = 0.0
        for left, right in zip(series, series[1:]):
            if left["is_sleeping"]:
                if spans and spans[-1]["end"] == left["ts"]:
                    spans[-1]["end"] = right["ts"]
                else:
                    spans.append({"start": left["ts"], "end": right["ts"]})
            else:
                awake_seconds += right["ts"] - left["ts"]
        if today and state["initialized"] and not state["is_sleeping"]:
            awake_seconds = max(
                awake_seconds, max(0, now_ts() - max(start, state["awake_since"]))
            )
        distribution = [
            {
                "label": mood.value,
                "count": sum(e["mood_label"] == mood.value for e in logs),
            }
            for mood in EmotionQuadrant
        ]
        dominant = max(distribution, key=lambda item: item["count"])
        label = (
            dominant["label"]
            if dominant["count"]
            else state["mood_label"]
            if today and state["initialized"]
            else ""
        )
        palette_key = {
            EmotionQuadrant.CALM.value: "calm",
            EmotionQuadrant.EXCITED.value: "excited",
            EmotionQuadrant.TENSE.value: "tense",
            EmotionQuadrant.BLUE.value: "blue",
        }.get(label, "")
        memory = self.storage.get_daily_memory_sync(day)
        profile = self.storage.load_self_profile_sync()
        dates = [item["date"] for item in self._dates_sync()]
        previous = [d for d in dates if d < day]
        following = [d for d in dates if d > day]
        return {
            "date": day,
            "is_today": today,
            "now_ts": now_ts(),
            "memory": asdict(memory) if memory else None,
            "logs": logs,
            "stats": {
                "moments": len(logs),
                "proactive": sum(bool(e["spoken_text"]) for e in logs),
                "awake_hours": round(awake_seconds / 3600, 1),
                "first_at": logs[0]["ts"] if logs else 0,
                "last_at": logs[-1]["ts"] if logs else 0,
                "tokens": sum(e["token_cost"] for e in logs),
            },
            "mood": {
                "label": label,
                "key": palette_key,
                "distribution": distribution,
                "palette": [
                    {"hex": color, "name": name}
                    for color, name in _PALETTES.get(palette_key, [])
                ],
            },
            "state_series": series,
            "sleep_spans": spans,
            "state": state if today else series[-1] if series else {},
            "evolution": {
                "current": {
                    "traits": profile.evolved_traits,
                    "habits": profile.evolved_habits,
                    "obsessions": profile.current_obsessions,
                    "updated_at": profile.updated_at,
                },
                "changes": [
                    change for row in history for change in json.loads(row["changes"])
                ],
            },
            "milestones": [
                asdict(m)
                for m in self.storage.list_life_memories_sync(limit=8)
                if start <= m.created_at < end
            ],
            "prev_date": previous[-1] if previous else None,
            "next_date": following[0] if following else None,
        }

    def _logs_sync(self, query: dict) -> dict:
        """Filter and paginate logs in SQLite, keeping statistics independent of pagination."""
        days = (
            1
            if query.get("range") == "today"
            else max(1, min(3650, int(query.get("range") or 7)))
        )
        start = datetime.combine(
            date.today() - timedelta(days=days - 1), time.min
        ).timestamp()
        conditions, args = ["created_at >= ?"], [start]
        for field, column in (("mood", "mood_label"), ("umo", "target_umo")):
            if query.get(field):
                conditions.append(f"{column} = ?")
                args.append(str(query[field]))
        if str(query.get("proactive", "")) == "1":
            conditions.append("spoken_text != ''")
        if query.get("keyword"):
            conditions.append(
                "instr(lower(action || ' ' || inner_thought || ' ' || spoken_text), lower(?)) > 0"
            )
            args.append(str(query["keyword"]).strip())
        where = " AND ".join(conditions)
        page_size = max(1, min(200, int(query.get("page_size") or 12)))
        with self.storage._connect() as conn:
            total, tokens = conn.execute(
                f"SELECT COUNT(*), COALESCE(SUM(token_cost), 0) FROM life_logs WHERE {where}",
                args,
            ).fetchone()
            total_pages = max(1, math.ceil(total / page_size))
            page = max(1, min(total_pages, int(query.get("page") or 1)))
            rows = conn.execute(
                f"SELECT * FROM life_logs WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                [*args, page_size, (page - 1) * page_size],
            ).fetchall()
            moods = [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT mood_label FROM life_logs ORDER BY mood_label"
                )
            ]
            umos = [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT target_umo FROM life_logs WHERE target_umo != '' ORDER BY target_umo"
                )
            ]
            stats_start = datetime.combine(
                date.today() - timedelta(days=13), time.min
            ).timestamp()
            stats_rows = conn.execute(
                """SELECT strftime('%Y-%m-%d', created_at, 'unixepoch', 'localtime') AS date,
                COUNT(*) AS count, SUM(spoken_text != '') AS proactive, SUM(token_cost) AS tokens
                FROM life_logs WHERE created_at >= ? GROUP BY date""",
                (stats_start,),
            ).fetchall()
        by_date = {r["date"]: dict(r) for r in stats_rows}
        stats = []
        for offset in range(13, -1, -1):
            day = (date.today() - timedelta(days=offset)).isoformat()
            stats.append(
                by_date.get(day, {"date": day, "count": 0, "proactive": 0, "tokens": 0})
            )
        logs = [
            {
                **dict(row),
                "ts": row["created_at"],
                "umo_label": row["target_umo"],
                "date": datetime.fromtimestamp(row["created_at"]).date().isoformat(),
            }
            for row in rows
        ]
        return {
            "logs": logs,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "stats": stats,
            "filters": {
                "moods": moods,
                "umos": [{"value": umo, "label": umo} for umo in umos],
            },
            "meta": {"total_tokens": tokens},
        }

    def _read_storage_sync(self, path: str, query: dict) -> dict:
        """Read the remaining history, export, and cleanup-preview endpoints."""
        if path == "canvas/dates":
            return {"dates": self._dates_sync()}
        if path in {"logs", "logs/stats", "export"}:
            result = self._logs_sync(query)
            if path == "logs":
                return result
            if path == "logs/stats":
                tokens, count = self.storage.token_stats_since_sync(0)
                return {
                    "stats": result["stats"],
                    "total_tokens": tokens,
                    "total_logs": count,
                }
            # Export the entire selected range, not just the first visible page.
            result = self._logs_sync({**query, "page_size": 200, "page": 1})
            logs = result["logs"]
            for page in range(2, result["total_pages"] + 1):
                logs.extend(
                    self._logs_sync({**query, "page_size": 200, "page": page})["logs"]
                )
            return {
                "format": "json",
                "content": json.dumps(logs, ensure_ascii=False, indent=2),
                "filename": f"resident-life-{date.today().isoformat()}.json",
            }
        with self.storage._connect() as conn:
            if path == "state-history":
                hours = max(1, min(720, float(query.get("hours") or 24)))
                return {
                    "points": [
                        {"ts": r["ts"], **json.loads(r["state"])}
                        for r in conn.execute(
                            "SELECT * FROM state_snapshots WHERE ts >= ? ORDER BY ts",
                            (now_ts() - hours * 3600,),
                        )
                    ]
                }
            if path == "evolution/history":
                items = [
                    {
                        "id": r["id"],
                        "created_at": r["created_at"],
                        **json.loads(r["profile"]),
                        "changes": json.loads(r["changes"]),
                    }
                    for r in conn.execute("SELECT * FROM evolution_history ORDER BY id")
                ]
                profile = self.storage.load_self_profile_sync()
                return {
                    "items": items,
                    "current": {
                        "traits": profile.evolved_traits,
                        "habits": profile.evolved_habits,
                        "obsessions": profile.current_obsessions,
                    },
                }
            if path == "logs/prune-preview":
                days = max(1, min(3650, int(query.get("days") or 90)))
                count, oldest = conn.execute(
                    "SELECT COUNT(*), MIN(created_at) FROM life_logs WHERE created_at < ?",
                    (now_ts() - days * 86400,),
                ).fetchone()
                return {"days": days, "count": count, "oldest_ts": oldest or 0}
        raise ValueError("未知的只读接口。")

    async def write(self, path: str, body: dict) -> dict:
        """Execute a declared write action using the running plugin components.

        Args:
            path: Endpoint relative to the plugin prefix.
            body: JSON request object.

        Returns:
            Action result without the host response envelope.

        Raises:
            ValueError: The request is invalid or the action cannot run.
        """
        loop = self.plugin.loop
        if path in {
            "actions/tick",
            "actions/reflect",
            "actions/loop/start",
        } and not self.plugin.config.get("enabled", True):
            raise ValueError("请先启用插件总开关。")
        if path == "actions/tick":
            if not await loop.run_once(force_wake=True):
                raise ValueError(
                    "模型本次未返回有效状态，未生成生活记录；请检查提供商配置与运行日志。"
                )
            return {"ok": True, "woke": True}
        if path == "actions/reflect":
            if not await loop.reflect_now():
                raise ValueError(
                    "本次未生成复盘：可能没有生活记录或模型调用失败，请查看运行日志。"
                )
            memory = await self.storage.get_daily_memory(date.today().isoformat())
            return {"ok": True, "summary": memory.summary if memory else ""}
        if path in {"actions/loop/start", "actions/loop/stop"}:
            async with self._config_lock:
                if path.endswith("start"):
                    await loop.start()
                else:
                    await loop.stop()
            return {"ok": True, "running": loop.is_running}
        if path in {"config/save", "config/reset"}:
            return await self._save_config(path, body)
        if path == "memories/self/reset":
            async with loop._run_lock:
                await self.storage.reset_self_profile()
            return {"ok": True}
        if path in {"logs/delete", "logs/prune"}:
            async with loop._run_lock:
                return await asyncio.to_thread(self._delete_logs_sync, path, body)
        raise ValueError("未知的写入接口。")

    def _delete_logs_sync(self, path: str, body: dict) -> dict:
        """Delete only the requested log or records outside the selected retention."""
        with self.storage._connect() as conn:
            if path == "logs/delete":
                log_id = int(body.get("id") or 0)
                deleted = conn.execute(
                    "DELETE FROM life_logs WHERE id = ?", (log_id,)
                ).rowcount
                if not deleted:
                    raise ValueError("这条生活记录不存在，或已经被删除。")
                return {"ok": True, "deleted": deleted}
            days = max(1, min(3650, int(body.get("days") or 90)))
            deleted = conn.execute(
                "DELETE FROM life_logs WHERE created_at < ?", (now_ts() - days * 86400,)
            ).rowcount
            return {"ok": True, "deleted": deleted, "days": days}

    async def _save_config(self, path: str, body: dict) -> dict:
        """Validate, persist, and apply settings while preserving runtime references."""
        async with self._config_lock:
            effective = self._effective_config()
            if path == "config/reset":
                group = str(body.get("group") or "")
                if group not in self.schema:
                    raise ValueError("未知的配置分组。")
                spec = self.schema[group]
                patch = {
                    group: {k: v.get("default") for k, v in spec["items"].items()}
                    if spec["type"] == "object"
                    else spec.get("default")
                }
            else:
                patch = body.get("config")
                if not isinstance(patch, dict):
                    raise ValueError("配置内容必须是 JSON 对象。")
            for key, value in patch.items():
                if key not in self.schema:
                    raise ValueError(f"未知的配置项：{key}")
                spec = self.schema[key]
                if spec["type"] == "object":
                    if not isinstance(value, dict):
                        raise ValueError(f"{key} 必须是对象。")
                    for field, item in value.items():
                        if field not in spec["items"]:
                            raise ValueError(f"未知的配置项：{key}.{field}")
                        self._validate_value(field, item, spec["items"][field])
                    effective[key].update(copy.deepcopy(value))
                else:
                    self._validate_value(key, value, spec)
                    effective[key] = value
            schedule = effective["schedule"]
            if (
                schedule["min_wake_interval_minutes"]
                > schedule["max_wake_interval_minutes"]
            ):
                raise ValueError("最小脉冲间隔不能超过最大脉冲间隔。")
            previous = copy.deepcopy(dict(self.plugin.config))
            blocked_before = set(self.plugin._blocked_umos)
            try:
                for key, value in effective.items():
                    if isinstance(value, dict):
                        self.plugin.config.setdefault(key, {}).update(value)
                    else:
                        self.plugin.config[key] = value
                await asyncio.to_thread(self.plugin._save_config_if_supported)
            except Exception:
                self.plugin.config.clear()
                self.plugin.config.update(previous)
                raise
            blocked = {
                str(u).strip()
                for u in effective["social"]["blocked_umos"]
                if str(u).strip()
            }
            self.plugin._blocked_umos = blocked
            for umo in blocked | blocked_before:
                await self.storage.set_session_enabled(umo, umo not in blocked)
            self.plugin._known_enabled_umos = {
                p.umo
                for p in await self.storage.list_enabled_sessions()
                if p.umo not in blocked
            }
            if not effective["enabled"]:
                await self.plugin.loop.stop()
            elif not previous.get("enabled", True):
                await self.plugin.loop.start()
            return {"ok": True, "config": effective}

    @staticmethod
    def _validate_value(field: str, value: Any, spec: dict) -> None:
        """Validate scalar settings before any configuration or runtime mutation.

        Args:
            field: Schema field name.
            value: Submitted JSON value.
            spec: Field type and allowed options.

        Raises:
            ValueError: The value has an invalid type, option, or numeric range.
        """
        kind = spec["type"]
        valid = (
            (kind == "bool" and type(value) is bool)
            or (kind == "int" and type(value) is int)
            or (
                kind == "float" and type(value) in (int, float) and math.isfinite(value)
            )
            or (kind == "string" and isinstance(value, str))
            or (
                kind == "list"
                and isinstance(value, list)
                and all(isinstance(v, str) for v in value)
            )
        )
        if not valid or (spec.get("options") and value not in spec["options"]):
            raise ValueError(f"{field} 的类型或取值不正确。")
        if field in _LIMITS:
            low, high = _LIMITS[field]
            if not low <= value <= high:
                raise ValueError(f"{field} 必须在 {low} 到 {high} 之间。")
        if field == "search_api_method" and value not in {"auto", "post_json", "get"}:
            raise ValueError("搜索请求方式必须是 auto、post_json 或 get。")
