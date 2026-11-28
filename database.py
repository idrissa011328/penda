import sqlite3
import json
import time
import logging
from pathlib import Path
from typing import Dict, List, Optional
from contextlib import contextmanager

logger = logging.getLogger(__name__)

DB_DIR = Path(__file__).resolve().parent / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DB_DIR / "penda.db"


def init_db():
    """Initialise la base de données SQLite."""
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                call_sid TEXT PRIMARY KEY,
                from_number TEXT NOT NULL,
                started_at REAL NOT NULL,
                ended_at REAL,
                duration REAL,
                message_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active'
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                call_sid TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp REAL NOT NULL,
                metadata TEXT,
                FOREIGN KEY (call_sid) REFERENCES sessions(call_sid)
            );

            CREATE TABLE IF NOT EXISTS call_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                call_sid TEXT NOT NULL,
                event_type TEXT NOT NULL,
                data TEXT,
                timestamp REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_messages_call_sid ON messages(call_sid);
            CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp);
            CREATE INDEX IF NOT EXISTS idx_call_logs_call_sid ON call_logs(call_sid);
            CREATE INDEX IF NOT EXISTS idx_call_logs_timestamp ON call_logs(timestamp);
        """)
        logger.info(f"Base de données initialisée: {DB_PATH}")


@contextmanager
def get_connection():
    """Context manager pour les connexions SQLite."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class ConversationLogger:
    """Log structuré des conversations."""

    @staticmethod
    def log_event(call_sid: str, event_type: str, data: dict = None):
        """Enregistre un événement."""
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO call_logs (call_sid, event_type, data, timestamp) VALUES (?, ?, ?, ?)",
                (call_sid, event_type, json.dumps(data or {}), time.time())
            )

    @staticmethod
    def log_message(call_sid: str, role: str, content: str, metadata: dict = None):
        """Enregistre un message."""
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO messages (call_sid, role, content, timestamp, metadata) VALUES (?, ?, ?, ?, ?)",
                (call_sid, role, content, time.time(), json.dumps(metadata or {}))
            )

    @staticmethod
    def get_conversation(call_sid: str) -> List[Dict]:
        """Récupère toute une conversation."""
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT role, content, timestamp, metadata FROM messages WHERE call_sid = ? ORDER BY timestamp",
                (call_sid,)
            ).fetchall()
            return [dict(row) for row in rows]

    @staticmethod
    def get_recent_calls(limit: int = 50) -> List[Dict]:
        """Récupère les appels récents."""
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT s.*, 
                   (SELECT content FROM messages WHERE call_sid = s.call_sid AND role = 'user' ORDER BY timestamp DESC LIMIT 1) as last_message,
                   (SELECT content FROM messages WHERE call_sid = s.call_sid AND role = 'assistant' ORDER BY timestamp DESC LIMIT 1) as last_response
                   FROM sessions s ORDER BY s.started_at DESC LIMIT ?""",
                (limit,)
            ).fetchall()
            return [dict(row) for row in rows]

    @staticmethod
    def get_stats() -> Dict:
        """Statistiques globales."""
        with get_connection() as conn:
            total_calls = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            total_messages = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            avg_duration = conn.execute(
                "SELECT AVG(duration) FROM sessions WHERE duration IS NOT NULL"
            ).fetchone()[0] or 0
            return {
                "total_calls": total_calls,
                "total_messages": total_messages,
                "avg_duration_seconds": round(avg_duration, 1)
            }
