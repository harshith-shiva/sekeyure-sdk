"""
API and Invariant Integration Tests (tests/api/test_api.py).
Tests:
- Full flow: Register -> 20 enrollment samples -> Login allow -> Insights
- Wrong password -> 401 invalid_credentials, zero SDK rows added (S1)
- User ID is UUID, not raw username (S2)
- Extra field in capture payload -> 422 (P1)
- DB-wide privacy audit for passwords or character data (P3)
- Restricted sessions, settings, confirmation modes, enrollment lock
- Fail-open fallback on SDK exception (S5)
- Step-up OTP verification flow
- Dev reset profile
"""

import os
import sys
import tempfile
import sqlite3
import numpy as np
import pytest
from fastapi.testclient import TestClient

# Ensure repo root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from demo_app.app import app
from demo_app.deps import get_engine, get_demo_store
from sekeyure import SekeyureEngine, Config
from demo_app.demo_store import DemoStore
from tests.simulate import SyntheticUser


@pytest.fixture
def client_and_stores():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf_sdk:
        sdk_db = tf_sdk.name
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf_demo:
        demo_db = tf_demo.name

    os.environ["SEKEYURE_DEV"] = "1"

    config = Config(DEV_MODE=True)
    engine = SekeyureEngine(config=config, db_path=sdk_db)
    demo_store = DemoStore(db_path=demo_db)

    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_demo_store] = lambda: demo_store

    with TestClient(app) as client:
        yield client, engine, demo_store, sdk_db, demo_db

    app.dependency_overrides.clear()
    for p in [sdk_db, demo_db]:
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass


def test_full_registration_enrollment_login_flow(client_and_stores):
    client, engine, demo_store, sdk_db, demo_db = client_and_stores

    sim_user = SyntheticUser(user_id="sim-alice", password_length=8, seed=42)
    username = "alice_test"
    password = "password"  # 8 characters, matching password_length=8

    # 1. Register
    reg_res = client.post("/api/register", json={"username": username, "password": password})
    assert reg_res.status_code == 201
    assert reg_res.json() == {"needed": 20, "collected": 0}

    # Duplicate registration -> 409
    dup_res = client.post("/api/register", json={"username": username, "password": password})
    assert dup_res.status_code == 409

    # 2. Login before enrollment -> enrollment_required
    early_cap = sim_user.generate_capture(login_index=0).model_dump()
    login_early = client.post("/api/login", json={
        "username": username, "password": password, "capture": early_cap
    })
    assert login_early.status_code == 200
    assert login_early.json()["status"] == "enrollment_required"
    assert login_early.json()["collected"] == 0

    # 3. Enroll 20 samples
    for i in range(20):
        rng_i = np.random.RandomState(100 + i)
        cap = sim_user.generate_capture(login_index=i, noise_level=0.03, rng=rng_i).model_dump()
        enroll_res = client.post("/api/enroll/sample", json={
            "username": username, "password": password, "capture": cap
        })
        assert enroll_res.status_code == 200
        data = enroll_res.json()
        assert data["accepted"] is True
        assert data["collected"] == i + 1

    assert data["complete"] is True

    # 4. Authenticate post-enrollment
    rng_auth = np.random.RandomState(200)
    auth_cap = sim_user.generate_capture(login_index=20, noise_level=0.02, rng=rng_auth).model_dump()
    login_res = client.post("/api/login", json={
        "username": username, "password": password, "capture": auth_cap
    })
    assert login_res.status_code == 200
    login_data = login_res.json()
    if login_data["status"] == "step_up_required":
        challenge_id = login_data["challenge_id"]
        # Verify step-up with demo OTP code 123456
        verify_res = client.post("/api/step-up/verify", json={
            "challenge_id": challenge_id,
            "code": login_data["demo_code"],
        })
        assert verify_res.status_code == 200
        verify_data = verify_res.json()
        assert verify_data["status"] == "ok"
        token = verify_data["token"]
    else:
        assert login_data["status"] == "ok"
        assert login_data["decision"] == "allow"
        token = login_data["token"]
    assert token is not None

    # 5. Access insights with token
    insights_res = client.get("/api/me/insights", headers={"Authorization": f"Bearer {token}"})
    assert insights_res.status_code == 200
    insights = insights_res.json()
    assert insights["status"] == "active"
    assert insights["phase"] == "gaussian"
    assert len(insights["history"]) >= 1


def test_invariants_s1_and_s2(client_and_stores):
    """
    S1: Wrong password -> 401 invalid_credentials, SDK untouched, nothing stored.
    S2: Internal UUID passed as user_id to SDK, never username.
    """
    client, engine, demo_store, sdk_db, demo_db = client_and_stores

    sim_user = SyntheticUser(user_id="sim-bob", password_length=8, seed=43)
    username = "bob_test"
    password = "correct_password"

    client.post("/api/register", json={"username": username, "password": password})
    user_record = demo_store.get_user_by_username(username)
    assert user_record is not None
    user_uuid = user_record["id"]

    # S2: Verify user_uuid is a valid UUID, not username
    assert user_uuid != username
    assert len(user_uuid) >= 32

    # Check SDK table row count before
    with sqlite3.connect(sdk_db) as conn:
        before_samples = conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
        before_results = conn.execute("SELECT COUNT(*) FROM authentication_results").fetchone()[0]

    # Submit with WRONG password
    cap = sim_user.generate_capture(login_index=0).model_dump()
    res = client.post("/api/login", json={
        "username": username, "password": "wrong_password!", "capture": cap
    })
    assert res.status_code == 401
    assert res.json()["detail"] == "invalid_credentials"

    # S1: SDK untouched
    with sqlite3.connect(sdk_db) as conn:
        after_samples = conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
        after_results = conn.execute("SELECT COUNT(*) FROM authentication_results").fetchone()[0]

    assert after_samples == before_samples
    assert after_results == before_results


def test_invariants_p1_and_p3(client_and_stores):
    """
    P1: Extra forbidden fields (e.g. key, code) return 422.
    P3: DB scan verifies no passwords or key identities exist in capture/SDK tables.
    """
    client, engine, demo_store, sdk_db, demo_db = client_and_stores
    username = "charlie_test"
    password = "charlie_password"

    client.post("/api/register", json={"username": username, "password": password})

    # P1: Extra field 'key' inside event
    bad_payload = {
        "username": username,
        "password": password,
        "capture": {
            "events": [{"down": 0.0, "up": 80.0, "key": "c"}],
            "meta": {"n": 1, "duration_ms": 80.0, "client_version": "0.1.0", "timer_resolution_ms": 0.1, "invalid_reasons": []}
        }
    }
    res = client.post("/api/login", json=bad_payload)
    assert res.status_code == 422

    # P3: DB audit: ensure plain password never appears in SDK database
    with sqlite3.connect(sdk_db) as conn:
        cursor = conn.cursor()
        for table in ["users", "samples", "gaussian_profiles", "models", "authentication_results", "pending_samples"]:
            rows = cursor.execute(f"SELECT * FROM {table}").fetchall()
            for row in rows:
                row_str = str(row).lower()
                assert password.lower() not in row_str, f"Password leaked into SDK table {table}!"
                assert "key" not in row_str or "key_time" in row_str or "foreign key" in row_str


def test_invariant_s5_sdk_exception_failopen(client_and_stores, monkeypatch):
    """
    S5: On any SDK exception, login fails open to password-only (decision: skip).
    """
    client, engine, demo_store, sdk_db, demo_db = client_and_stores
    username = "dave_test"
    password = "dave_password"

    client.post("/api/register", json={"username": username, "password": password})

    # Monkeypatch authenticate to raise an unexpected runtime error
    def broken_authenticate(*args, **kwargs):
        raise RuntimeError("Simulated internal SDK computation crash")

    monkeypatch.setattr(engine, "authenticate", broken_authenticate)

    sim_user = SyntheticUser(user_id="sim-dave", password_length=8)
    cap = sim_user.generate_capture().model_dump()

    res = client.post("/api/login", json={
        "username": username, "password": password, "capture": cap
    })
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["decision"] == "skip"
    assert data["skip_reason"] == "sdk_error"
    assert data["token"] is not None


def _enrolled(client, name="frank_test", password="password"):
    sim = SyntheticUser(user_id=name, password_length=len(password), seed=7)
    client.post("/api/register", json={"username": name, "password": password})

    def body(i, user=sim, noise=0.03):
        cap = user.generate_capture(login_index=i, noise_level=noise, rng=np.random.RandomState(i)).model_dump()
        return {"username": name, "password": password, "capture": cap}

    for i in range(20):
        assert client.post("/api/enroll/sample", json=body(i)).status_code == 200
    return sim, body


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_denied_login_gets_read_only_dashboard(client_and_stores, monkeypatch):
    client, engine, *_ = client_and_stores
    _, body = _enrolled(client)
    assert client.post("/api/enroll/sample", json=body(30)).status_code == 409

    stranger = SyntheticUser(user_id="x", password_length=8, seed=999)
    denied = client.post("/api/login", json=body(40, stranger)).json()
    assert denied["status"] == "denied"
    head = _auth(denied["token"])
    data = client.get("/api/me/insights", headers=head).json()
    assert data["access"]["scope"] == "telemetry"
    assert data["attempts"][0]["features"] and data["attempts"][0]["risk"]["contributions"]
    assert client.post("/api/dev/reset-profile", headers=head).status_code == 403
    # one-time-code mode: a deny cannot be confirmed either way
    trial = {"trial_id": denied["trial_id"]}
    assert client.post("/api/attempts/confirm", headers=head, json=trial).status_code == 403
    assert client.post("/api/attempts/request-code", headers=head, json=trial).status_code == 403

    # production mode: settings locked and per-key baseline hidden
    monkeypatch.delenv("SEKEYURE_DEV")
    monkeypatch.delenv("SEKEYURE_DEMO_MODE", raising=False)
    assert client.put("/api/me/settings", headers=head, json={"changes": {}}).status_code == 403
    assert client.get("/api/me/insights", headers=head).json()["attempts"][0]["features"] == []


def test_click_confirm_and_combined_phase(client_and_stores):
    client, engine, *_ = client_and_stores
    _, body = _enrolled(client)
    first = client.post("/api/login", json=body(50)).json()
    head = _auth(first["token"])
    bad = client.put("/api/me/settings", headers=head, json={"changes": {"RISK_ALLOW_MAX": 0.7}})
    assert bad.status_code == 422
    ok = client.put("/api/me/settings", headers=head,
                    json={"changes": {"CONFIRM_MODE": "click", "IFOREST_MIN_SAMPLES": 21}})
    assert ok.status_code == 200

    stranger = SyntheticUser(user_id="x", password_length=8, seed=999)
    denied = client.post("/api/login", json=body(60, stranger)).json()
    before = client.get("/api/me/insights", headers=_auth(denied["token"])).json()["collected"]
    trial = {"trial_id": denied["trial_id"]}
    done = client.post("/api/attempts/confirm", headers=_auth(denied["token"]), json=trial)
    assert done.status_code == 200 and done.json()["stored"] is True
    assert client.post("/api/attempts/confirm", headers=head, json=trial).status_code == 404
    assert client.get("/api/me/insights", headers=head).json()["collected"] == before + 1

    client.post("/api/login", json=body(61))
    latest = client.get("/api/me/insights", headers=head).json()["attempts"][0]
    assert latest["phase"] == "iforest"
    expected = 0.65 * latest["iforest"]["score"] + 0.35 * latest["gaussian"]["score"]
    assert latest["combined"]["score"] == pytest.approx(expected)


def test_bad_capture_asks_to_retype_without_a_session(client_and_stores):
    client, *_ = client_and_stores
    _, body = _enrolled(client)
    payload = body(70)
    payload["capture"]["meta"]["invalid_reasons"] = ["paste"]
    res = client.post("/api/login", json=payload).json()
    assert res["status"] == "retype" and "token" not in res
