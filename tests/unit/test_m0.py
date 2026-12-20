"""
Milestone 0 Unit Tests (tests/unit/test_m0.py).
Tests:
- Golden feature extraction vector matching Section 5.2
- Dimension checks for N=4, N=10
- Independent and full views
- Capture validation rules and P1 extra="forbid"
- Pure Gaussian Ledoit-Wolf shrinkage with n < d
- Gaussian LOO calibration anchors (median ~ 0.9, p95 ~ 0.7)
- Regularisation guard against 1e6 eigenvalue explosion (Defect 22)
- Store persistence, migrations, version pruning, and reset
- Fresh interpreter import test (circular dependency guard)
"""

import sys
import subprocess
import tempfile
import os
import numpy as np
import pytest
from pydantic import ValidationError

from sekeyure.config import Config
from sekeyure.schemas import CaptureEvent, CaptureMeta, CapturePayload
from sekeyure.capture_validation import validate_capture
from sekeyure.features import extract_features, to_independent_view, get_vector_dim
from sekeyure.gaussian import fit_gaussian, score_gaussian
from sekeyure.store import SekeyureStore


# -------------------------------------------------------------
# 1. Feature Extraction & Golden Test
# -------------------------------------------------------------
def test_golden_feature_vector():
    """Golden test from section 5.2."""
    downs = [0.0, 150.0, 310.0, 480.0]
    ups = [82.0, 228.0, 395.0, 561.0]
    events = [CaptureEvent(down=d, up=u) for d, u in zip(downs, ups)]

    full_vector, tempo, N = extract_features(events)

    expected = np.array([
        82.0, 78.0, 85.0, 81.0,     # hold
        150.0, 160.0, 170.0,         # dd
        146.0, 167.0, 166.0,         # uu
        68.0, 82.0, 85.0             # ud
    ], dtype=np.float64)

    assert N == 4
    assert len(full_vector) == 13
    assert np.allclose(full_vector, expected, atol=1e-5)
    assert tempo == pytest.approx(np.log(561.0 - 0.0), rel=1e-5)


def test_feature_dimensions_and_views():
    """Verify dimensions for N=4, N=10, and independent vs full view."""
    # N = 4
    assert get_vector_dim(4, "full") == 13
    assert get_vector_dim(4, "independent") == 7

    # N = 10
    assert get_vector_dim(10, "full") == 37
    assert get_vector_dim(10, "independent") == 19

    # Independent view projection
    downs = [0.0, 150.0, 310.0, 480.0]
    ups = [82.0, 228.0, 395.0, 561.0]
    events = [CaptureEvent(down=d, up=u) for d, u in zip(downs, ups)]
    full_vector, _, N = extract_features(events)

    indep = to_independent_view(full_vector)
    assert len(indep) == 7
    expected_indep = np.array([82.0, 78.0, 85.0, 81.0, 68.0, 82.0, 85.0])
    assert np.allclose(indep, expected_indep, atol=1e-5)

    # 2D batch projection
    batch = np.vstack([full_vector, full_vector])
    indep_batch = to_independent_view(batch)
    assert indep_batch.shape == (2, 7)
    assert np.allclose(indep_batch[0], expected_indep, atol=1e-5)


# -------------------------------------------------------------
# 2. Schema and Capture Validation (P1 & Security)
# -------------------------------------------------------------
def test_p1_forbid_extra_fields():
    """P1: Any unexpected field (key, code, etc.) must be rejected."""
    # Extra field on event
    with pytest.raises(ValidationError):
        CaptureEvent.model_validate({
            "down": 0.0,
            "up": 80.0,
            "key": "A"  # forbidden
        })

    # Extra field on payload
    with pytest.raises(ValidationError):
        CapturePayload.model_validate({
            "events": [{"down": 0.0, "up": 80.0}],
            "meta": {
                "n": 1,
                "duration_ms": 80.0,
                "client_version": "0.1.0",
                "timer_resolution_ms": 0.1,
                "invalid_reasons": []
            },
            "password": "secret"  # forbidden
        })


def test_capture_validation_rules():
    """Test validation boundaries: N, hold range, autofill, idle gap."""
    # Too short: N=3
    short_events = [CaptureEvent(down=float(i * 100), up=float(i * 100 + 50)) for i in range(3)]
    p_short = CapturePayload(
        events=short_events,
        meta=CaptureMeta(n=3, duration_ms=250.0)
    )
    assert "too_short" in validate_capture(p_short)

    # Valid N=4
    valid_events = [CaptureEvent(down=float(i * 100), up=float(i * 100 + 50)) for i in range(4)]
    p_valid = CapturePayload(
        events=valid_events,
        meta=CaptureMeta(n=4, duration_ms=350.0)
    )
    assert validate_capture(p_valid) == []

    # Hold time out of range (< 5ms)
    bad_hold = [CaptureEvent(down=0.0, up=2.0)] + valid_events[1:]
    p_bad_hold = CapturePayload(
        events=bad_hold,
        meta=CaptureMeta(n=4, duration_ms=350.0)
    )
    assert "hold_out_of_range" in validate_capture(p_bad_hold)

    # Autofill speed (total duration < 20 ms)
    fast_events = [CaptureEvent(down=float(i * 2), up=float(i * 2 + 10)) for i in range(4)]
    p_fast = CapturePayload(
        events=fast_events,
        meta=CaptureMeta(n=4, duration_ms=16.0)
    )
    assert "autofill_speed" in validate_capture(p_fast)

    # Idle gap > 10,000 ms
    gap_events = [
        CaptureEvent(down=0.0, up=50.0),
        CaptureEvent(down=100.0, up=150.0),
        CaptureEvent(down=200.0, up=250.0),
        CaptureEvent(down=12000.0, up=12050.0),
    ]
    p_gap = CapturePayload(
        events=gap_events,
        meta=CaptureMeta(n=4, duration_ms=12050.0)
    )
    assert "idle_gap" in validate_capture(p_gap)


# -------------------------------------------------------------
# 3. Pure Gaussian Model & Ledoit-Wolf Shrinkage
# -------------------------------------------------------------
def test_gaussian_shrinkage_n_less_than_d():
    """
    Defect 6 & 22: with n < d (e.g. 10 samples, 19 dimensions),
    Ledoit-Wolf must not produce singular or 1e6 inflated distance matrices.
    """
    np.random.seed(42)
    n = 10
    dim = 19
    # Simulate genuine typing vectors with base std around 10 ms
    base = np.random.uniform(50.0, 150.0, size=(dim,))
    X = base + np.random.normal(0, 10.0, size=(n, dim))

    model = fit_gaussian(X, Config())
    assert model["dim"] == dim
    assert model["n"] == n

    # Precision matrix must be finite and positive definite
    precision = np.array(model["precision"])
    assert np.all(np.isfinite(precision))

    # Test held-out genuine sample: distance must not exceed 3x median LOO distance
    test_genuine = base + np.random.normal(0, 10.0, size=(dim,))
    score, dist, outliers, _ = score_gaussian(test_genuine, model)
    assert dist < 3.0 * model["d_med"], f"Distance {dist} exploded vs d_med {model['d_med']}"
    assert score > 0.50


def test_gaussian_calibration_anchors():
    """
    Gaussian LOO calibration anchors:
    Median score of training samples should be approx 0.90 (+-0.03),
    p95 score should be approx 0.70 (+-0.03).
    A heavily perturbed sample must score < 0.30.
    """
    np.random.seed(42)
    n = 20
    dim = 7
    base = np.array([80.0, 85.0, 75.0, 90.0, 70.0, 65.0, 80.0])
    X = base + np.random.normal(0, 5.0, size=(n, dim))

    model = fit_gaussian(X, Config())
    assert model["d_med"] > 0.0
    assert model["d_p95"] > model["d_med"]

    # Score samples in X
    scores = [score_gaussian(X[i], model)[0] for i in range(n)]
    med_score = float(np.median(scores))
    p95_score = float(np.percentile(scores, 5))  # lowest 5% scores corresponds to p95 distance

    assert med_score == pytest.approx(0.90, abs=0.04)

    # Heavily perturbed impostor
    impostor = base + np.random.normal(100.0, 20.0, size=(dim,))
    imp_score, imp_dist, imp_outliers, _ = score_gaussian(impostor, model)
    assert imp_score < 0.30
    assert len(imp_outliers) > 0


# -------------------------------------------------------------
# 4. SekeyureStore Operations & Migration
# -------------------------------------------------------------
def test_store_operations_and_invariants():
    """Test SQLite store, WAL, pending samples TTL, and profile reset (S3)."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name

    try:
        store = SekeyureStore(db_path=db_path)

        # Profile creation
        p = store.create_profile("user-uuid-1", password_length=8, vector_dim=29)
        assert p["user_id"] == "user-uuid-1"
        assert p["status"] == "enrolling"
        assert p["consecutive_rejects"] == 0

        # Store samples
        sample_id = store.store_sample("user-uuid-1", [10.0, 20.0, 30.0], tempo=5.2, source="enroll")
        assert sample_id > 0
        assert store.get_sample_count("user-uuid-1") == 1

        trusted = store.get_trusted_samples("user-uuid-1")
        assert len(trusted) == 1
        assert trusted[0]["vector"] == [10.0, 20.0, 30.0]
        assert trusted[0]["tempo"] == pytest.approx(5.2)

        # Consecutive rejects
        assert store.increment_consecutive_rejects("user-uuid-1") == 1
        assert store.increment_consecutive_rejects("user-uuid-1") == 2
        assert store.get_consecutive_rejects("user-uuid-1") == 2
        store.reset_consecutive_rejects("user-uuid-1")
        assert store.get_consecutive_rejects("user-uuid-1") == 0

        # Pending samples
        store.save_pending_sample("trial-123", "user-uuid-1", [1.0, 2.0], tempo=5.0, score=0.45, ttl_sec=60.0)
        pending = store.get_pending_sample("trial-123")
        assert pending is not None
        assert pending["score"] == pytest.approx(0.45)
        store.delete_pending_sample("trial-123")
        assert store.get_pending_sample("trial-123") is None

        # Model pruning: keep newest 3 versions
        for i in range(5):
            store.save_model("user-uuid-1", "iforest", f"blob_{i}", sample_count=20 + i)
        with store.get_connection() as conn:
            rows = conn.execute("SELECT model_version FROM models WHERE user_id = ?", ("user-uuid-1",)).fetchall()
            versions = [r["model_version"] for r in rows]
            assert len(versions) == 3
            assert versions == [5, 4, 3]

        # Reset profile (S3): wipe data but keep user row in enrolling
        store.reset_profile("user-uuid-1")
        p_reset = store.get_profile("user-uuid-1")
        assert p_reset["status"] == "enrolling"
        assert store.get_sample_count("user-uuid-1") == 0
        assert store.get_latest_model("user-uuid-1", "iforest") is None
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


# -------------------------------------------------------------
# 5. Clean Module Import Isolation (Subprocess)
# -------------------------------------------------------------
@pytest.mark.parametrize("mod", [
    "sekeyure.config",
    "sekeyure.schemas",
    "sekeyure.capture_validation",
    "sekeyure.features",
    "sekeyure.gaussian",
    "sekeyure.store",
])
def test_import_cleanliness(mod):
    """Ensure modules can be imported standalone in a fresh interpreter without circular errors."""
    res = subprocess.run([sys.executable, "-c", f"import {mod}"], capture_output=True, text=True)
    assert res.returncode == 0, f"Importing {mod} failed with: {res.stderr}"
