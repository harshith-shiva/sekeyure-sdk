"""
One-time codes for the second step (demo_app/otp.py).

deliver() only writes to the server log. Replace it with your email or SMS
provider before real users depend on it.
"""

import hashlib
import logging
import secrets
import time
from typing import Any, Dict, Optional

from demo_app.demo_store import DemoStore

CODE_TTL_SEC = 300
MAX_TRIES = 5
logger = logging.getLogger("sekeyure.demo")


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def deliver(user: Dict[str, Any], code: str):
    logger.warning(f"One-time code for {user['username']}: {code}")


def issue_code(store: DemoStore, user: Dict[str, Any], trial_id: str) -> str:
    code = f"{secrets.randbelow(1_000_000):06d}"
    with store.get_connection() as conn:
        conn.execute("DELETE FROM otp_codes WHERE expires_at <= ?", (time.time(),))
        conn.execute("INSERT OR REPLACE INTO otp_codes VALUES (?, ?, ?, ?, 0)",
                     (trial_id, user["id"], _hash(code), time.time() + CODE_TTL_SEC))
    deliver(user, code)
    return code


def verify_code(store: DemoStore, user_id: str, trial_id: str, code: str) -> Optional[str]:
    """Returns None on success (the code is then used up), otherwise an error key."""
    with store.get_connection() as conn:
        row = conn.execute("SELECT * FROM otp_codes WHERE trial_id = ? AND user_id = ?",
                           (trial_id, user_id)).fetchone()
        if not row or row["expires_at"] <= time.time() or row["tries"] >= MAX_TRIES:
            return "code_expired"
        if not secrets.compare_digest(row["code_hash"], _hash(code)):
            conn.execute("UPDATE otp_codes SET tries = tries + 1 WHERE trial_id = ?", (trial_id,))
            return "invalid_stepup_code"
        conn.execute("DELETE FROM otp_codes WHERE trial_id = ?", (trial_id,))
    return None
