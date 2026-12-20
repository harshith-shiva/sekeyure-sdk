"""
Demo database layer (demo_app/demo_store.py).

Stores demo application user accounts (UUID, username, bcrypt password hash).
Completely separate from the SDK behavioural store.
"""

from typing import Optional, Dict, Any
import sqlite3
import uuid
import time
from contextlib import contextmanager


class DemoStore:

    def __init__(self, db_path: str = "demo.db"):
        self.db_path = db_path
        self.init_db()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self):
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id             TEXT PRIMARY KEY,
                    username       TEXT UNIQUE NOT NULL,
                    password_hash  TEXT NOT NULL,
                    created_at     REAL NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS otp_codes (
                    trial_id   TEXT PRIMARY KEY,
                    user_id    TEXT NOT NULL,
                    code_hash  TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    tries      INTEGER NOT NULL
                )
            """)

    def create_user(self, username: str, password_hash: str) -> str:
        user_id = str(uuid.uuid4())
        now = time.time()
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO users (id, username, password_hash, created_at)
                VALUES (?, ?, ?, ?)
            """, (user_id, username.strip().lower(), password_hash, now))
        return user_id

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username.strip().lower(),)
            ).fetchone()
            if not row:
                return None
            return dict(row)

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if not row:
                return None
            return dict(row)

    def delete_user(self, user_id: str) -> bool:
        with self.get_connection() as conn:
            cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            return cur.rowcount > 0
