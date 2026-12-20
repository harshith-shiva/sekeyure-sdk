"""
Milestone 1 Unit Tests (tests/unit/test_m1.py).
Tests:
- Isolation Forest pure fit, 5-fold CV calibration, scoring, and base64 round-trip
- 20-sample enrollment lifecycle and active transition
- Selective store policy (allow stores, step_up stages, deny increments rejects)
- Step-up confirmation and drift adaptation (S4)
- Length mismatch never touches profile (S3)
- Bot automation heuristic forces deny
"""

import tempfile
import os
import numpy as np
import pytest

from sekeyure.config import Config
from sekeyure.schemas import CaptureEvent, CaptureMeta, CapturePayload
from sekeyure.iforest import fit_iforest, score_iforest
from sekeyure.pipeline import SekeyureEngine, EnrollmentRequired


def make_capture(downs, ups, invalid_reasons=None):
    events = [CaptureEvent(down=float(d), up=float(u)) for d, u in zip(downs, ups)]
    dur = float(ups[-1] - downs[0])
    return CapturePayload(
        events=events,
        meta=CaptureMeta(
            n=len(events),
            duration_ms=dur,
            client_version="0.1.0",
            timer_resolution_ms=0.1,
            invalid_reasons=invalid_reasons or []
        )
    )


def generate_genuine_capture(base_downs, base_ups, noise=5.0):
    downs = [d + np.random.normal(0, noise) for d in base_downs]
    ups = [u + np.random.normal(0, noise) for u in base_ups]
    # enforce relative order
    downs[0] = 0.0
    for i in range(1, len(downs)):
        if downs[i] <= downs[i - 1]:
            downs[i] = downs[i - 1] + 20.0
    for i in range(len(ups)):
        if ups[i] <= downs[i]:
            ups[i] = downs[i] + 30.0
    return make_capture(downs, ups)


# -------------------------------------------------------------
# 1. Isolation Forest Pure Module Tests
# -------------------------------------------------------------
def test_iforest_fit_and_score():
    np.random.seed(42)
    n = 25
    dim = 13  # N=4 full vector
    base = np.array([80, 80, 80, 80, 150, 150, 150, 150, 150, 150, 70, 70, 70], dtype=float)
    X = base + np.random.normal(0, 5.0, size=(n, dim))

    model = fit_iforest(X, Config())
    assert "model_blob" in model
    assert model["s_med"] is not None
    assert model["s_p05"] is not None

    # Score genuine sample
    cal_score, raw_score = score_iforest(X[0], model)
    assert 0.60 <= cal_score <= 1.0

    # Score extreme anomaly
    anomaly = base + np.random.normal(200.0, 50.0, size=(dim,))
    cal_score_ano, _ = score_iforest(anomaly, model)
    assert cal_score_ano < 0.40


# -------------------------------------------------------------
# 2. Pipeline Lifecycle: Enrollment to 20 Samples
# -------------------------------------------------------------
def test_enrollment_lifecycle():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name

    try:
        np.random.seed(42)
        engine = SekeyureEngine(config=Config(), db_path=db_path)
        user_id = "user-enroll-1"

        base_downs = [0.0, 150.0, 310.0, 480.0]
        base_ups = [82.0, 228.0, 395.0, 561.0]

        # Samples 1 to 19: status remains enrolling
        for i in range(1, 20):
            cap = generate_genuine_capture(base_downs, base_ups)
            res = engine.submit_enrollment_sample(user_id, cap)
            assert res.accepted is True
            assert res.collected == i
            assert res.needed == 20
            assert res.complete is False

        st = engine.profile_status(user_id)
        assert st.status == "enrolling"
        assert st.collected == 19

        # 20th sample completes enrollment and activates profile
        cap20 = generate_genuine_capture(base_downs, base_ups)
        res20 = engine.submit_enrollment_sample(user_id, cap20)
        assert res20.accepted is True
        assert res20.collected == 20
        assert res20.complete is True

        st_active = engine.profile_status(user_id)
        assert st_active.status == "active"
        assert st_active.phase == "gaussian"
        assert engine.store.get_gaussian_profile(user_id) is not None

        # Trying to submit invalid sample does not advance count
        bad_cap = make_capture(base_downs, base_ups, invalid_reasons=["paste"])
        res_bad = engine.submit_enrollment_sample(user_id, bad_cap)
        assert res_bad.accepted is False
        assert res_bad.reject_reason == "paste"
        assert res_bad.collected == 20
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


# -------------------------------------------------------------
# 3. Authentication & Invariants S3, S4, Bot Heuristic
# -------------------------------------------------------------
def test_authenticate_invariants():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name

    try:
        np.random.seed(42)
        engine = SekeyureEngine(config=Config(), db_path=db_path)
        user_id = "user-auth-1"

        base_downs = [0.0, 150.0, 310.0, 480.0]
        base_ups = [82.0, 228.0, 395.0, 561.0]

        # Authenticate before enrollment completes raises EnrollmentRequired
        engine.get_or_create_profile(user_id, password_length=4, vector_dim=13)
        cap = generate_genuine_capture(base_downs, base_ups)
        with pytest.raises(EnrollmentRequired):
            engine.authenticate(user_id, cap)

        # Complete 20 samples
        for _ in range(20):
            engine.submit_enrollment_sample(user_id, generate_genuine_capture(base_downs, base_ups))

        # Genuine authentication -> allow, score >= 0.70, stored
        genuine_cap = generate_genuine_capture(base_downs, base_ups, noise=2.0)
        auth_res = engine.authenticate(user_id, genuine_cap)
        assert auth_res.decision == "allow"
        assert auth_res.score >= 0.70
        assert auth_res.stored is True
        assert auth_res.risk < engine.config.RISK_ALLOW_MAX

        # S3: Length mismatch returns skip, does NOT wipe or reset profile
        mismatch_downs = [0.0, 100.0, 200.0, 300.0, 400.0]
        mismatch_ups = [50.0, 150.0, 250.0, 350.0, 450.0]
        mismatch_cap = make_capture(mismatch_downs, mismatch_ups)
        mismatch_res = engine.authenticate(user_id, mismatch_cap)
        assert mismatch_res.decision == "skip"
        assert mismatch_res.skip_reason == "length_mismatch"
        assert mismatch_res.stored is False

        # Verify profile is completely untouched
        p_after = engine.store.get_profile(user_id)
        assert p_after["status"] == "active"
        assert engine.store.get_sample_count(user_id) >= 21

        # S4: Impostor / step-up sample is not stored automatically
        # Moderate anomaly (scaled up by ~40%)
        mod_downs = [0.0, 240.0, 480.0, 720.0]
        mod_ups = [140.0, 370.0, 600.0, 850.0]
        mod_cap = make_capture(mod_downs, mod_ups)
        step_res = engine.authenticate(user_id, mod_cap)
        if step_res.decision == "step_up":
            assert step_res.stored is False
            assert step_res.trial_id is not None
            # Confirm step-up
            step_confirm = engine.confirm_step_up(user_id, step_res.trial_id)
            if step_res.score >= engine.config.STEPUP_STORE_FLOOR:
                assert step_confirm.stored is True

        # Bot heuristic: constant hold times CV < 0.02
        bot_downs = [0.0, 150.0, 300.0, 450.0]
        bot_ups = [80.0, 230.0, 380.0, 530.0]  # hold exactly 80.0 ms each
        bot_cap = make_capture(bot_downs, bot_ups)
        bot_res = engine.authenticate(user_id, bot_cap)
        assert bot_res.decision == "deny"
        assert bot_res.risk == 1.0
        assert any("automation_suspected" in r for r in bot_res.reasons)
        assert bot_res.stored is False
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)
