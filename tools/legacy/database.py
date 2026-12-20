
import sqlite3
import json
import time
import base64
import io
import joblib
import numpy as np


DB_PATH = "sekeyure.db"


# ============================================================
# CONNECTION
# ============================================================

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def init_db():

    conn = get_connection()

    # --------------------------------------------------------
    # USERS
    # Stores user/account/profile metadata
    # --------------------------------------------------------

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id              TEXT PRIMARY KEY,
            password_length      INTEGER NOT NULL,
            status               TEXT DEFAULT 'enrolling',
            enrolled_at          REAL,
            last_login           REAL,
            consecutive_rejects  INTEGER DEFAULT 0
        )
    """)

    # --------------------------------------------------------
    # SAMPLES
    # Stores every feature vector captured for the user.
    #
    # trusted:
    #   1 = safe to use for model/profile training
    #   0 = do not use for training
    # --------------------------------------------------------

    conn.execute("""
        CREATE TABLE IF NOT EXISTS samples (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT NOT NULL,
            vector      TEXT NOT NULL,
            timestamp   REAL NOT NULL,
            trusted     INTEGER DEFAULT 0,

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE
        )
    """)

    # --------------------------------------------------------
    # GAUSSIAN PROFILES
    #
    # Stores the user's:
    #   mean vector μ
    #   covariance matrix Σ
    #
    # Used by Mahalanobis distance.
    # --------------------------------------------------------

    conn.execute("""
        CREATE TABLE IF NOT EXISTS gaussian_profiles (
            user_id        TEXT PRIMARY KEY,
            mean_vector    TEXT NOT NULL,
            covariance     TEXT NOT NULL,
            sample_count   INTEGER NOT NULL,
            version        INTEGER DEFAULT 1,
            updated_at     REAL NOT NULL,

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE
        )
    """)

    # --------------------------------------------------------
    # MODELS
    #
    # Stores trained machine-learning models.
    #
    # model_type examples:
    #   isolation_forest
    #   one_class_svm
    # --------------------------------------------------------

    conn.execute("""
        CREATE TABLE IF NOT EXISTS models (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id         TEXT NOT NULL,
            model_type      TEXT NOT NULL,
            model_blob      TEXT NOT NULL,
            sample_count    INTEGER NOT NULL,
            model_version   INTEGER DEFAULT 1,
            trained_at      REAL NOT NULL,

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE
        )
    """)

    # --------------------------------------------------------
    # AUTHENTICATION RESULTS
    #
    # Stores the output of the three detectors and the final
    # ensemble decision.
    # --------------------------------------------------------

    conn.execute("""
        CREATE TABLE IF NOT EXISTS authentication_results (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,

            sample_id             INTEGER NOT NULL,

            mahalanobis_score     REAL,
            iforest_score         REAL,
            ocsvm_score           REAL,

            ensemble_score        REAL,
            decision              TEXT,

            timestamp             REAL NOT NULL,

            FOREIGN KEY (sample_id)
                REFERENCES samples(id)
                ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()


# ============================================================
# USER OPERATIONS
# ============================================================

def create_user(user_id: str, password_length: int):

    conn = get_connection()

    now = time.time()

    conn.execute("""
        INSERT INTO users (
            user_id,
            password_length,
            status,
            enrolled_at,
            last_login
        )
        VALUES (?, ?, 'enrolling', ?, ?)
    """, (
        user_id,
        password_length,
        now,
        now
    ))

    conn.commit()
    conn.close()


def user_exists(user_id: str) -> bool:

    conn = get_connection()

    row = conn.execute("""
        SELECT user_id
        FROM users
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    conn.close()

    return row is not None


def get_user(user_id: str):

    conn = get_connection()

    row = conn.execute("""
        SELECT *
        FROM users
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    conn.close()

    return dict(row) if row else None


def update_last_login(user_id: str):

    conn = get_connection()

    conn.execute("""
        UPDATE users
        SET last_login = ?
        WHERE user_id = ?
    """, (
        time.time(),
        user_id
    ))

    conn.commit()
    conn.close()


def update_status(user_id: str, status: str):

    conn = get_connection()

    conn.execute("""
        UPDATE users
        SET status = ?
        WHERE user_id = ?
    """, (
        status,
        user_id
    ))

    conn.commit()
    conn.close()


# ============================================================
# SAMPLE OPERATIONS
# ============================================================

def store_sample(
    user_id: str,
    vector: np.ndarray,
    trusted: bool = False
):
    """
    Store one feature vector.

    Returns:
        sample_id of the inserted sample.
    """

    conn = get_connection()

    now = time.time()

    cursor = conn.execute("""
        INSERT INTO samples (
            user_id,
            vector,
            timestamp,
            trusted
        )
        VALUES (?, ?, ?, ?)
    """, (
        user_id,
        json.dumps(vector.tolist()),
        now,
        int(trusted)
    ))

    sample_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return sample_id


def mark_sample_trusted(sample_id: int):

    conn = get_connection()

    conn.execute("""
        UPDATE samples
        SET trusted = 1
        WHERE id = ?
    """, (sample_id,))

    conn.commit()
    conn.close()


def get_sample_count(user_id: str) -> int:

    conn = get_connection()

    row = conn.execute("""
        SELECT COUNT(*) AS count
        FROM samples
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    conn.close()

    return row["count"] if row else 0


def get_trusted_sample_count(user_id: str) -> int:

    conn = get_connection()

    row = conn.execute("""
        SELECT COUNT(*) AS count
        FROM samples
        WHERE user_id = ?
        AND trusted = 1
    """, (user_id,)).fetchone()

    conn.close()

    return row["count"] if row else 0


def load_all_vectors(user_id: str):

    conn = get_connection()

    rows = conn.execute("""
        SELECT vector
        FROM samples
        WHERE user_id = ?
        ORDER BY timestamp ASC
    """, (user_id,)).fetchall()

    conn.close()

    if not rows:
        return None

    return np.array([
        json.loads(row["vector"])
        for row in rows
    ])


def load_trusted_vectors(user_id: str):

    conn = get_connection()

    rows = conn.execute("""
        SELECT vector
        FROM samples
        WHERE user_id = ?
        AND trusted = 1
        ORDER BY timestamp ASC
    """, (user_id,)).fetchall()

    conn.close()

    if not rows:
        return None

    return np.array([
        json.loads(row["vector"])
        for row in rows
    ])


# ============================================================
# GAUSSIAN PROFILE OPERATIONS
# ============================================================

def save_gaussian_profile(
    user_id: str,
    mean_vector: np.ndarray,
    covariance: np.ndarray,
    sample_count: int
):
    """
    Save or update the Gaussian profile.

    Stores:
        μ = mean vector
        Σ = covariance matrix
    """

    conn = get_connection()

    now = time.time()

    existing = conn.execute("""
        SELECT version
        FROM gaussian_profiles
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    if existing:
        version = existing["version"] + 1

        conn.execute("""
            UPDATE gaussian_profiles
            SET mean_vector = ?,
                covariance = ?,
                sample_count = ?,
                version = ?,
                updated_at = ?
            WHERE user_id = ?
        """, (
            json.dumps(mean_vector.tolist()),
            json.dumps(covariance.tolist()),
            sample_count,
            version,
            now,
            user_id
        ))

    else:
        conn.execute("""
            INSERT INTO gaussian_profiles (
                user_id,
                mean_vector,
                covariance,
                sample_count,
                version,
                updated_at
            )
            VALUES (?, ?, ?, ?, 1, ?)
        """, (
            user_id,
            json.dumps(mean_vector.tolist()),
            json.dumps(covariance.tolist()),
            sample_count,
            now
        ))

    conn.commit()
    conn.close()


def load_gaussian_profile(user_id: str):

    conn = get_connection()

    row = conn.execute("""
        SELECT mean_vector,
               covariance,
               sample_count,
               version
        FROM gaussian_profiles
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    conn.close()

    if row is None:
        return None

    return {
        "mean_vector": np.array(
            json.loads(row["mean_vector"])
        ),

        "covariance": np.array(
            json.loads(row["covariance"])
        ),

        "sample_count": row["sample_count"],
        "version": row["version"]
    }


# ============================================================
# MACHINE LEARNING MODEL OPERATIONS
# ============================================================

def save_model(
    user_id: str,
    model,
    sample_count: int
):
    """
    Save a trained sklearn model.
    """

    conn = get_connection()

    now = time.time()

    # Serialize sklearn model
    buffer = io.BytesIO()

    joblib.dump(model, buffer)

    model_bytes = buffer.getvalue()

    model_blob = {
        "type": "isolation_forest",
        "model": base64.b64encode(model_bytes).decode("utf-8")
    }

    model_type = model_blob["type"]

    row = conn.execute("""
        SELECT MAX(model_version) AS version
        FROM models
        WHERE user_id = ?
        AND model_type = ?
    """, (
        user_id,
        model_type
    )).fetchone()

    current_version = row["version"] if row["version"] else 0
    new_version = current_version + 1

    conn.execute("""
        INSERT INTO models (
            user_id,
            model_type,
            model_blob,
            sample_count,
            model_version,
            trained_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        model_type,
        json.dumps(model_blob),
        sample_count,
        new_version,
        now
    ))

    conn.commit()
    conn.close()


def load_model(
    user_id: str,
    model_type: str
):
    """
    Load the latest version of a trained model.
    """

    conn = get_connection()

    row = conn.execute("""
        SELECT model_blob,
               model_version,
               sample_count,
               trained_at
        FROM models
        WHERE user_id = ?
        AND model_type = ?
        ORDER BY model_version DESC
        LIMIT 1
    """, (
        user_id,
        model_type
    )).fetchone()

    conn.close()

    if row is None:
        return None

    model_data = json.loads(row["model_blob"])

    model_bytes = base64.b64decode(
        model_data["model"]
    )

    model = joblib.load(
        io.BytesIO(model_bytes)
    )

    return {
        "model": model,
        "_version": row["model_version"],
        "_sample_count": row["sample_count"],
        "_trained_at": row["trained_at"]
    }

def model_exists(
    user_id: str,
    model_type: str
) -> bool:

    conn = get_connection()

    row = conn.execute("""
        SELECT id
        FROM models
        WHERE user_id = ?
        AND model_type = ?
        LIMIT 1
    """, (
        user_id,
        model_type
    )).fetchone()

    conn.close()

    return row is not None


# ============================================================
# AUTHENTICATION RESULT OPERATIONS
# ============================================================

def store_authentication_result(
    sample_id: int,
    mahalanobis_score: float | None,
    iforest_score: float | None,
    ocsvm_score: float | None,
    ensemble_score: float,
    decision: str
):

    conn = get_connection()

    conn.execute("""
        INSERT INTO authentication_results (
            sample_id,
            mahalanobis_score,
            iforest_score,
            ocsvm_score,
            ensemble_score,
            decision,
            timestamp
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        sample_id,
        mahalanobis_score,
        iforest_score,
        ocsvm_score,
        ensemble_score,
        decision,
        time.time()
    ))

    conn.commit()
    conn.close()


# ============================================================
# REJECT COUNTER
# ============================================================

def get_consecutive_rejects(user_id: str) -> int:

    conn = get_connection()

    row = conn.execute("""
        SELECT consecutive_rejects
        FROM users
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    conn.close()

    return row["consecutive_rejects"] if row else 0


def increment_consecutive_rejects(user_id: str):

    conn = get_connection()

    conn.execute("""
        UPDATE users
        SET consecutive_rejects =
            consecutive_rejects + 1
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()


def reset_consecutive_rejects(user_id: str):

    conn = get_connection()

    conn.execute("""
        UPDATE users
        SET consecutive_rejects = 0
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()


# ============================================================
# PHASE / LIFECYCLE
# ============================================================

def get_phase(trusted_count: int) -> str:

    if trusted_count < 8:
        return "enrolling"

    elif trusted_count < 30:
        return "gaussian"

    else:
        return "ensemble"


if __name__ == "__main__":
    init_db()
    print("Database initialized.")