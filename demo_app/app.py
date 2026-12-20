"""
FastAPI application (demo_app/app.py). Serves the API and, when built, the frontend.

Invariants:
- P1-P5: privacy bounds, extra="forbid"
- S1: SDK called only after password verification
- S2: internal UUID passed as user_id, never the username
- S5: SDK exception fails open to password-only
- A step_up or deny result gets a restricted "telemetry" session: it can read its
  own dashboard but is not signed in.
"""

import json
import logging
import os
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from sekeyure import EnrollmentRequired, SekeyureEngine
from sekeyure.schemas import CapturePayload
from demo_app.auth import create_access_token, hash_password, verify_password
from demo_app.demo_store import DemoStore
from demo_app.deps import demo_mode, dev_mode, get_current_user, get_demo_store, get_engine, get_full_user
from demo_app.otp import issue_code, verify_code


class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_obj = {"level": record.levelname, "message": record.getMessage(), "time": record.created}
        if hasattr(record, "sekeyure_meta"):
            log_obj["sekeyure"] = record.sekeyure_meta
        return json.dumps(log_obj)


logger = logging.getLogger("sekeyure.demo")
handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger.addHandler(handler)
logger.setLevel(logging.INFO)

app = FastAPI(title="Sekeyure", version="0.2.0")

origins = os.environ.get("SEKEYURE_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Capture problems the user can fix by typing the password again
RETYPE_MESSAGES = {
    "paste": "Pasted passwords can’t be checked. Type it key by key.",
    "drop": "Dropped text can’t be checked. Type it key by key.",
    "autofill": "Autofill was used. Clear the box and type the password yourself.",
    "autofill_speed": "That was too fast to be typing. Type the password yourself.",
    "edit_keys": "Backspace or arrow keys were used. Type it again in one go.",
    "incomplete_pairs": "A key press was cut off. Type it again.",
    "idle_gap": "There was a long pause. Type it again in one go.",
    "hold_out_of_range": "A key was held unusually long or briefly. Type it again.",
    "unordered_events": "The timing data arrived out of order. Type it again.",
    "invalid_durations": "The timing data was invalid. Type it again.",
    "length_mismatch": "The number of keys didn’t match your password. Type it again without corrections.",
    "too_short": "Too few key presses were captured. Type it again.",
    "too_long": "Too many key presses were captured. Type it again.",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(Strict):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=64)


class CredentialsRequest(Strict):
    username: str
    password: str


class CaptureRequest(CredentialsRequest):
    capture: CapturePayload


class StepUpVerifyRequest(Strict):
    challenge_id: str
    code: str


class AttemptRequest(Strict):
    trial_id: str


class SettingsRequest(Strict):
    changes: Dict[str, Any]


def check_password(demo_store: DemoStore, username: str, password: str) -> Dict[str, Any]:
    user = demo_store.get_user_by_username(username)
    if not user or not verify_password(password, user["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="invalid_credentials")
    return user


def session_for(user: Dict[str, Any], scope: str = "full") -> str:
    return create_access_token(user["id"], user["username"], scope)


def confirm_mode(engine: SekeyureEngine, user_id: str) -> str:
    # One-click confirmation would defeat the second factor, so it needs demo mode
    return engine.config_for(user_id).CONFIRM_MODE if demo_mode() else "otp"


def new_challenge(demo_store: DemoStore, user: Dict[str, Any], trial_id: str) -> Dict[str, Any]:
    code = issue_code(demo_store, user, trial_id)
    out = {"challenge_id": f"{user['id']}:{trial_id}"}
    if demo_mode():
        out["demo_code"] = code
    return out


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest, engine: SekeyureEngine = Depends(get_engine),
             demo_store: DemoStore = Depends(get_demo_store)):
    if len(req.username.strip()) < 3:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Username needs at least 3 characters")
    if len(req.password.encode("utf-8")) > 72:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Password is too long")
    if demo_store.get_user_by_username(req.username):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Username already registered")
    user_id = demo_store.create_user(req.username, hash_password(req.password))
    engine.get_or_create_profile(user_id=user_id, password_length=len(req.password),
                                 vector_dim=4 * len(req.password) - 3)
    logger.info("User registered", extra={"sekeyure_meta": {"event": "register", "user_id": user_id}})
    return {"needed": engine.config.ENROLL_SAMPLES, "collected": 0}


@app.post("/api/enroll/status")
def enroll_status(req: CredentialsRequest, engine: SekeyureEngine = Depends(get_engine),
                  demo_store: DemoStore = Depends(get_demo_store)):
    user = check_password(demo_store, req.username, req.password)
    res = engine.profile_status(user["id"])
    return {"collected": res.collected, "needed": res.needed, "complete": res.collected >= res.needed}


@app.post("/api/enroll/sample")
def enroll_sample(req: CaptureRequest, engine: SekeyureEngine = Depends(get_engine),
                  demo_store: DemoStore = Depends(get_demo_store)):
    user = check_password(demo_store, req.username, req.password)
    # Once enrolled, the password alone must not be able to add training samples
    if engine.profile_status(user["id"]).status == "active":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="already_enrolled")
    res = engine.submit_enrollment_sample(user["id"], req.capture)
    logger.info("Enrollment sample processed", extra={"sekeyure_meta": {
        "event": "enroll_sample", "user_id": user["id"], "accepted": res.accepted,
        "collected": res.collected, "complete": res.complete}})
    return res.model_dump()


@app.post("/api/login")
def login(req: CaptureRequest, engine: SekeyureEngine = Depends(get_engine),
          demo_store: DemoStore = Depends(get_demo_store)):
    user = check_password(demo_store, req.username, req.password)  # S1
    try:
        res = engine.authenticate(user["id"], req.capture)
    except EnrollmentRequired as e:
        return {"status": "enrollment_required", "collected": e.collected, "needed": e.needed}
    except Exception as exc:  # S5: fail open
        logger.error(f"SDK exception during authentication: {exc}",
                     extra={"sekeyure_meta": {"event": "auth_sdk_error", "user_id": user["id"]}})
        return {"status": "ok", "decision": "skip", "token": session_for(user), "skip_reason": "sdk_error"}

    logger.info("Authentication evaluated", extra={"sekeyure_meta": {
        "event": "authenticate", "user_id": user["id"], "decision": res.decision,
        "phase": res.phase, "risk": res.risk, "score": res.score}})

    mode = confirm_mode(engine, user["id"])
    if res.decision == "skip":
        if res.skip_reason in RETYPE_MESSAGES:
            return {"status": "retype", "message": RETYPE_MESSAGES[res.skip_reason],
                    "skip_reason": res.skip_reason}
        # Touch screens and coarse timers cannot be measured: require the second step
        return {"status": "step_up_required", "decision": "step_up", "confirm_mode": "otp",
                "token": session_for(user, "telemetry"),
                "reasons": ["Typing rhythm can’t be measured on this device"],
                **new_challenge(demo_store, user, uuid.uuid4().hex)}

    out = {"decision": res.decision, "risk": res.risk, "phase": res.phase, "signals": res.signals,
           "reasons": res.reasons, "confirm_mode": mode, "trial_id": res.trial_id, "stored": res.stored}
    if res.decision == "allow":
        out.update(status="ok", token=session_for(user))
    elif res.decision == "step_up":
        out.update(status="step_up_required", token=session_for(user, "telemetry"))
        if mode == "otp":
            out.update(new_challenge(demo_store, user, res.trial_id))
    else:
        out.update(status="denied", token=session_for(user, "telemetry"))
    return out


@app.post("/api/step-up/verify")
def verify_step_up(req: StepUpVerifyRequest, engine: SekeyureEngine = Depends(get_engine),
                   demo_store: DemoStore = Depends(get_demo_store)):
    if ":" not in req.challenge_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="invalid_challenge_format")
    user_id, trial_id = req.challenge_id.split(":", 1)
    user = demo_store.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="invalid_credentials")
    problem = verify_code(demo_store, user_id, trial_id, req.code.strip())
    if problem:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=problem)
    res = engine.confirm_step_up(user_id, trial_id)
    logger.info("Step-up confirmed", extra={"sekeyure_meta": {
        "event": "step_up_confirm", "user_id": user_id, "stored": res.stored}})
    return {"status": "ok", "token": session_for(user), "stored": res.stored}


@app.post("/api/attempts/request-code")
def request_code(req: AttemptRequest, user=Depends(get_current_user),
                 engine: SekeyureEngine = Depends(get_engine),
                 demo_store: DemoStore = Depends(get_demo_store)):
    pending = engine.store.get_pending_sample(req.trial_id)
    if not pending or pending["user_id"] != user["id"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="This attempt has expired or was already used")
    row = next((a for a in engine.get_insights(user["id"], attempts=50)["attempts"]
                if a.get("trial_id") == req.trial_id), None)
    # A denied attempt stays denied in one-time-code mode, as it would in a real app
    if user["scope"] != "full" and (not row or row["decision"] == "deny"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="A denied attempt can’t be confirmed with a code")
    return new_challenge(demo_store, user, req.trial_id)


@app.post("/api/attempts/confirm")
def confirm_attempt(req: AttemptRequest, user=Depends(get_current_user),
                    engine: SekeyureEngine = Depends(get_engine)):
    if confirm_mode(engine, user["id"]) != "click":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="One-click confirmation is turned off")
    pending = engine.store.get_pending_sample(req.trial_id)
    if not pending or pending["user_id"] != user["id"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="This attempt has expired or was already used")
    res = engine.confirm_step_up(user["id"], req.trial_id, enforce_floor=False)
    return {"status": "ok", "token": session_for(user), "stored": res.stored}


def can_tune(user: Dict[str, Any]) -> bool:
    return demo_mode()


@app.get("/api/me/insights")
def me_insights(user=Depends(get_current_user), engine: SekeyureEngine = Depends(get_engine)):
    data = engine.get_insights(user["id"])
    hide = user["scope"] != "full" and not demo_mode()
    if hide:  # your per-key baseline would be a typing guide for an impostor
        for attempt in data["attempts"]:
            attempt["features"] = []
    data["access"] = {"scope": user["scope"], "can_tune": can_tune(user), "details_hidden": hide,
                      "confirm_mode": confirm_mode(engine, user["id"]), "dev_tools": dev_mode(engine)}
    return data


@app.put("/api/me/settings")
def update_settings(req: SettingsRequest, user=Depends(get_current_user),
                    engine: SekeyureEngine = Depends(get_engine)):
    if not can_tune(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Settings are locked on this server")
    try:
        engine.update_settings(user["id"], req.changes)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    return {"status": "ok"}


@app.post("/api/dev/reset-profile")
def dev_reset_profile(user=Depends(get_full_user), engine: SekeyureEngine = Depends(get_engine)):
    if not dev_mode(engine):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Dev endpoints disabled in production")
    engine.reset_profile(user["id"])
    return {"status": "ok", "message": "Profile reset. Enroll again to rebuild it."}


@app.delete("/api/dev/user")
def dev_delete_user(user=Depends(get_full_user), engine: SekeyureEngine = Depends(get_engine),
                    demo_store: DemoStore = Depends(get_demo_store)):
    if not dev_mode(engine):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Dev endpoints disabled in production")
    engine.reset_profile(user["id"])
    with engine.store.get_connection(immediate=True) as conn:
        conn.execute("DELETE FROM user_settings WHERE user_id = ?", (user["id"],))
        conn.execute("DELETE FROM users WHERE user_id = ?", (user["id"],))
    demo_store.delete_user(user["id"])
    return {"status": "ok"}


# Built frontend (single-container deployment)
DIST = Path(os.environ.get("SEKEYURE_STATIC_DIR", Path(__file__).resolve().parent.parent / "frontend" / "dist"))
if (DIST / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(status.HTTP_404_NOT_FOUND)
        return FileResponse(DIST / "index.html")
