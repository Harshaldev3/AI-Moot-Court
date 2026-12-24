from __future__ import annotations

from contextlib import closing
import sqlite3
import threading
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings
from app.schemas.evaluation import EvaluationReport


class EvaluationStore:
    """SQLite-backed persistence for post-hearing evaluations (USE_LOCAL_DB=true)."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or settings.local_db_path
        self._lock = threading.Lock()
        self._memory_fallback: Dict[str, EvaluationReport] = {}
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
                    CREATE TABLE IF NOT EXISTS evaluations (
                        session_id TEXT PRIMARY KEY,
                        case_id TEXT NOT NULL,
                        user_total_score INTEGER NOT NULL,
                        opponent_total_score INTEGER NOT NULL,
                        winning_party TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        generated_at TEXT NOT NULL
                    )
                    """
                )
                conn.commit()

    def save(self, report: EvaluationReport) -> None:
        if not self._use_sqlite:
            with self._lock:
                self._memory_fallback[report.session_id] = report.model_copy(deep=True)
            return

        payload = report.model_dump_json()
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute(
                    """
                    INSERT INTO evaluations (
                        session_id, case_id, user_total_score, opponent_total_score,
                        winning_party, payload_json, generated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        user_total_score = excluded.user_total_score,
                        opponent_total_score = excluded.opponent_total_score,
                        winning_party = excluded.winning_party,
                        payload_json = excluded.payload_json,
                        generated_at = excluded.generated_at
                    """,
                    (
                        report.session_id,
                        report.case_id,
                        report.advocacy_report.user_total_score,
                        report.advocacy_report.opponent_total_score,
                        report.judgment.winning_party,
                        payload,
                        report.generated_at,
                    ),
                )
                conn.commit()

    def get(self, session_id: str) -> Optional[EvaluationReport]:
        if not self._use_sqlite:
            with self._lock:
                found = self._memory_fallback.get(session_id)
                return found.model_copy(deep=True) if found else None

        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT payload_json FROM evaluations WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
        if not row:
            return None
        return EvaluationReport.model_validate_json(row["payload_json"])

    def list_all(self) -> List[EvaluationReport]:
        if not self._use_sqlite:
            with self._lock:
                return [r.model_copy(deep=True) for r in self._memory_fallback.values()]

        with self._lock:
            with closing(self._connect()) as conn:
                rows = conn.execute(
                    "SELECT payload_json FROM evaluations ORDER BY generated_at DESC"
                ).fetchall()
        return [EvaluationReport.model_validate_json(r["payload_json"]) for r in rows]


evaluation_store = EvaluationStore()
