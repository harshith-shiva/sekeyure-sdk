# Sekeyure Implementation Plan (docs/IMPLEMENTATION_PLAN.md)

This plan guides the full milestone-by-milestone implementation of the Sekeyure password-field behavioural authentication SDK.

---

## Invariants Checklist
- **Privacy**:
  - [x] P1: No key identities logged/stored. Pydantic `extra="forbid"`.
  - [x] P2: Timestamps relative to first keydown. No wall-clock in capture.
  - [x] P3: Raw events discarded after feature extraction.
  - [x] P4: Password never sent to SDK.
  - [x] P5: Capture module listens strictly on target input while focused.
- **Security**:
  - [x] S1: SDK called strictly post-password verification (bcrypt).
  - [x] S2: Internal UUID passed as `user_id`, never raw username.
  - [x] S3: Length mismatch never wipes profile; only `reset_profile(user_id)` resets.
  - [x] S4: Low-confidence samples stored only after successful step-up.
  - [x] S5: SDK exception triggers fail-open `skip` to password-only authentication.
  - [x] S6: Rate limiting removed (do it at the proxy).

---

## Milestones

### Milestone 0: Restructure & Core Foundations
- **Deliverables:**
  - `requirements.txt` & `requirements-dev.txt`, `pyproject.toml`
  - Relocate dev listener to `tools/dev_listener.py`
  - `sekeyure/config.py`: `Config` dataclass with `SEKEYURE_` environment variable overrides
  - `sekeyure/schemas.py`: Pydantic models with `extra="forbid"` (`CaptureEvent`, `CaptureMeta`, `CapturePayload`, results)
  - `sekeyure/capture_validation.py`: `validate_capture()` server-side validation rules
  - `sekeyure/features.py`: `extract_features()`, golden test compliance, independent/full views, `tempo` scalar
  - `sekeyure/gaussian.py`: Pure `fit()` & `score()` with Ledoit-Wolf shrinkage, variance floor, and monotone LOO calibration
  - `sekeyure/store.py`: Context-managed SQLite store evolving existing `sekeyure.db` tables with WAL and migrations
  - Unit tests in `tests/unit/test_m0.py` verifying golden vectors, shrinkage under $n < d$, LOO calibration, schema validation, import cleanliness.
- **Verification:** `pytest tests/unit/test_m0.py -v` passes.

### Milestone 1: Pipeline & Orchestration
- **Deliverables:**
  - `sekeyure/iforest.py`: Pure `fit()` & `score()` with 5-fold cross-validation calibration and joblib base64 serialization
  - `sekeyure/training.py`: `TrainingDispatcher` interface & `InlineDispatcher`
  - `sekeyure/pipeline.py`: Orchestration of enrollment (20 samples), Gaussian phase (20-49), and Isolation Forest phase (50+)
  - `sekeyure/__init__.py`: Public export of `SekeyureEngine`, `Config`, and result schemas
  - Tests in `tests/unit/test_m1.py`: Phase transitions, selective storage policy, step-up pending sample TTL, retrain dispatch.
- **Verification:** `pytest tests/unit/test_m1.py -v` passes.

### Milestone 2: Predictive Analytics & Risk Engine
- **Deliverables:**
  - `sekeyure/analytics/ewma.py`: EWMA vector drift tracker ($\alpha = 0.1$) and EWMA control chart on scores ($LCL_t$, out-of-control detection)
  - `sekeyure/analytics/ar_model.py`: AR($p$) on tempo via `numpy.linalg.lstsq` with AIC selection ($p \in [1, 3]$)
  - `sekeyure/analytics/baselines.py`: Naive, MA(5), EWMA forecasters
  - `sekeyure/risk_engine.py`: Pure risk combining model score, AR risk, control chart risk, outlier positions risk, bot heuristic
  - `tests/simulate.py`: Synthetic generator for genuine typists, drift, bad days, and 3 impostor profiles (rhythm, tempo-matched, bots)
  - `tests/evaluate.py`: Evaluation report over 50+ simulated users generating `docs/EVALUATION.md`
  - `tests/analytics_benchmark.py`: Comparative benchmark generating `docs/analytics_benchmark.md`
  - Unit tests in `tests/unit/test_m2.py`: Verification of AR coefficients vs `statsmodels.AutoReg`, EWMA control limits, risk amplifier bounds.
- **Verification:** `pytest tests/unit/test_m2.py -v` passes, evaluation & benchmark scripts run and generate docs.

### Milestone 3: Demo Backend API
- **Deliverables:**
  - `demo_app/demo_store.py`: User registration & bcrypt store in SQLite (`demo.db`)
  - `demo_app/auth.py`: JWT token creation and verification (30-min expiry)
  - `demo_app/otp.py`: One-time codes for the second step
  - `demo_app/app.py`: FastAPI endpoints (`/register`, `/enroll/sample`, `/login`, `/step-up/verify`, `/me/insights`, `/dev/reset-profile`, `/dev/user`, `/health`)
  - Structured JSON logging (no capture or password leaks)
  - Integration & invariant tests in `tests/api/test_api.py` and `tests/unit/test_invariants.py` (P1-P5, S1-S6).
- **Verification:** `pytest tests/api/ -v` passes.

### Milestone 4: Browser Capture & Frontend Application
- **Deliverables:**
  - `client/sekeyure-client.js`: Framework-agnostic capture class with `performance.now()`, local `event.code` mapping, modifier filtering, local validation
  - `frontend/`: Vite + React + TypeScript (strict) + Tailwind + recharts + `@fontsource`
  - Screens: Home, Register, Enrollment (ring, live rhythm strip, 20 samples), Login (allow, step-up, deny, skip), Risk/Result Card, Insights Dashboard, Payload Inspector, Debug Drawer ("Replay as bot")
  - Measuring instrument styling (lab notebook, dark ink panels, monospaced numerals, sharp risk accent).
- **Verification:** `npm run build` and `npm run lint` succeed with zero errors.

### Milestone 5: Polish & Documentation
- **Deliverables:**
  - `docs/ARCHITECTURE.md`, `docs/PRIVACY.md`, `docs/MANUAL_TEST.md`
  - `README.md` with complete PowerShell quickstart and reproducible commands
  - Final end-to-end full test suite pass (`pytest -q`).
- **Verification:** Complete clean run.

---

## Progress Log
- **M4 Completed**: Browser capture module `client/sekeyure-client.js` with physical input listeners, local Map pairing, auto-repeat suppression, and local invalid reason detection. Vite + React + TypeScript (strict) frontend built in `frontend/` with Home, Register, Enrollment (ring, live rhythm strip, 20 samples), Login (allow, step-up modal, deny, skip), Result Card, Insights Dashboard (EWMA & AR charts), Payload Inspector, and Debug Drawer with bot replay. `npm run lint` and `npm run build` passing with zero errors.
- *M5 started*: Documentation, architecture, privacy disclosure, manual test checklist, and final test suite verification.
