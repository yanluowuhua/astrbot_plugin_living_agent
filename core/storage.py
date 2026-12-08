"""SQLite persistence layer for the Resident Consciousness plugin."""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .models import (
    AgentSelfProfile,
    DailyMemory,
    HomeostasisState,
    LifeLogEntry,
    LifeMemory,
    MindThread,
    MindThreadStatus,
    SessionProfile,
    clamp01,
    now_ts,
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS agent_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    energy REAL NOT NULL,
    social_battery REAL NOT NULL,
    boredom REAL NOT NULL,
    valence REAL NOT NULL,
    arousal REAL NOT NULL,
    location TEXT NOT NULL,
    current_action TEXT NOT NULL,
    action_until REAL NOT NULL,
    is_sleeping INTEGER NOT NULL,
    awake_since REAL NOT NULL DEFAULT 0.0,
    next_wake_at REAL NOT NULL,
    last_tick_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS life_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    location TEXT NOT NULL,
    action TEXT NOT NULL,
    inner_thought TEXT NOT NULL,
    mood_label TEXT NOT NULL,
    want_to_talk INTEGER NOT NULL DEFAULT 0,
    target_umo TEXT NOT NULL DEFAULT '',
    spoken_text TEXT NOT NULL DEFAULT '',
    token_cost INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_life_logs_created_at ON life_logs(created_at DESC);

CREATE TABLE IF NOT EXISTS mind_threads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    context_note TEXT NOT NULL DEFAULT '',
    priority REAL NOT NULL DEFAULT 0.5,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    expires_at REAL NOT NULL DEFAULT 0.0
);
CREATE INDEX IF NOT EXISTS idx_mind_threads_status ON mind_threads(status, priority DESC);

CREATE TABLE IF NOT EXISTS daily_memories (
    date TEXT PRIMARY KEY,
    summary TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_daily_memories_created_at ON daily_memories(created_at DESC);

CREATE TABLE IF NOT EXISTS session_profiles (
    umo TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    intimacy REAL NOT NULL DEFAULT 0.2,
    last_proactive_at REAL NOT NULL DEFAULT 0.0,
    proactive_count_today INTEGER NOT NULL DEFAULT 0,
    proactive_date TEXT NOT NULL DEFAULT '',
    pending_mentions TEXT NOT NULL DEFAULT '[]',
    pending_mention_seq INTEGER NOT NULL DEFAULT 0,
    impression_summary TEXT NOT NULL DEFAULT '',
    last_seen_at REAL NOT NULL DEFAULT 0.0,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_self_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    evolved_traits TEXT NOT NULL DEFAULT '',
    evolved_habits TEXT NOT NULL DEFAULT '',
    current_obsessions TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS life_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL DEFAULT 'milestone',
    content TEXT NOT NULL,
    salience REAL NOT NULL DEFAULT 0.7,
    created_at REAL NOT NULL,
    last_recalled_at REAL NOT NULL DEFAULT 0.0
);
CREATE INDEX IF NOT EXISTS idx_life_memories_salience ON life_memories(salience DESC, created_at DESC);

CREATE TABLE IF NOT EXISTS state_snapshots (
    ts REAL PRIMARY KEY,
    state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evolution_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    profile TEXT NOT NULL,
    changes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reflection_attempts (
    date TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL,
    next_attempt_at REAL NOT NULL
);
"""


class ResidentStorage:
    """SQLite-backed storage for agent state, life logs, mind threads, and sessions."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db_sync(self) -> None:
        """Create required SQLite tables and indexes if absent."""
        with self._connect() as conn:
            # Set once; WAL is persisted in the database header.
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.executescript(_SCHEMA_SQL)
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(agent_state)").fetchall()
            }
            if "awake_since" not in cols:
                conn.execute(
                    "ALTER TABLE agent_state ADD COLUMN awake_since REAL NOT NULL DEFAULT 0.0"
                )
            session_cols = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(session_profiles)"
                ).fetchall()
            }
            if "last_seen_at" not in session_cols:
                conn.execute(
                    "ALTER TABLE session_profiles ADD COLUMN last_seen_at REAL NOT NULL DEFAULT 0.0"
                )
            if "pending_mention_seq" not in session_cols:
                conn.execute(
                    "ALTER TABLE session_profiles ADD COLUMN pending_mention_seq INTEGER NOT NULL DEFAULT 0"
                )

    async def init_db(self) -> None:
        """Async wrapper to initialize the SQLite schema."""
        async with self._lock:
            await asyncio.to_thread(self.init_db_sync)

    def prune_old_data_sync(
        self,
        log_retention_days: int = 90,
        thread_retention_days: int = 30,
    ) -> tuple[int, int]:
        """Delete old life logs and stale thought threads; returns row counts."""
        now = now_ts()
        log_cutoff = now - max(1, int(log_retention_days)) * 86400.0
        thread_cutoff = now - max(1, int(thread_retention_days)) * 86400.0
        with self._connect() as conn:
            deleted_logs = conn.execute(
                "DELETE FROM life_logs WHERE created_at < ?", (log_cutoff,)
            ).rowcount
            deleted_threads = conn.execute(
                """
                DELETE FROM mind_threads
                WHERE (expires_at > 0 AND expires_at < ?)
                   OR (status != ? AND updated_at < ?)
                """,
                (now, str(MindThreadStatus.PENDING), thread_cutoff),
            ).rowcount
        return int(deleted_logs), int(deleted_threads)

    async def prune_old_data(
        self,
        log_retention_days: int = 90,
        thread_retention_days: int = 30,
    ) -> tuple[int, int]:
        async with self._lock:
            return await asyncio.to_thread(
                self.prune_old_data_sync,
                log_retention_days,
                thread_retention_days,
            )

    async def sample_state(
        self,
        state: HomeostasisState,
        interval_minutes: int = 5,
        retention_days: int = 30,
    ) -> None:
        """Save a real state sample when due and remove expired samples.

        Args:
            state: Current physical state, copied before the worker starts.
            interval_minutes: Minimum spacing between samples; zero disables sampling.
            retention_days: Number of days of samples to keep.
        """
        if interval_minutes <= 0:
            return
        payload = asdict(state)
        payload["mood_label"] = state.emotion_label().value
        async with self._lock:
            await asyncio.to_thread(
                self._sample_state_sync, payload, interval_minutes, retention_days
            )

    def _sample_state_sync(
        self, payload: dict, interval_minutes: int, retention_days: int
    ) -> None:
        """Apply the sampling interval and retention in one SQLite transaction."""
        ts = now_ts()
        with self._connect() as conn:
            last = conn.execute("SELECT MAX(ts) FROM state_snapshots").fetchone()[0]
            if last is None or ts - last >= interval_minutes * 60:
                conn.execute(
                    "INSERT INTO state_snapshots (ts, state) VALUES (?, ?)",
                    (ts, json.dumps(payload, ensure_ascii=False)),
                )
            conn.execute(
                "DELETE FROM state_snapshots WHERE ts < ?",
                (ts - max(1, retention_days) * 86400,),
            )

    # ------------------------------------------------------------------
    # agent_state (singleton row id=1)
    # ------------------------------------------------------------------

    def load_state_sync(self) -> HomeostasisState:
        """Load the singleton agent state, creating defaults if not yet persisted."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM agent_state WHERE id = 1").fetchone()
            if row is None:
                state = HomeostasisState()
                self._upsert_state(conn, state)
                return state
            if (
                row["current_action"] in {"刚清醒过来", "刚清醒过来，发呆放空"}
                and row["location"] == "卧室书桌前"
            ):
                # Only reset the legacy factory scene when no real decision is
                # present. Token counts cannot identify success reliably.
                genuine = conn.execute(
                    """SELECT 1 FROM life_logs WHERE action != '睡前复盘'
                    AND action NOT LIKE '在%聊了会%'
                    AND NOT (action IN ('刚清醒过来', '刚清醒过来，发呆放空')
                        AND inner_thought IN ('脑子卡了一下，先继续发呆。',
                            '刚才有点走神，先继续手头的事。')) LIMIT 1"""
                ).fetchone()
                if genuine is None:
                    state = HomeostasisState()
                    self._upsert_state(conn, state)
                    return state
            state = HomeostasisState(
                energy=float(row["energy"]),
                social_battery=float(row["social_battery"]),
                boredom=float(row["boredom"]),
                valence=float(row["valence"]),
                arousal=float(row["arousal"]),
                location=str(row["location"]),
                current_action=str(row["current_action"]),
                action_until=float(row["action_until"]),
                is_sleeping=bool(row["is_sleeping"]),
                awake_since=float(row["awake_since"]),
                next_wake_at=float(row["next_wake_at"]),
                last_tick_at=float(row["last_tick_at"]),
                updated_at=float(row["updated_at"]),
            )
            state.normalize()
            return state

    def save_state_sync(self, state: HomeostasisState) -> None:
        """Persist the singleton agent state."""
        state.normalize()
        state.updated_at = now_ts()
        with self._connect() as conn:
            self._upsert_state(conn, state)

    @staticmethod
    def _upsert_state(conn: sqlite3.Connection, state: HomeostasisState) -> None:
        conn.execute(
            """
            INSERT INTO agent_state (
                id, energy, social_battery, boredom, valence, arousal,
                location, current_action, action_until, is_sleeping,
                awake_since, next_wake_at, last_tick_at, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                energy = excluded.energy,
                social_battery = excluded.social_battery,
                boredom = excluded.boredom,
                valence = excluded.valence,
                arousal = excluded.arousal,
                location = excluded.location,
                current_action = excluded.current_action,
                action_until = excluded.action_until,
                is_sleeping = excluded.is_sleeping,
                awake_since = excluded.awake_since,
                next_wake_at = excluded.next_wake_at,
                last_tick_at = excluded.last_tick_at,
                updated_at = excluded.updated_at
            """,
            (
                state.energy,
                state.social_battery,
                state.boredom,
                state.valence,
                state.arousal,
                state.location,
                state.current_action,
                state.action_until,
                int(state.is_sleeping),
                state.awake_since,
                state.next_wake_at,
                state.last_tick_at,
                state.updated_at,
            ),
        )

    async def load_state(self) -> HomeostasisState:
        async with self._lock:
            return await asyncio.to_thread(self.load_state_sync)

    async def save_state(self, state: HomeostasisState) -> None:
        async with self._lock:
            await asyncio.to_thread(self.save_state_sync, state)

    async def claim_reflection_attempt(
        self, day: str, max_attempts: int, current_ts: float, force: bool = False
    ) -> bool:
        """Reserve a dated attempt and a five-minute retry window before calling LLM.

        Args:
            day: Date being summarized.
            max_attempts: Initial attempt plus allowed automatic retries.
            current_ts: Wall-clock timestamp used by the retry scheduler.
            force: Explicit manual request starts a fresh retry budget.

        Returns:
            Whether an attempt was reserved. Reservations survive restarts.
        """
        async with self._lock:
            return await asyncio.to_thread(
                self._claim_reflection_attempt_sync,
                day,
                max_attempts,
                current_ts,
                force,
            )

    def _claim_reflection_attempt_sync(
        self, day: str, max_attempts: int, current_ts: float, force: bool
    ) -> bool:
        """Atomically check the retry budget and reserve one provider attempt."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM reflection_attempts WHERE date = ?", (day,)
            ).fetchone()
            attempts = int(row["attempts"]) if row else 0
            if (
                not force
                and row
                and (attempts >= max_attempts or current_ts < row["next_attempt_at"])
            ):
                return False
            conn.execute(
                """INSERT INTO reflection_attempts (date, attempts, next_attempt_at)
                VALUES (?, ?, ?) ON CONFLICT(date) DO UPDATE SET
                attempts = excluded.attempts, next_attempt_at = excluded.next_attempt_at""",
                (day, 1 if force else attempts + 1, current_ts + 300),
            )
            return True

    # ------------------------------------------------------------------
    # life_logs
    # ------------------------------------------------------------------

    def append_life_log_sync(self, entry: LifeLogEntry) -> int:
        """Insert a life log entry and return its row ID."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO life_logs (
                    created_at, location, action, inner_thought, mood_label,
                    want_to_talk, target_umo, spoken_text, token_cost
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.created_at,
                    entry.location,
                    entry.action,
                    entry.inner_thought,
                    entry.mood_label,
                    int(entry.want_to_talk),
                    entry.target_umo,
                    entry.spoken_text,
                    entry.token_cost,
                ),
            )
            entry.id = int(cur.lastrowid)
            return entry.id

    @staticmethod
    def _row_to_life_log(row: sqlite3.Row) -> LifeLogEntry:
        return LifeLogEntry(
            id=int(row["id"]),
            created_at=float(row["created_at"]),
            location=str(row["location"]),
            action=str(row["action"]),
            inner_thought=str(row["inner_thought"]),
            mood_label=str(row["mood_label"]),
            want_to_talk=bool(row["want_to_talk"]),
            target_umo=str(row["target_umo"]),
            spoken_text=str(row["spoken_text"]),
            token_cost=int(row["token_cost"]),
        )

    def get_recent_life_logs_sync(self, limit: int = 10) -> list[LifeLogEntry]:
        """Return recent life log entries ordered newest-first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM life_logs ORDER BY created_at DESC, id DESC LIMIT ?",
                (max(1, limit),),
            ).fetchall()
        return [self._row_to_life_log(row) for row in rows]

    def get_life_logs_between_sync(
        self,
        start_ts: float,
        end_ts: float,
        limit: int = 200,
    ) -> list[LifeLogEntry]:
        """Return life logs in ``[start_ts, end_ts]`` ordered oldest-first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT * FROM life_logs
                    WHERE created_at >= ? AND created_at <= ?
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                )
                ORDER BY created_at ASC, id ASC
                """,
                (float(start_ts), float(end_ts), max(1, limit)),
            ).fetchall()
        return [self._row_to_life_log(row) for row in rows]

    def token_stats_since_sync(self, since_ts: float) -> tuple[int, int]:
        """Return ``(total_tokens, entry_count)`` for logs after ``since_ts``."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(token_cost), 0) AS tokens, COUNT(*) AS cnt
                FROM life_logs
                WHERE created_at >= ?
                """,
                (float(since_ts),),
            ).fetchone()
        return int(row["tokens"]), int(row["cnt"])

    def count_proactive_since_sync(self, since_ts: float) -> int:
        """Count life-log entries that actually spoke proactively after ``since_ts``."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM life_logs
                WHERE created_at >= ? AND want_to_talk = 1 AND spoken_text != ''
                """,
                (float(since_ts),),
            ).fetchone()
        return int(row["cnt"])

    def search_life_logs_sync(self, query: str, limit: int = 5) -> list[LifeLogEntry]:
        """Search past life logs matching any term in a curiosity/memory query."""
        terms = [
            t.strip() for t in re.split(r"[\s,，、/|]+", str(query or "")) if t.strip()
        ]
        if not terms:
            return []
        clauses = " OR ".join(
            "(action LIKE ? OR inner_thought LIKE ? OR spoken_text LIKE ?)"
            for _ in terms
        )
        params: list[object] = []
        for term in terms:
            like = f"%{term}%"
            params.extend((like, like, like))
        params.append(max(1, limit))
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM life_logs
                WHERE {clauses}
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [self._row_to_life_log(row) for row in rows]

    async def append_life_log(self, entry: LifeLogEntry) -> int:
        async with self._lock:
            return await asyncio.to_thread(self.append_life_log_sync, entry)

    async def get_recent_life_logs(self, limit: int = 10) -> list[LifeLogEntry]:
        async with self._lock:
            return await asyncio.to_thread(self.get_recent_life_logs_sync, limit)

    async def get_life_logs_between(
        self, start_ts: float, end_ts: float, limit: int = 200
    ) -> list[LifeLogEntry]:
        async with self._lock:
            return await asyncio.to_thread(
                self.get_life_logs_between_sync, start_ts, end_ts, limit
            )

    async def token_stats_since(self, since_ts: float) -> tuple[int, int]:
        async with self._lock:
            return await asyncio.to_thread(self.token_stats_since_sync, since_ts)

    async def count_proactive_since(self, since_ts: float) -> int:
        async with self._lock:
            return await asyncio.to_thread(self.count_proactive_since_sync, since_ts)

    async def search_life_logs(self, query: str, limit: int = 5) -> list[LifeLogEntry]:
        async with self._lock:
            return await asyncio.to_thread(self.search_life_logs_sync, query, limit)

    # ------------------------------------------------------------------
    # mind_threads
    # ------------------------------------------------------------------

    def add_mind_thread_sync(self, thread: MindThread) -> int:
        """Persist a new suspended mind thread and return its row ID."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO mind_threads (
                    topic, context_note, priority, status,
                    created_at, updated_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    thread.topic,
                    thread.context_note,
                    thread.priority,
                    str(thread.status),
                    thread.created_at,
                    thread.updated_at,
                    thread.expires_at,
                ),
            )
            thread.id = int(cur.lastrowid)
            return thread.id

    def list_pending_mind_threads_sync(self, limit: int = 8) -> list[MindThread]:
        """Return active pending mind threads ordered by priority."""
        now = now_ts()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM mind_threads
                WHERE status = ? AND (expires_at = 0.0 OR expires_at > ?)
                ORDER BY priority DESC, created_at DESC
                LIMIT ?
                """,
                (str(MindThreadStatus.PENDING), now, max(1, limit)),
            ).fetchall()
        return [
            MindThread(
                id=int(r["id"]),
                topic=str(r["topic"]),
                context_note=str(r["context_note"]),
                priority=float(r["priority"]),
                status=str(r["status"]),
                created_at=float(r["created_at"]),
                updated_at=float(r["updated_at"]),
                expires_at=float(r["expires_at"]),
            )
            for r in rows
        ]

    def update_mind_thread_status_sync(self, thread_id: int, status: str) -> None:
        """Update status of a mind thread by ID."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE mind_threads SET status = ?, updated_at = ? WHERE id = ?",
                (str(status), now_ts(), thread_id),
            )

    async def add_mind_thread(self, thread: MindThread) -> int:
        async with self._lock:
            return await asyncio.to_thread(self.add_mind_thread_sync, thread)

    async def list_pending_mind_threads(self, limit: int = 8) -> list[MindThread]:
        async with self._lock:
            return await asyncio.to_thread(self.list_pending_mind_threads_sync, limit)

    async def update_mind_thread_status(self, thread_id: int, status: str) -> None:
        async with self._lock:
            await asyncio.to_thread(
                self.update_mind_thread_status_sync, thread_id, status
            )

    # ------------------------------------------------------------------
    # daily_memories (sleep-time reflection output)
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_daily_memory(row: sqlite3.Row) -> DailyMemory:
        return DailyMemory(
            date=str(row["date"]),
            summary=str(row["summary"]),
            created_at=float(row["created_at"]),
        )

    def upsert_daily_memory_sync(
        self, date_str: str, summary: str, created_at: float | None = None
    ) -> DailyMemory:
        """Create or replace the compressed memory for one date."""
        memory = DailyMemory(
            date=str(date_str),
            summary=str(summary),
            created_at=created_at if created_at is not None else now_ts(),
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO daily_memories (date, summary, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(date) DO UPDATE SET
                    summary = excluded.summary,
                    created_at = excluded.created_at
                """,
                (memory.date, memory.summary, memory.created_at),
            )
        return memory

    def get_daily_memory_sync(self, date_str: str) -> DailyMemory | None:
        """Fetch the memory for a specific date, if it exists."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM daily_memories WHERE date = ?", (str(date_str),)
            ).fetchone()
        return self._row_to_daily_memory(row) if row is not None else None

    def get_recent_daily_memories_sync(self, limit: int = 3) -> list[DailyMemory]:
        """Return recent daily memories, newest date first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM daily_memories
                ORDER BY date DESC, created_at DESC
                LIMIT ?
                """,
                (max(1, limit),),
            ).fetchall()
        return [self._row_to_daily_memory(row) for row in rows]

    async def upsert_daily_memory(self, date_str: str, summary: str) -> DailyMemory:
        async with self._lock:
            return await asyncio.to_thread(
                self.upsert_daily_memory_sync, date_str, summary
            )

    async def get_daily_memory(self, date_str: str) -> DailyMemory | None:
        async with self._lock:
            return await asyncio.to_thread(self.get_daily_memory_sync, date_str)

    async def get_recent_daily_memories(self, limit: int = 3) -> list[DailyMemory]:
        async with self._lock:
            return await asyncio.to_thread(self.get_recent_daily_memories_sync, limit)

    # ------------------------------------------------------------------
    # session_profiles (strictly isolated per UMO)
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_profile(row: sqlite3.Row) -> SessionProfile:
        try:
            pending = json.loads(row["pending_mentions"] or "[]")
            if not isinstance(pending, list):
                pending = []
        except json.JSONDecodeError:
            pending = []
        return SessionProfile(
            umo=str(row["umo"]),
            enabled=bool(row["enabled"]),
            intimacy=float(row["intimacy"]),
            last_proactive_at=float(row["last_proactive_at"]),
            proactive_count_today=int(row["proactive_count_today"]),
            proactive_date=str(row["proactive_date"]),
            pending_mentions=[str(item) for item in pending],
            pending_mention_seq=int(row["pending_mention_seq"]),
            impression_summary=str(row["impression_summary"]),
            last_seen_at=float(row["last_seen_at"])
            if "last_seen_at" in row.keys()
            else 0.0,
            updated_at=float(row["updated_at"]),
        )

    def get_session_profile_sync(self, umo: str) -> SessionProfile | None:
        """Fetch a session profile by UMO, or None if not bound."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM session_profiles WHERE umo = ?", (umo,)
            ).fetchone()
            return self._row_to_profile(row) if row is not None else None

    def upsert_session_profile_sync(self, profile: SessionProfile) -> None:
        """Create or update a session profile."""
        profile.updated_at = now_ts()
        pending_json = json.dumps(profile.pending_mentions, ensure_ascii=False)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO session_profiles (
                    umo, enabled, intimacy, last_proactive_at,
                    proactive_count_today, proactive_date,
                    pending_mentions, impression_summary, last_seen_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(umo) DO UPDATE SET
                    enabled = excluded.enabled,
                    intimacy = excluded.intimacy,
                    last_proactive_at = excluded.last_proactive_at,
                    proactive_count_today = excluded.proactive_count_today,
                    proactive_date = excluded.proactive_date,
                    pending_mentions = excluded.pending_mentions,
                    impression_summary = excluded.impression_summary,
                    last_seen_at = CASE
                        WHEN excluded.last_seen_at > 0 THEN excluded.last_seen_at
                        ELSE session_profiles.last_seen_at
                    END,
                    updated_at = excluded.updated_at
                """,
                (
                    profile.umo,
                    int(profile.enabled),
                    profile.intimacy,
                    profile.last_proactive_at,
                    profile.proactive_count_today,
                    profile.proactive_date,
                    pending_json,
                    profile.impression_summary,
                    profile.last_seen_at,
                    profile.updated_at,
                ),
            )

    def list_enabled_sessions_sync(self) -> list[SessionProfile]:
        """List all enabled session profiles."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM session_profiles WHERE enabled = 1 ORDER BY updated_at DESC"
            ).fetchall()
        return [self._row_to_profile(r) for r in rows]

    def set_session_enabled_sync(self, umo: str, enabled: bool) -> SessionProfile:
        """Bind or unbind a session UMO while preserving existing metadata."""
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO session_profiles (umo, enabled, updated_at)
                VALUES (?, ?, ?) ON CONFLICT(umo) DO UPDATE SET
                enabled = excluded.enabled, updated_at = excluded.updated_at""",
                (umo, int(enabled), now_ts()),
            )
        profile = self.get_session_profile_sync(umo)
        assert profile is not None
        return profile

    def append_pending_mention_sync(
        self, umo: str, text: str, max_items: int = 5
    ) -> SessionProfile:
        """Queue an @mention received during sleep for a later catch-up reply."""
        profile = self.get_session_profile_sync(umo)
        if profile is None:
            profile = SessionProfile(umo=umo)
        cleaned = " ".join(str(text or "").split())
        if cleaned:
            profile.pending_mentions.append(cleaned[:200])
            profile.pending_mentions = profile.pending_mentions[-max(1, max_items) :]
            with self._connect() as conn:
                conn.execute(
                    """INSERT INTO session_profiles
                    (umo, pending_mentions, pending_mention_seq, updated_at)
                    VALUES (?, ?, 1, ?) ON CONFLICT(umo) DO UPDATE SET
                    pending_mentions = excluded.pending_mentions,
                    pending_mention_seq = session_profiles.pending_mention_seq + 1,
                    updated_at = excluded.updated_at""",
                    (
                        umo,
                        json.dumps(profile.pending_mentions, ensure_ascii=False),
                        now_ts(),
                    ),
                )
            profile.pending_mention_seq += 1
        return profile

    def clear_pending_mentions_sync(self, umo: str) -> None:
        """Clear queued sleep-time @mentions after a catch-up attempt."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE session_profiles SET pending_mentions = '[]', updated_at = ? WHERE umo = ?",
                (now_ts(), umo),
            )

    def record_delivery_sync(
        self, umo: str, handled_through: int | None = None
    ) -> None:
        """Update delivery counters and acknowledge only the captured queue.

        Args:
            umo: Session that received the message.
            handled_through: Append sequence captured before generation, or None
                when the caller did not generate a reply to queued mentions.
        """
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM session_profiles WHERE umo = ?", (umo,)
            ).fetchone()
            if row is None:
                return
            profile = self._row_to_profile(row)
            ts = now_ts()
            today = datetime.fromtimestamp(ts).date().isoformat()
            count = (
                profile.proactive_count_today if profile.proactive_date == today else 0
            )
            pending = profile.pending_mentions
            if handled_through is not None:
                # Each append increments the sequence even when the bounded queue
                # drops its oldest entry. Preserve every append after the snapshot,
                # including messages with identical text.
                new_count = max(0, profile.pending_mention_seq - handled_through)
                pending = pending[-new_count:] if new_count else []
            conn.execute(
                """UPDATE session_profiles SET last_proactive_at = ?,
                proactive_date = ?, proactive_count_today = ?,
                pending_mentions = ?, updated_at = ? WHERE umo = ?""",
                (
                    ts,
                    today,
                    count + 1,
                    json.dumps(pending, ensure_ascii=False),
                    ts,
                    umo,
                ),
            )

    async def record_delivery(
        self, umo: str, handled_through: int | None = None
    ) -> None:
        """Persist delivery metadata without overwriting concurrent session edits."""
        async with self._lock:
            await asyncio.to_thread(self.record_delivery_sync, umo, handled_through)

    async def update_session_impression(self, umo: str, summary: str) -> None:
        """Update only the impression, preserving concurrent queue and mute edits."""
        async with self._lock:
            await asyncio.to_thread(self._update_session_impression_sync, umo, summary)

    def _update_session_impression_sync(self, umo: str, summary: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE session_profiles SET impression_summary = ?, updated_at = ? WHERE umo = ?",
                (summary, now_ts(), umo),
            )

    def load_session_last_seen_sync(self) -> dict[str, float]:
        """Return persisted ``{umo: last_seen_at}`` for all sessions with recorded activity."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT umo, last_seen_at FROM session_profiles WHERE last_seen_at > 0"
            ).fetchall()
        return {str(r["umo"]): float(r["last_seen_at"]) for r in rows}

    def batch_update_last_seen_sync(self, updates: dict[str, float]) -> None:
        """Persist batched ``last_seen_at`` timestamps in a single transaction."""
        if not updates:
            return
        now = now_ts()
        params = [
            (str(umo), float(ts), now)
            for umo, ts in updates.items()
            if str(umo).strip() and float(ts) > 0.0
        ]
        if not params:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO session_profiles (umo, last_seen_at, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(umo) DO UPDATE SET
                    last_seen_at = MAX(session_profiles.last_seen_at, excluded.last_seen_at)
                """,
                params,
            )

    async def load_session_last_seen(self) -> dict[str, float]:
        async with self._lock:
            return await asyncio.to_thread(self.load_session_last_seen_sync)

    async def batch_update_last_seen(self, updates: dict[str, float]) -> None:
        if not updates:
            return
        async with self._lock:
            await asyncio.to_thread(self.batch_update_last_seen_sync, updates)

    async def get_session_profile(self, umo: str) -> SessionProfile | None:
        async with self._lock:
            return await asyncio.to_thread(self.get_session_profile_sync, umo)

    async def upsert_session_profile(self, profile: SessionProfile) -> None:
        async with self._lock:
            await asyncio.to_thread(self.upsert_session_profile_sync, profile)

    async def list_enabled_sessions(self) -> list[SessionProfile]:
        async with self._lock:
            return await asyncio.to_thread(self.list_enabled_sessions_sync)

    async def set_session_enabled(self, umo: str, enabled: bool) -> SessionProfile:
        async with self._lock:
            return await asyncio.to_thread(self.set_session_enabled_sync, umo, enabled)

    async def append_pending_mention(self, umo: str, text: str) -> SessionProfile:
        async with self._lock:
            return await asyncio.to_thread(self.append_pending_mention_sync, umo, text)

    async def clear_pending_mentions(self, umo: str) -> None:
        async with self._lock:
            await asyncio.to_thread(self.clear_pending_mentions_sync, umo)

    # ------------------------------------------------------------------
    # agent_self_profile (self-evolving traits, habits, obsessions)
    # ------------------------------------------------------------------

    def load_self_profile_sync(self) -> AgentSelfProfile:
        """Load the self-evolving persona profile, creating an empty one if absent."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM agent_self_profile WHERE id = 1"
            ).fetchone()
            if row is None:
                return AgentSelfProfile()
            return AgentSelfProfile(
                evolved_traits=str(row["evolved_traits"]),
                evolved_habits=str(row["evolved_habits"]),
                current_obsessions=str(row["current_obsessions"]),
                updated_at=float(row["updated_at"]),
            )

    def save_self_profile_sync(self, profile: AgentSelfProfile) -> None:
        """Persist the self-evolving persona profile."""
        profile.updated_at = now_ts()
        with self._connect() as conn:
            previous = conn.execute(
                "SELECT * FROM agent_self_profile WHERE id = 1"
            ).fetchone()
            current = {
                "traits": profile.evolved_traits[:300],
                "habits": profile.evolved_habits[:300],
                "obsessions": profile.current_obsessions[:300],
            }
            changes = []
            for field, column in (
                ("traits", "evolved_traits"),
                ("habits", "evolved_habits"),
                ("obsessions", "current_obsessions"),
            ):
                before = str(previous[column]) if previous else ""
                if before != current[field]:
                    changes.append(
                        {"field": field, "before": before, "after": current[field]}
                    )
            if changes:
                conn.execute(
                    "INSERT INTO evolution_history (created_at, profile, changes) VALUES (?, ?, ?)",
                    (
                        profile.updated_at,
                        json.dumps(current, ensure_ascii=False),
                        json.dumps(changes, ensure_ascii=False),
                    ),
                )
            conn.execute(
                """
                INSERT INTO agent_self_profile (
                    id, evolved_traits, evolved_habits, current_obsessions, updated_at
                ) VALUES (1, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    evolved_traits = excluded.evolved_traits,
                    evolved_habits = excluded.evolved_habits,
                    current_obsessions = excluded.current_obsessions,
                    updated_at = excluded.updated_at
                """,
                (
                    profile.evolved_traits[:300],
                    profile.evolved_habits[:300],
                    profile.current_obsessions[:300],
                    profile.updated_at,
                ),
            )

    def reset_self_profile_sync(self) -> AgentSelfProfile:
        """Clear all self-evolved traits back to factory configuration."""
        blank = AgentSelfProfile()
        self.save_self_profile_sync(blank)
        return blank

    async def load_self_profile(self) -> AgentSelfProfile:
        async with self._lock:
            return await asyncio.to_thread(self.load_self_profile_sync)

    async def save_self_profile(self, profile: AgentSelfProfile) -> None:
        async with self._lock:
            await asyncio.to_thread(self.save_self_profile_sync, profile)

    async def reset_self_profile(self) -> AgentSelfProfile:
        async with self._lock:
            return await asyncio.to_thread(self.reset_self_profile_sync)

    # ------------------------------------------------------------------
    # life_memories (long-term AI inner-life milestones & associative recall)
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_life_memory(row: sqlite3.Row) -> LifeMemory:
        return LifeMemory(
            id=int(row["id"]),
            kind=str(row["kind"]),
            content=str(row["content"]),
            salience=float(row["salience"]),
            created_at=float(row["created_at"]),
            last_recalled_at=float(row["last_recalled_at"]),
        )

    def add_life_memory_sync(self, memory: LifeMemory, max_items: int = 40) -> int:
        """Persist a long-term inner-life milestone, deduplicating and pruning excess."""
        content = " ".join(str(memory.content or "").split())[:200]
        if not content:
            return 0
        salience = clamp01(memory.salience)
        kind = str(memory.kind or "milestone").strip()[:24] or "milestone"
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, content, salience FROM life_memories ORDER BY created_at DESC LIMIT 60"
            ).fetchall()
            for row in existing:
                old = str(row["content"])
                if content == old or (
                    min(len(content), len(old)) >= 6
                    and (content in old or old in content)
                ):
                    conn.execute(
                        "UPDATE life_memories SET content = ?, salience = ?, kind = ? WHERE id = ?",
                        (
                            content,
                            max(float(row["salience"]), salience),
                            kind,
                            int(row["id"]),
                        ),
                    )
                    return int(row["id"])

            cur = conn.execute(
                """
                INSERT INTO life_memories (kind, content, salience, created_at, last_recalled_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (kind, content, salience, memory.created_at, memory.last_recalled_at),
            )
            new_id = int(cur.lastrowid)
            if max_items > 0:
                conn.execute(
                    """
                    DELETE FROM life_memories
                    WHERE id NOT IN (
                        SELECT id FROM life_memories
                        ORDER BY salience DESC, created_at DESC
                        LIMIT ?
                    )
                    """,
                    (max(1, int(max_items)),),
                )
            return new_id

    def list_life_memories_sync(self, limit: int = 8) -> list[LifeMemory]:
        """List top AI inner-life milestones ordered by salience and recency."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM life_memories
                ORDER BY salience DESC, created_at DESC, id DESC
                LIMIT ?
                """,
                (max(1, limit),),
            ).fetchall()
        return [self._row_to_life_memory(row) for row in rows]

    def search_inner_memories_sync(self, query: str, limit: int = 4) -> list[str]:
        """Associative search across AI life_memories, daily_memories, and life_logs."""
        terms = [
            t.strip()
            for t in re.split(r"[\s,，、/|]+", str(query or ""))
            if len(t.strip()) >= 2
        ]
        if not terms:
            return []

        cap = max(1, limit)
        results: list[str] = []
        seen: set[str] = set()

        def _add(label: str) -> None:
            if label not in seen and len(results) < cap:
                seen.add(label)
                results.append(label)

        with self._connect() as conn:
            # 1. Long-term life milestones
            m_clauses = " OR ".join("content LIKE ?" for _ in terms)
            m_params = [f"%{t}%" for t in terms] + [cap]
            for row in conn.execute(
                f"SELECT content FROM life_memories WHERE {m_clauses} ORDER BY salience DESC, created_at DESC LIMIT ?",
                tuple(m_params),
            ).fetchall():
                _add(f"[生命印记] {str(row['content'])[:120]}")

            # 2. Historical daily memories
            if len(results) < cap:
                d_clauses = " OR ".join("summary LIKE ?" for _ in terms)
                d_params = [f"%{t}%" for t in terms] + [cap]
                for row in conn.execute(
                    f"SELECT date, summary FROM daily_memories WHERE {d_clauses} ORDER BY date DESC LIMIT ?",
                    tuple(d_params),
                ).fetchall():
                    _add(f"[日记忆 {row['date']}] {str(row['summary'])[:120]}")

            # 3. Granular life logs
            if len(results) < cap:
                l_clauses = " OR ".join(
                    "(action LIKE ? OR inner_thought LIKE ? OR spoken_text LIKE ?)"
                    for _ in terms
                )
                l_params: list[object] = []
                for t in terms:
                    like = f"%{t}%"
                    l_params.extend((like, like, like))
                l_params.append(cap)
                for row in conn.execute(
                    f"SELECT action, inner_thought FROM life_logs WHERE {l_clauses} ORDER BY created_at DESC LIMIT ?",
                    tuple(l_params),
                ).fetchall():
                    snippet = (
                        str(row["inner_thought"] or "").strip()
                        or str(row["action"] or "").strip()
                    )
                    if snippet:
                        _add(f"[过往经历] {row['action']}：{snippet[:80]}")

        return results[:cap]

    async def add_life_memory(self, memory: LifeMemory, max_items: int = 40) -> int:
        async with self._lock:
            return await asyncio.to_thread(self.add_life_memory_sync, memory, max_items)

    async def list_life_memories(self, limit: int = 8) -> list[LifeMemory]:
        async with self._lock:
            return await asyncio.to_thread(self.list_life_memories_sync, limit)

    async def search_inner_memories(self, query: str, limit: int = 4) -> list[str]:
        async with self._lock:
            return await asyncio.to_thread(
                self.search_inner_memories_sync, query, limit
            )
