import time
import logging
from typing import Dict, List, Optional

from database import get_connection, ConversationLogger

logger = logging.getLogger(__name__)


class CallSessionManager:
    """Gère les sessions d'appel avec persistance SQLite."""

    def __init__(self):
        self._logger = ConversationLogger()

    def create_session(self, call_sid: str, from_number: str) -> Dict:
        with get_connection() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sessions (call_sid, from_number, started_at, status) VALUES (?, ?, ?, 'active')",
                (call_sid, from_number, time.time())
            )
        self._logger.log_event(call_sid, "session_started", {"from_number": from_number})
        session = {"call_sid": call_sid, "from_number": from_number, "started_at": time.time(), "history": []}
        logger.info(f"Session créée: {call_sid} ({from_number})")
        return session

    def get_session(self, call_sid: str) -> Optional[Dict]:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE call_sid = ?", (call_sid,)
            ).fetchone()
            if not row:
                return None
            session = dict(row)
            history = self._get_history(call_sid)
            session["history"] = history
            return session

    def _get_history(self, call_sid: str) -> List[Dict]:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT role, content FROM messages WHERE call_sid = ? ORDER BY timestamp",
                (call_sid,)
            ).fetchall()
            return [{"role": row["role"], "content": row["content"]} for row in rows]

    def add_to_history(self, call_sid: str, role: str, content: str):
        self._logger.log_message(call_sid, role, content)
        with get_connection() as conn:
            conn.execute(
                "UPDATE sessions SET message_count = message_count + 1 WHERE call_sid = ?",
                (call_sid,)
            )

    def end_session(self, call_sid: str):
        with get_connection() as conn:
            conn.execute(
                "UPDATE sessions SET ended_at = ?, duration = ? - started_at, status = 'completed' WHERE call_sid = ?",
                (time.time(), time.time(), call_sid)
            )
        self._logger.log_event(call_sid, "session_ended")
        logger.info(f"Session terminée: {call_sid}")

    def get_active_sessions(self) -> int:
        with get_connection() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM sessions WHERE status = 'active'"
            ).fetchone()[0]
