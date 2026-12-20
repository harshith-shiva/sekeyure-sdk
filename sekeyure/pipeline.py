"""
Sekeyure Engine and Pipeline Orchestrator (sekeyure/pipeline.py).

Implements the public SDK interface:
- submit_enrollment_sample()
- authenticate()
- confirm_step_up()
- get_insights()
- reset_profile()
- profile_status()
"""

from typing import Optional, Dict, Any, List
import copy
import json
import math
import time
import uuid
import numpy as np

from sekeyure.config import Config
from sekeyure.schemas import (
    CapturePayload,
    EnrollResult,
    AuthResult,
    StepUpResult,
    ProfileStatusResult,
    ScoreHistoryItem,
    ChartInsights,
    TempoInsights,
    TempoForecast,
    ThresholdsInsights,
    InsightsResult,
)
from sekeyure.settings import validate_settings, describe_settings
from sekeyure.capture_validation import validate_capture
from sekeyure.features import extract_features, to_independent_view, get_vector_dim
from sekeyure.gaussian import fit_gaussian, score_gaussian, calibrate_gaussian
from sekeyure.iforest import fit_iforest, score_iforest, explain_iforest, calibrate_iforest
from sekeyure.store import SekeyureStore
from sekeyure.training import TrainingDispatcher, InlineDispatcher
from sekeyure.risk_engine import evaluate_risk, detect_bot, combine_scores
from sekeyure.analytics.ewma import EWMADriftTracker, EWMAControlChart
from sekeyure.analytics.ar_model import fit_ar_model, score_ar_sample


class EnrollmentRequired(Exception):
    """Raised when an enrolling user attempts to authenticate."""
    def __init__(self, collected: int, needed: int):
        self.collected = collected
        self.needed = needed
        super().__init__(f"Enrollment incomplete: {collected}/{needed} samples collected")


class SekeyureEngine:

    def __init__(
        self,
        config: Optional[Config] = None,
        db_path: str = "sekeyure.db",
        dispatcher: Optional[TrainingDispatcher] = None,
    ):
        self.config = config or Config()
        self.store = SekeyureStore(db_path=db_path)
        self.dispatcher = dispatcher or InlineDispatcher()
        self.drift_tracker = EWMADriftTracker(alpha=self.config.EWMA_VECTOR_ALPHA)

    # -------------------------------------------------------------
    # Per-user settings
    # -------------------------------------------------------------
    def config_for(self, user_id: str) -> Config:
        cfg = copy.copy(self.config)
        for key, value in self.store.get_settings(user_id).items():
            setattr(cfg, key, value)
        return cfg

    def settings_for(self, user_id: str) -> List[Dict[str, Any]]:
        return describe_settings(self.config_for(user_id), self.config)

    def update_settings(self, user_id: str, changes: Dict[str, Any]):
        """Validates and saves overrides. A value of None restores the default."""
        merged = self.store.get_settings(user_id)
        for key, value in changes.items():
            merged[key] = value
        merged = {k: v for k, v in merged.items() if v is not None}
        validate_settings(merged, self.config)
        self.store.save_settings(user_id, merged)

    # -------------------------------------------------------------
    # Profile & Status
    # -------------------------------------------------------------
    def get_or_create_profile(self, user_id: str, password_length: int, vector_dim: int) -> Dict[str, Any]:
        p = self.store.get_profile(user_id)
        if not p:
            p = self.store.create_profile(user_id, password_length, vector_dim)
        return p

    def profile_status(self, user_id: str) -> ProfileStatusResult:
        p = self.store.get_profile(user_id)
        collected = self.store.get_sample_count(user_id, trusted_only=True)
        needed = self.config.ENROLL_SAMPLES

        if not p:
            return ProfileStatusResult(
                status="enrolling",
                phase="enrolling",
                collected=0,
                needed=needed,
            )

        phase = self._determine_phase(collected, self.config_for(user_id))
        return ProfileStatusResult(
            status=p["status"],
            phase=phase,
            collected=collected,
            needed=needed,
        )

    def _determine_phase(self, collected: int, cfg: Config) -> str:
        if collected < cfg.ENROLL_SAMPLES:
            return "enrolling"
        elif collected < cfg.IFOREST_MIN_SAMPLES:
            return "gaussian"
        return "iforest"

    # -------------------------------------------------------------
    # Enrollment Flow
    # -------------------------------------------------------------
    def submit_enrollment_sample(
        self, user_id: str, capture: CapturePayload
    ) -> EnrollResult:
        """
        Processes an enrollment sample. Stores only clean, valid samples.
        Trains the initial profile upon receiving the 20th clean sample.
        """
        # Validate capture payload
        reasons = validate_capture(capture)
        collected_before = self.store.get_sample_count(user_id, trusted_only=True)
        needed = self.config.ENROLL_SAMPLES

        if reasons:
            return EnrollResult(
                accepted=False,
                reject_reason=reasons[0],
                collected=collected_before,
                needed=needed,
                complete=collected_before >= needed,
            )

        full_vector, tempo, N = extract_features(capture)

        # Profile check / creation
        p = self.store.get_profile(user_id)
        if not p:
            p = self.store.create_profile(user_id, password_length=N, vector_dim=len(full_vector))
        else:
            if N != p["password_length"]:
                return EnrollResult(
                    accepted=False,
                    reject_reason="length_mismatch",
                    collected=collected_before,
                    needed=needed,
                    complete=collected_before >= needed,
                )

        # Store sample
        now = time.time()
        self.store.store_sample(
            user_id=user_id,
            vector=full_vector.tolist(),
            tempo=tempo,
            source="enroll",
            ts=now,
            trusted=1,
        )

        collected = self.store.get_sample_count(user_id, trusted_only=True)
        complete = collected >= needed

        # Train initial Gaussian profile on 20th sample
        if complete and (p["status"] == "enrolling" or not self.store.get_gaussian_profile(user_id)):
            self._train(user_id)
            self.store.update_profile_status(user_id, status="active", enrolled_at=now)

        return EnrollResult(
            accepted=True,
            reject_reason=None,
            collected=collected,
            needed=needed,
            complete=complete,
        )

    # -------------------------------------------------------------
    # Authentication Flow
    # -------------------------------------------------------------
    def _skip(self, user_id: str, phase: str, reason: str, message: str, tempo=None) -> AuthResult:
        self.store.append_score_history(
            user_id=user_id, phase=phase, score=None, risk=None, decision="skip",
            stored=False, tempo=tempo, outlier_count=0, signals={"skip_reason": reason},
        )
        return AuthResult(decision="skip", phase=phase, reasons=[message], skip_reason=reason)

    def authenticate(self, user_id: str, capture: CapturePayload) -> AuthResult:
        """
        Authenticates a user by measuring behavioural rhythm, and records a full
        breakdown of every number used so the decision can be explained later.
        """
        cfg = self.config_for(user_id)
        collected = self.store.get_sample_count(user_id, trusted_only=True)
        phase = self._determine_phase(collected, cfg)
        p = self.store.get_profile(user_id)

        if p and (p["status"] == "enrolling" or collected < cfg.ENROLL_SAMPLES):
            raise EnrollmentRequired(collected=collected, needed=cfg.ENROLL_SAMPLES)

        reasons = validate_capture(capture)
        if reasons:
            return self._skip(user_id, phase, reasons[0], reasons[0])

        full_vector, tempo, N = extract_features(capture)
        if not p or N != p["password_length"]:
            return self._skip(user_id, phase, "length_mismatch",
                              "Length mismatch: key count does not match profile", tempo)

        # Bot heuristic
        bot_flag, _ = detect_bot(full_vector, N, cfg.BOT_HOLD_CV_THRESHOLD)
        holds = full_vector[:N]
        hold_cv = float(np.std(holds) / np.mean(holds))

        self._ensure_models(user_id, cfg)
        gaussian_model = self.store.get_gaussian_profile(user_id)
        indep_vector = to_independent_view(full_vector)
        score_g, dist_g, outlier_positions, _ = score_gaussian(indep_vector, gaussian_model, cfg.OUTLIER_Z)

        samples = self.store.get_trusted_samples(user_id, limit=cfg.SLIDING_WINDOW)
        matrix = np.array([s["vector"] for s in samples])
        means = matrix.mean(axis=0)
        stds = np.maximum(matrix.std(axis=0), cfg.STD_FLOOR_MS)
        indep_means = np.array(gaussian_model["mean"])
        indep_stds = np.array(gaussian_model["std"])

        score_if = raw_if = None
        forest = None
        if_delta = [None] * len(full_vector)
        if phase == "iforest":
            forest = self.store.get_latest_model(user_id, "iforest")
            if forest:
                forest = self._load_forest(user_id, forest)
        if forest:
            score_if, raw_if = score_iforest(full_vector, forest)
            if_delta = explain_iforest(full_vector, means, forest)
        active_phase = "iforest" if forest else "gaussian"
        score = combine_scores(score_g, score_if, cfg.IFOREST_WEIGHT)

        # AR forecast of overall typing tempo
        tempo_series = [s["tempo"] for s in self.store.get_trusted_samples(user_id) if s.get("tempo") is not None]
        ar_model = fit_ar_model(tempo_series, min_history=cfg.AR_MIN_HISTORY,
                                max_order=cfg.AR_MAX_ORDER, window=cfg.AR_WINDOW)
        ar_risk, z_ar = score_ar_sample(tempo, ar_model, cfg.AR_Z_FREE, cfg.AR_Z_SPAN)

        # Control chart over ACCEPTED attempts plus this one. Rejected attempts are
        # left out so that somebody else's tries cannot count against the owner.
        state = self.store.get_analytics_state(user_id) or {}
        mu0 = state.get("chart_mu0", 0.90)
        sigma0 = state.get("chart_sigma0", 0.05)
        history = self.store.get_score_history(user_id, limit=200)
        accepted = [r["score"] for r in history
                    if r.get("score") is not None and (r["decision"] == "allow" or r["stored"])][-50:]
        chart = EWMAControlChart(lam=cfg.EWMA_LAMBDA, L=cfg.CHART_L).compute_chart(accepted + [score], mu0, sigma0)

        decision, risk, signals, reasons = evaluate_risk(
            score=score, outlier_count=len(outlier_positions), dim=len(indep_vector),
            ar_risk=ar_risk, chart_risk=chart["chart_risk"], bot_flag=bot_flag,
            outlier_positions=[i if i < N else i - N for i in outlier_positions],
            z_ar=z_ar, config=cfg,
        )
        key_positions = sorted({i if i < N else i - N for i in outlier_positions})
        signals.update({
            "score_gaussian": round(score_g, 4),
            "score_iforest": None if score_if is None else round(score_if, 4),
            "outlier_positions": key_positions,
        })

        store_threshold = cfg.IFOREST_STORE_THRESHOLD if forest else cfg.GAUSSIAN_STORE_THRESHOLD
        now = time.time()
        stored = False
        trial_id = None
        if decision == "allow" and score >= store_threshold:
            self.store.store_sample(user_id=user_id, vector=full_vector.tolist(), tempo=tempo,
                                    source="auth", ts=now, trusted=1)
            stored = True
            note = f"Learned automatically: score {score:.2f} ≥ {store_threshold:.2f}"
        elif bot_flag:
            note = "Never learned: the timing looks automated"
        else:
            trial_id = uuid.uuid4().hex
            self.store.save_pending_sample(trial_id=trial_id, user_id=user_id, vector=full_vector.tolist(),
                                           tempo=tempo, score=score, ttl_sec=cfg.PENDING_SAMPLE_TTL_SEC)
            note = (f"Not learned: score {score:.2f} is below the auto-learn score {store_threshold:.2f}"
                    if decision == "allow" else "Not learned: waiting for you to confirm it was you")
        if decision == "deny":
            self.store.increment_consecutive_rejects(user_id)
        elif stored:
            self.store.reset_consecutive_rejects(user_id)

        # Feature table: hold, gap (up to next down), and the two derived families
        families = [("hold", N), ("dd", N - 1), ("uu", N - 1), ("ud", N - 1)]
        features, j = [], 0
        for family, count in families:
            for pos in range(count):
                k = pos if family == "hold" else (N + pos if family == "ud" else None)
                mean = float(indep_means[k]) if k is not None else float(means[j])
                std = float(indep_stds[k]) if k is not None else float(stds[j])
                value = float(full_vector[j])
                z = (value - mean) / max(std, 1e-4)
                features.append({
                    "family": family, "pos": pos + 1, "value": round(value, 1),
                    "mean": round(mean, 1), "std": round(std, 1), "z": round(z, 2),
                    "outlier": k is not None and k in outlier_positions,
                    "if_delta": None if if_delta[j] is None else round(if_delta[j], 4),
                })
                j += 1

        lam = cfg.EWMA_LAMBDA
        breakdown = {
            "ts": now, "phase": active_phase, "decision": decision, "reasons": reasons,
            "samples_used": len(samples), "stored": stored, "store_note": note, "trial_id": trial_id,
            "thresholds": {"allow_max": cfg.RISK_ALLOW_MAX, "deny_min": cfg.RISK_DENY_MIN, "store": store_threshold},
            "gaussian": {"score": score_g, "distance": dist_g, "d_med": gaussian_model["d_med"],
                         "d_p95": gaussian_model["d_p95"], "n": gaussian_model["n"], "dim": len(indep_vector)},
            "iforest": None if not forest else {
                "score": score_if, "raw": raw_if, "s_med": forest["s_med"], "s_p05": forest["s_p05"],
                "dim": len(full_vector)},
            "combined": {"score": score, "weight_iforest": cfg.IFOREST_WEIGHT if forest else 0.0},
            "ar": {"active": ar_model is not None, "total_ms": math.exp(tempo), "tempo": tempo,
                   "forecast": ar_model and ar_model["forecast_next"], "sigma": ar_model and ar_model["sigma_r"],
                   "beta": ar_model and ar_model["beta"], "order": ar_model and ar_model["p"],
                   "z": z_ar, "risk": ar_risk, "z_free": cfg.AR_Z_FREE, "z_span": cfg.AR_Z_SPAN,
                   "history": len(tempo_series), "min_history": cfg.AR_MIN_HISTORY},
            "chart": {"mu0": mu0, "sigma0": max(sigma0, 0.03), "L": cfg.CHART_L, "lambda": lam,
                      "points": len(chart["ewma"]), "ewma": chart["ewma"][-1], "lcl": chart["lcl"][-1],
                      "previous": chart["ewma"][-2] if len(chart["ewma"]) > 1 else mu0,
                      "out_of_control": chart["out_of_control"], "risk": chart["chart_risk"]},
            "outlier": {"count": len(outlier_positions), "dim": len(indep_vector), "z_limit": cfg.OUTLIER_Z,
                        "norm": cfg.RISK_OUTLIER_NORM, "risk": signals["outlier_risk"], "positions": [k + 1 for k in key_positions]},
            "bot": {"flag": bot_flag, "hold_cv": hold_cv, "cv_limit": cfg.BOT_HOLD_CV_THRESHOLD},
            "risk": {"total": risk, "contributions": signals["contributions"],
                     "weights": {"ar": cfg.RISK_WEIGHT_AR, "chart": cfg.RISK_WEIGHT_CHART,
                                 "outlier": cfg.RISK_WEIGHT_OUTLIER}},
            "features": features,
        }
        self.store.append_score_history(
            user_id=user_id, phase=active_phase, score=score, risk=risk, decision=decision,
            stored=stored, tempo=tempo, outlier_count=len(outlier_positions), signals=breakdown, ts=now,
        )
        self.store.update_last_login(user_id, now)
        if stored:
            self._update_analytics_ewma(user_id, full_vector)
            self._maybe_schedule_retraining(user_id)

        return AuthResult(decision=decision, phase=active_phase, score=round(score, 4), risk=round(risk, 4),
                          signals=signals, reasons=reasons, stored=stored, trial_id=trial_id)

    # -------------------------------------------------------------
    # Confirmation ("yes, it was me")
    # -------------------------------------------------------------
    def confirm_step_up(self, user_id: str, trial_id: str, enforce_floor: bool = True) -> StepUpResult:
        """
        Learns a pending attempt after the user confirmed it. enforce_floor keeps
        very poor matches out of the profile (the poisoning guard).
        """
        pending = self.store.get_pending_sample(trial_id)
        if not pending or pending["user_id"] != user_id or not self.store.delete_pending_sample(trial_id):
            return StepUpResult(stored=False)

        cfg = self.config_for(user_id)
        attempt = next((r for r in self.store.get_score_history(user_id, limit=200)
                        if isinstance(r.get("signals"), dict) and r["signals"].get("trial_id") == trial_id), None)
        stored = not enforce_floor or pending["score"] >= cfg.STEPUP_STORE_FLOOR
        if stored:
            self.store.store_sample(user_id=user_id, vector=pending["vector"], tempo=pending["tempo"],
                                    source="stepup", ts=time.time(), trusted=1)
            note = "Learned after you confirmed it, and the model was retrained"
        else:
            note = f"Confirmed, but not learned: score {pending['score']:.2f} is below the floor {cfg.STEPUP_STORE_FLOOR:.2f}"
        if attempt:
            self.store.mark_attempt_confirmed(user_id, attempt["id"], note, stored)
        self.store.reset_consecutive_rejects(user_id)
        if stored:
            self._update_analytics_ewma(user_id, np.array(pending["vector"]))
            self._train(user_id, cfg)
        return StepUpResult(stored=stored)

    # -------------------------------------------------------------
    # Insights Dashboard Data
    # -------------------------------------------------------------
    def get_insights(self, user_id: str, attempts: int = 20) -> Dict[str, Any]:
        cfg = self.config_for(user_id)
        p = self.store.get_profile(user_id)
        collected = self.store.get_sample_count(user_id, trusted_only=True)
        phase = self._determine_phase(collected, cfg)
        rows = self.store.get_score_history(user_id, limit=50)

        history, details = [], []
        for row in rows:
            if row["score"] is None:
                continue  # skipped captures have no scores to plot
            b = row["signals"] if isinstance(row.get("signals"), dict) else {}
            contributions = b.get("risk", {}).get("contributions", {})
            history.append({
                "i": len(history) + 1, "id": row["id"], "ts": row["ts"], "decision": row["decision"],
                "stored": bool(row["stored"]), "score": round(row["score"], 4), "risk": round(row["risk"], 4),
                "gaussian": b.get("gaussian", {}).get("score"),
                "iforest": (b.get("iforest") or {}).get("score"),
                "ewma": b.get("chart", {}).get("ewma"), "lcl": b.get("chart", {}).get("lcl"),
                **{f"c_{k}": v for k, v in contributions.items()},
            })
            if "features" in b:
                details.append({**b, "id": row["id"], "stored": bool(row["stored"])})

        samples = self.store.get_trusted_samples(user_id)
        tempos = [s["tempo"] for s in samples if s.get("tempo") is not None]
        ar_model = fit_ar_model(tempos, min_history=cfg.AR_MIN_HISTORY,
                                max_order=cfg.AR_MAX_ORDER, window=cfg.AR_WINDOW)

        state = self.store.get_analytics_state(user_id) or {}
        drift = {"magnitude": 0.0, "alpha": cfg.EWMA_VECTOR_ALPHA, "diff_norm": 0.0, "base_norm": 0.0}
        if state.get("baseline_mean") and state.get("ewma_vector"):
            base, cur = np.array(state["baseline_mean"]), np.array(state["ewma_vector"])
            if base.shape == cur.shape:
                drift.update(magnitude=self.drift_tracker.compute_drift_magnitude(cur, base),
                             diff_norm=float(np.linalg.norm(cur - base)), base_norm=float(np.linalg.norm(base)))

        sources: Dict[str, int] = {}
        for s in samples:
            sources[s["source"]] = sources.get(s["source"], 0) + 1

        return {
            "phase": phase,
            "status": p["status"] if p else "enrolling",
            "collected": collected,
            "needed": cfg.ENROLL_SAMPLES,
            "iforest_min": cfg.IFOREST_MIN_SAMPLES,
            "window": cfg.SLIDING_WINDOW,
            "retrain_every": cfg.IFOREST_RETRAIN_EVERY,
            "sources": sources,
            "history": history,
            "attempts": details[::-1][:attempts],
            "tempo": {
                "series": [round(t, 4) for t in tempos[-50:]],
                "forecast": ar_model and {"next": ar_model["forecast_next"], "lo": ar_model["forecast_lo"],
                                          "hi": ar_model["forecast_hi"]},
                "ar_order": ar_model and ar_model["p"],
            },
            "drift": drift,
            "settings": self.settings_for(user_id),
        }

    # -------------------------------------------------------------
    # Reset Profile (S3)
    # -------------------------------------------------------------
    def reset_profile(self, user_id: str):
        self.store.reset_profile(user_id)

    # -------------------------------------------------------------
    # Training Helpers
    # -------------------------------------------------------------
    def _train(self, user_id: str, cfg: Optional[Config] = None):
        """Fits Gaussian (and the forest once eligible) and re-baselines the control chart."""
        cfg = cfg or self.config_for(user_id)
        samples = self.store.get_trusted_samples(user_id, limit=cfg.SLIDING_WINDOW)
        if len(samples) < 4:
            return
        total = self.store.get_sample_count(user_id, trusted_only=True)
        full_mat = np.array([s["vector"] for s in samples])
        indep_mat = to_independent_view(full_mat)

        model = fit_gaussian(indep_mat, cfg)
        model["total_count"] = total
        self.store.save_gaussian_profile(user_id, model, sample_count=len(samples))

        forest = None
        if total >= cfg.IFOREST_MIN_SAMPLES:
            forest = fit_iforest(full_mat, cfg)
            # The anchors are stored with the model so scoring can use them later
            self.store.save_model(user_id=user_id, model_type="iforest",
                                  model_blob=json.dumps(forest), sample_count=total,
                                  trained_at=forest["trained_at"])

        # Chart baseline from OUT-OF-SAMPLE scores (leave-one-out / out-of-fold)
        loo = [calibrate_gaussian(d, model["d_med"], model["d_p95"]) for d in model["loo_distances"]]
        if forest:
            oof = [calibrate_iforest(r, forest["s_med"], forest["s_p05"]) for r in forest["oof_scores"]]
            loo = [combine_scores(g, f, cfg.IFOREST_WEIGHT) for g, f in zip(loo, oof)]
        state = self.store.get_analytics_state(user_id) or {}
        state.setdefault("baseline_mean", np.mean(full_mat, axis=0).tolist())
        state["chart_mu0"] = float(np.mean(loo))
        state["chart_sigma0"] = max(float(np.std(loo)), 0.03)
        self.store.save_analytics_state(user_id, state)

    def _train_gaussian(self, user_id: str):
        self._train(user_id)

    def _load_forest(self, user_id: str, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            forest = json.loads(row["model_blob"])
            return forest if "s_med" in forest else None
        except (ValueError, TypeError):
            return None  # model saved by an older version: _ensure_models replaces it

    def _ensure_models(self, user_id: str, cfg: Config):
        total = self.store.get_sample_count(user_id, trusted_only=True)
        model = self.store.get_gaussian_profile(user_id)
        stale = not model or "precision" not in model
        if not stale and total >= cfg.IFOREST_MIN_SAMPLES:
            row = self.store.get_latest_model(user_id, "iforest")
            stale = not row or self._load_forest(user_id, row) is None
        if stale:
            self._train(user_id, cfg)

    def _update_analytics_ewma(self, user_id: str, new_vector: np.ndarray):
        state = self.store.get_analytics_state(user_id) or {}
        updated = self.drift_tracker.update(state.get("ewma_vector") or state.get("baseline_mean"), new_vector)
        state["ewma_vector"] = updated.tolist()
        state.setdefault("baseline_mean", updated.tolist())
        self.store.save_analytics_state(user_id, state)

    def _maybe_schedule_retraining(self, user_id: str):
        cfg = self.config_for(user_id)
        total = self.store.get_sample_count(user_id, trusted_only=True)
        model = self.store.get_gaussian_profile(user_id) or {}
        newly_eligible = total >= cfg.IFOREST_MIN_SAMPLES and not self.store.get_latest_model(user_id, "iforest")
        if newly_eligible or total - model.get("total_count", 0) >= cfg.IFOREST_RETRAIN_EVERY:
            self.dispatcher.dispatch_training(
                train_fn=lambda: self._train(user_id), user_id=user_id, reason=f"retrain_{total}")
