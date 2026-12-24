from __future__ import annotations

from contextlib import closing
import sqlite3
import threading
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings
from app.courtroom.state_machine import HearingSession


class SessionStore:
    """SQLite-backed session persistence (USE_LOCAL_DB=true) with thread safety."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or settings.local_db_path
        self._lock = threading.Lock()
        self._memory_fallback: Dict[str, HearingSession] = {}
        self._use_sqlite = settings.use_local_db
        if self._use_sqlite:
            self._init_db()

    def _connect(self) -> sqlite3.Connection:
        path = Path(self.db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS hearing_sessions (
                        session_id TEXT PRIMARY KEY,
                        case_id TEXT NOT NULL,
                        current_stage TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                conn.commit()

    def save(self, session: HearingSession) -> None:
        if not self._use_sqlite:
            with self._lock:
                self._memory_fallback[session.session_id] = session.model_copy(deep=True)
            return

        payload = session.model_dump_json()
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute(
                    """
                    INSERT INTO hearing_sessions (session_id, case_id, current_stage, payload_json, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        current_stage = excluded.current_stage,
                        payload_json = excluded.payload_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        session.session_id,
                        session.case_id,
                        session.current_stage.value,
                        payload,
                        session.updated_at,
                    ),
                )
                conn.commit()

    def get(self, session_id: str) -> Optional[HearingSession]:
        if not self._use_sqlite:
            with self._lock:
                found = self._memory_fallback.get(session_id)
                return found.model_copy(deep=True) if found else None

        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT payload_json FROM hearing_sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
        if not row:
            return None
        return HearingSession.model_validate_json(row["payload_json"])

    def list_sessions(self) -> List[HearingSession]:
        if not self._use_sqlite:
            with self._lock:
                return [s.model_copy(deep=True) for s in self._memory_fallback.values()]

        with self._lock:
            with closing(self._connect()) as conn:
                rows = conn.execute(
                    "SELECT payload_json FROM hearing_sessions ORDER BY updated_at DESC"
                ).fetchall()
        return [HearingSession.model_validate_json(r["payload_json"]) for r in rows]


session_store = SessionStore()
