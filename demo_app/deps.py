"""
FastAPI dependency injection (demo_app/deps.py).
"""

from typing import Optional, Dict, Any
import os
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from sekeyure import SekeyureEngine, Config
from demo_app.demo_store import DemoStore
from demo_app.auth import decode_access_token

security = HTTPBearer(auto_error=False)

# Singletons
_engine: Optional[SekeyureEngine] = None
_demo_store: Optional[DemoStore] = None


def get_engine() -> SekeyureEngine:
    global _engine
    if _engine is None:
        db_path = os.environ.get("SEKEYURE_DB_PATH") or _data_path("sekeyure.db")
        cfg = Config()
        if os.environ.get("SEKEYURE_DEV") in ("1", "true", "True"):
            cfg.DEV_MODE = True
        _engine = SekeyureEngine(config=cfg, db_path=db_path)
    return _engine


def get_demo_store() -> DemoStore:
    global _demo_store
    if _demo_store is None:
        demo_db_path = os.environ.get("SEKEYURE_DEMO_DB_PATH") or _data_path("demo.db")
        _demo_store = DemoStore(db_path=demo_db_path)
    return _demo_store


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def demo_mode() -> bool:
    """Demo mode: users may tune thresholds, use one-click confirm and see one-time codes."""
    return _flag("SEKEYURE_DEMO_MODE") or _flag("SEKEYURE_DEV")


def dev_mode(engine: SekeyureEngine) -> bool:
    return _flag("SEKEYURE_DEV") or engine.config.DEV_MODE


def _data_path(name: str) -> str:
    folder = os.environ.get("SEKEYURE_DATA_DIR", ".")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    demo_store: DemoStore = Depends(get_demo_store),
) -> Dict[str, Any]:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = demo_store.get_user_by_id(payload["sub"])
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {**user, "scope": payload.get("scope", "full")}


def get_full_user(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user["scope"] != "full":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sign in fully to do this")
    return user
