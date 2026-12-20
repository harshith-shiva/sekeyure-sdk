"""
SQLite persistence layer for the Sekeyure SDK (sekeyure/store.py).

Implements WAL mode, connection context management, BEGIN IMMEDIATE for
write transactions, automatic schema migration from legacy databases,
and indexing.
"""

from typing import List, Optional, Dict, Any
import sqlite3
import json
import time
import os
from contextlib import contextmanager


class SekeyureStore:

    def __init__(self, db_path: str = "sekeyure.db"):
        self.db_path = db_path
        self.init_db()

    @contextmanager
    def get_connection(self, immediate: bool = False):
        conn = sqlite3.connect(
            self.db_path,
            timeout=30.0,
            isolation_level="IMMEDIATE" if immediate else "DEFERRED",
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self):
        """Initializes tables and performs schema migrations if upgrading legacy tables."""
        with self.get_connection(immediate=True) as conn:
            # 1. Profiles (users)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id             TEXT PRIMARY KEY,
                    password_length     INTEGER NOT NULL,
                    vector_dim          INTEGER,
                    status              TEXT DEFAULT 'enrolling',
                    created_at          REAL,
                    enrolled_at         REAL,
                    last_login          REAL,
                    consecutive_rejects INTEGER DEFAULT 0
                )
            """)

            # 2. Samples
            conn.execute("""
                CREATE TABLE IF NOT EXISTS samples (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id     TEXT NOT NULL,
                    vector      TEXT NOT NULL,
                    tempo       REAL,
                    source      TEXT DEFAULT 'enroll',
                    ts          REAL NOT NULL,
                    trusted     INTEGER DEFAULT 1,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
            """)

            # 3. Gaussian Profiles
            conn.execute("""
                CREATE TABLE IF NOT EXISTS gaussian_profiles (
                    user_id        TEXT PRIMARY KEY,
                    mean_vector    TEXT NOT NULL,
                    covariance     TEXT NOT NULL,
                    sample_count   INTEGER NOT NULL,
                    version        INTEGER DEFAULT 1,
                    updated_at     REAL NOT NULL,
                    d_med          REAL,
                    d_p95          REAL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
            """)

            # 4. Models (versioned)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS models (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id         TEXT NOT NULL,
                    model_type      TEXT NOT NULL,
                    model_blob      TEXT NOT NULL,
                    sample_count    INTEGER NOT NULL,
                    model_version   INTEGER DEFAULT 1,
                    trained_at      REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
            """)

            # 5. Pending Samples (for step-up flow)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pending_samples (
                    trial_id    TEXT PRIMARY KEY,
                    user_id     TEXT NOT NULL,
                    vector      TEXT NOT NULL,
                    tempo       REAL NOT NULL,
                    score       REAL NOT NULL,
                    created_at  REAL NOT NULL,
                    expires_at  REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
            """)

            # 6. Score History (evolved from authentication_results)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS authentication_results (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    sample_id      INTEGER,
                    user_id        TEXT NOT NULL,
                    phase          TEXT,
                    score          REAL,
                    risk           REAL,
                    decision       TEXT,
                    stored         INTEGER DEFAULT 0,
                    tempo          REAL,
                    outlier_count  INTEGER DEFAULT 0,
                    signals        TEXT,
                    ts             REAL NOT NULL,
                    FOREIGN KEY (sample_id) REFERENCES samples(id) ON DELETE SET NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
            """)

            # 7. Analytics State
            conn.execute("""
                CREATE TABLE IF NOT EXISTS analytics_state (
                    user_id    TEXT PRIMARY KEY,
                    state      TEXT NOT NULL,
                    updated_at REAL NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id  TEXT PRIMARY KEY,
                    settings TEXT NOT NULL
                )
            """)

            # Migrations for existing columns must run BEFORE creating indices
            self._run_migrations(conn)

            # 8. Indexes (created after migrations ensure all columns exist)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_samples_user_ts ON samples(user_id, ts)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_models_user_type ON models(user_id, model_type, trained_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_auth_results_user_ts ON authentication_results(user_id, ts)")
    def _run_migrations(self, conn: sqlite3.Connection):
        """Safely alters existing legacy tables if columns are missing."""
        def add_column_if_missing(table: str, col_def: str):
            col_name = col_def.split()[0]
            cursor = conn.execute(f"PRAGMA table_info({table})")
            existing = [row["name"] for row in cursor.fetchall()]
            if col_name not in existing:
                try:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_def}")
                except Exception:
                    pass

        add_column_if_missing("users", "vector_dim INTEGER")
        add_column_if_missing("users", "created_at REAL")
        add_column_if_missing("users", "consecutive_rejects INTEGER DEFAULT 0")

        add_column_if_missing("samples", "tempo REAL")
        add_column_if_missing("samples", "source TEXT DEFAULT 'enroll'")
        add_column_if_missing("samples", "ts REAL")

        # In legacy samples table timestamp was named 'timestamp'
        cursor = conn.execute("PRAGMA table_info(samples)")
        cols = [r["name"] for r in cursor.fetchall()]
        if "ts" in cols and "timestamp" in cols:
            conn.execute("UPDATE samples SET ts = timestamp WHERE ts IS NULL")

        add_column_if_missing("gaussian_profiles", "d_med REAL")
        add_column_if_missing("gaussian_profiles", "d_p95 REAL")

        add_column_if_missing("authentication_results", "user_id TEXT")
        add_column_if_missing("authentication_results", "phase TEXT")
        add_column_if_missing("authentication_results", "score REAL")
        add_column_if_missing("authentication_results", "risk REAL")
        add_column_if_missing("authentication_results", "decision TEXT")
        add_column_if_missing("authentication_results", "stored INTEGER DEFAULT 0")
        add_column_if_missing("authentication_results", "tempo REAL")
        add_column_if_missing("authentication_results", "outlier_count INTEGER DEFAULT 0")
        add_column_if_missing("authentication_results", "signals TEXT")
        add_column_if_missing("authentication_results", "ts REAL")

    # ================= User Profile Operations =================

    def create_profile(self, user_id: str, password_length: int, vector_dim: int) -> Dict[str, Any]:
        now = time.time()
        with self.get_connection(immediate=True) as conn:
            conn.execute("""
                INSERT INTO users (user_id, password_length, vector_dim, status, created_at, consecutive_rejects)
                VALUES (?, ?, ?, 'enrolling', ?, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    password_length = excluded.password_length,
                    vector_dim = excluded.vector_dim
            """, (user_id, password_length, vector_dim, now))
        return self.get_profile(user_id)

    def get_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            if not row:
                return None
            return dict(row)

    def update_profile_status(self, user_id: str, status: str, enrolled_at: Optional[float] = None):
        with self.get_connection(immediate=True) as conn:
            if enrolled_at is not None:
                conn.execute("UPDATE users SET status = ?, enrolled_at = ? WHERE user_id = ?", (status, enrolled_at, user_id))
            else:
                conn.execute("UPDATE users SET status = ? WHERE user_id = ?", (status, user_id))

    def update_last_login(self, user_id: str, ts: Optional[float] = None):
        now = ts if ts is not None else time.time()
        with self.get_connection(immediate=True) as conn:
            conn.execute("UPDATE users SET last_login = ? WHERE user_id = ?", (now, user_id))

    def increment_consecutive_rejects(self, user_id: str) -> int:
        with self.get_connection(immediate=True) as conn:
            conn.execute("UPDATE users SET consecutive_rejects = consecutive_rejects + 1 WHERE user_id = ?", (user_id,))
            row = conn.execute("SELECT consecutive_rejects FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return int(row["consecutive_rejects"]) if row else 0

    def reset_consecutive_rejects(self, user_id: str):
        with self.get_connection(immediate=True) as conn:
            conn.execute("UPDATE users SET consecutive_rejects = 0 WHERE user_id = ?", (user_id,))

    def get_consecutive_rejects(self, user_id: str) -> int:
        with self.get_connection() as conn:
            row = conn.execute("SELECT consecutive_rejects FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return int(row["consecutive_rejects"]) if row else 0

    # ================= Samples Operations =================

    def store_sample(
        self,
        user_id: str,
        vector: List[float],
        tempo: float,
        source: str = "enroll",
        ts: Optional[float] = None,
        trusted: int = 1,
    ) -> int:
        now = ts if ts is not None else time.time()
        vector_str = json.dumps(vector)
        with self.get_connection(immediate=True) as conn:
            cur = conn.execute("""
                INSERT INTO samples (user_id, vector, tempo, source, ts, trusted)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (user_id, vector_str, float(tempo), source, now, trusted))
            return cur.lastrowid

    def get_trusted_samples(self, user_id: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM samples WHERE user_id = ? AND trusted = 1 ORDER BY ts ASC"
        params: List[Any] = [user_id]
        if limit is not None:
            query = f"SELECT * FROM (SELECT * FROM samples WHERE user_id = ? AND trusted = 1 ORDER BY ts DESC LIMIT ?) ORDER BY ts ASC"
            params = [user_id, limit]

        with self.get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            results = []
            for r in rows:
                d = dict(r)
                d["vector"] = json.loads(d["vector"])
                results.append(d)
            return results

    def get_sample_count(self, user_id: str, trusted_only: bool = True) -> int:
        query = "SELECT COUNT(*) as cnt FROM samples WHERE user_id = ?"
        params: List[Any] = [user_id]
        if trusted_only:
            query += " AND trusted = 1"
        with self.get_connection() as conn:
            row = conn.execute(query, params).fetchone()
            return int(row["cnt"]) if row else 0

    # ================= Gaussian Profile Operations =================

    def save_gaussian_profile(self, user_id: str, profile_dict: Dict[str, Any], sample_count: int):
        now = profile_dict.get("trained_at", time.time())
        mean_str = json.dumps(profile_dict.get("mean", []))
        # Store full profile payload in covariance column for completeness
        cov_str = json.dumps(profile_dict)
        d_med = float(profile_dict.get("d_med", 0.0))
        d_p95 = float(profile_dict.get("d_p95", 0.0))

        with self.get_connection(immediate=True) as conn:
            conn.execute("""
                INSERT INTO gaussian_profiles (user_id, mean_vector, covariance, sample_count, updated_at, d_med, d_p95)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    mean_vector = excluded.mean_vector,
                    covariance = excluded.covariance,
                    sample_count = excluded.sample_count,
                    version = gaussian_profiles.version + 1,
                    updated_at = excluded.updated_at,
                    d_med = excluded.d_med,
                    d_p95 = excluded.d_p95
            """, (user_id, mean_str, cov_str, sample_count, now, d_med, d_p95))

    def get_gaussian_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM gaussian_profiles WHERE user_id = ?", (user_id,)).fetchone()
            if not row:
                return None
            try:
                profile_dict = json.loads(row["covariance"])
                if isinstance(profile_dict, dict) and "precision" in profile_dict:
                    return profile_dict
            except Exception:
                pass
            return {
                "mean": json.loads(row["mean_vector"]),
                "d_med": row["d_med"],
                "d_p95": row["d_p95"],
                "sample_count": row["sample_count"],
            }

    # ================= ML Model Operations =================

    def save_model(
        self,
        user_id: str,
        model_type: str,
        model_blob: str,
        sample_count: int,
        trained_at: Optional[float] = None,
    ):
        now = trained_at if trained_at is not None else time.time()
        with self.get_connection(immediate=True) as conn:
            # Check latest version
            last = conn.execute(
                "SELECT MAX(model_version) as max_v FROM models WHERE user_id = ? AND model_type = ?",
                (user_id, model_type),
            ).fetchone()
            version = (last["max_v"] or 0) + 1

            conn.execute("""
                INSERT INTO models (user_id, model_type, model_blob, sample_count, model_version, trained_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (user_id, model_type, model_blob, sample_count, version, now))

            # Prune to newest 3 versions
            conn.execute("""
                DELETE FROM models
                WHERE user_id = ? AND model_type = ?
                AND id NOT IN (
                    SELECT id FROM models
                    WHERE user_id = ? AND model_type = ?
                    ORDER BY trained_at DESC, id DESC
                    LIMIT 3
                )
            """, (user_id, model_type, user_id, model_type))

    def get_latest_model(self, user_id: str, model_type: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("""
                SELECT * FROM models
                WHERE user_id = ? AND model_type = ?
                ORDER BY trained_at DESC, id DESC
                LIMIT 1
            """, (user_id, model_type)).fetchone()
            if not row:
                return None
            return dict(row)

    # ================= Pending Samples (Step-up) =================

    def save_pending_sample(
        self,
        trial_id: str,
        user_id: str,
        vector: List[float],
        tempo: float,
        score: float,
        ttl_sec: float = 300.0,
    ):
        now = time.time()
        expires_at = now + ttl_sec
        vector_str = json.dumps(vector)
        with self.get_connection(immediate=True) as conn:
            conn.execute("""
                INSERT INTO pending_samples (trial_id, user_id, vector, tempo, score, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(trial_id) DO UPDATE SET
                    vector = excluded.vector,
                    tempo = excluded.tempo,
                    score = excluded.score,
                    created_at = excluded.created_at,
                    expires_at = excluded.expires_at
            """, (trial_id, user_id, vector_str, float(tempo), float(score), now, expires_at))

    def get_pending_sample(self, trial_id: str) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self.get_connection() as conn:
            row = conn.execute("""
                SELECT * FROM pending_samples
                WHERE trial_id = ? AND expires_at > ?
            """, (trial_id, now)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["vector"] = json.loads(d["vector"])
            return d

    def delete_pending_sample(self, trial_id: str) -> bool:
        with self.get_connection(immediate=True) as conn:
            cur = conn.execute("DELETE FROM pending_samples WHERE trial_id = ?", (trial_id,))
            return cur.rowcount > 0

    def cleanup_expired_pending_samples(self):
        now = time.time()
        with self.get_connection(immediate=True) as conn:
            conn.execute("DELETE FROM pending_samples WHERE expires_at <= ?", (now,))

    # ================= Score History =================

    def append_score_history(
        self,
        user_id: str,
        phase: str,
        score: Optional[float],
        risk: Optional[float],
        decision: str,
        stored: bool,
        tempo: Optional[float],
        outlier_count: int,
        signals: Optional[Dict[str, Any]],
        sample_id: Optional[int] = None,
        ts: Optional[float] = None,
    ) -> int:
        now = ts if ts is not None else time.time()
        signals_str = json.dumps(signals) if signals else None
        with self.get_connection(immediate=True) as conn:
            cur = conn.execute("""
                INSERT INTO authentication_results
                (sample_id, user_id, phase, score, risk, decision, stored, tempo, outlier_count, signals, ts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                sample_id,
                user_id,
                phase,
                float(score) if score is not None else None,
                float(risk) if risk is not None else None,
                decision,
                1 if stored else 0,
                float(tempo) if tempo is not None else None,
                outlier_count,
                signals_str,
                now,
            ))
            return cur.lastrowid

    def get_score_history(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM (
                    SELECT * FROM authentication_results
                    WHERE user_id = ?
                    ORDER BY ts DESC LIMIT ?
                ) ORDER BY ts ASC
            """, (user_id, limit)).fetchall()
            results = []
            for r in rows:
                d = dict(r)
                if d.get("signals"):
                    try:
                        d["signals"] = json.loads(d["signals"])
                    except Exception:
                        pass
                results.append(d)
            return results

    def mark_attempt_confirmed(self, user_id: str, attempt_id: int, note: str, stored: bool):
        with self.get_connection(immediate=True) as conn:
            row = conn.execute(
                "SELECT signals FROM authentication_results WHERE id = ? AND user_id = ?",
                (attempt_id, user_id),
            ).fetchone()
            if not row:
                return
            data = json.loads(row["signals"] or "{}")
            data.update({"stored": stored, "store_note": note, "confirmed": True, "trial_id": None})
            conn.execute(
                "UPDATE authentication_results SET stored = ?, signals = ? WHERE id = ?",
                (1 if stored else 0, json.dumps(data), attempt_id),
            )

    # ================= Per-user settings =================

    def get_settings(self, user_id: str) -> Dict[str, Any]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT settings FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
            return json.loads(row["settings"]) if row else {}

    def save_settings(self, user_id: str, settings: Dict[str, Any]):
        with self.get_connection(immediate=True) as conn:
            conn.execute(
                "INSERT INTO user_settings (user_id, settings) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET settings = excluded.settings",
                (user_id, json.dumps(settings)),
            )

    # ================= Analytics State =================

    def save_analytics_state(self, user_id: str, state_dict: Dict[str, Any]):
        now = time.time()
        state_str = json.dumps(state_dict)
        with self.get_connection(immediate=True) as conn:
            conn.execute("""
                INSERT INTO analytics_state (user_id, state, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    state = excluded.state,
                    updated_at = excluded.updated_at
            """, (user_id, state_str, now))

    def get_analytics_state(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM analytics_state WHERE user_id = ?", (user_id,)).fetchone()
            if not row:
                return None
            try:
                return json.loads(row["state"])
            except Exception:
                return None

    # ================= Profile Reset (S3) =================

    def reset_profile(self, user_id: str):
        """
        The only way a profile is wiped (Security Invariant S3).
        Wipes all associated data and resets profile status to 'enrolling'.
        """
        with self.get_connection(immediate=True) as conn:
            conn.execute("DELETE FROM samples WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM gaussian_profiles WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM models WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM pending_samples WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM authentication_results WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM analytics_state WHERE user_id = ?", (user_id,))
            conn.execute("""
                UPDATE users
                SET status = 'enrolling',
                    enrolled_at = NULL,
                    consecutive_rejects = 0
                WHERE user_id = ?
            """, (user_id,))
