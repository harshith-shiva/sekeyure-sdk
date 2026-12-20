"""
Authentication utilities: bcrypt password hashing and JWT sessions (demo_app/auth.py).
"""

from typing import Optional, Dict, Any
import time
import os
import secrets
from pathlib import Path
import bcrypt
import jwt

def _load_secret() -> str:
    """Uses SEKEYURE_JWT_SECRET, or a random secret kept in the data directory."""
    env = os.environ.get("SEKEYURE_JWT_SECRET")
    if env:
        if len(env) < 32:
            raise RuntimeError("SEKEYURE_JWT_SECRET must be at least 32 characters")
        return env
    path = Path(os.environ.get("SEKEYURE_DATA_DIR", ".")) / ".jwt_secret"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text().strip()


JWT_SECRET = _load_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_SECONDS = 30 * 60  # 30 minutes


def hash_password(password: str) -> str:
    """Hashes a password with bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plain password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, username: str, scope: str = "full") -> str:
    """Creates a signed 30-minute JWT token."""
    now = time.time()
    payload = {
        "sub": user_id,
        "username": username,
        "scope": scope,
        "iat": int(now),
        "exp": int(now + JWT_EXPIRY_SECONDS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Decodes and validates a JWT token."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None
