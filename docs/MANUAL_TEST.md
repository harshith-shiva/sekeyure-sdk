# Sekeyure Manual Test Checklist (docs/MANUAL_TEST.md)

This checklist verifies all end-to-end user flows, UI components, and invariant guarantees in a browser with a live backend.

---

## 1. Setup & Startup (PowerShell)

### Terminal 1: Backend
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
$env:SEKEYURE_DEV = "1"
uvicorn demo_app.app:app --reload --port 8000
```
- [ ] Verify `http://localhost:8000/api/health` returns `{"ok": true}`.

### Terminal 2: Frontend
```powershell
cd frontend
npm install
npm run dev
```
- [ ] Open browser to `http://localhost:5173`.

---

## 2. End-to-End Test Walk-Through

### Test 1: New User Registration
1. On the home page, click **"I'm new, register"**.
2. Enter a username (e.g. `tester1`) and an 8+ character password (e.g. `password123`).
3. Click **"Proceed to Rhythm Enrollment"**.
- [ ] **Expected**: User account is created in `demo.db`, SDK profile initialized in `enrolling`, and browser redirects to `/enroll`.

### Test 2: 20-Sample Clean Enrollment
1. Notice the progress ring showing **0 / 20 samples**.
2. Type your password and hit **Enter**.
- [ ] **Expected**:
  - Input field automatically clears on Enter.
  - Progress ring advances to **1 / 20** (5%).
  - Live rhythm strip updates displaying hold bars and flight times (timings only, no keys).
  - Green announcement: *"Sample #1 accepted cleanly."*
3. Test edge case: type password, hit Backspace, and press Enter.
- [ ] **Expected**: Red alert appears: *"You used backspace or edit keys. Retype it cleanly without edits."* Progress count does **not** advance.
4. Type cleanly until sample **20 / 20** is completed.
- [ ] **Expected**:
  - At 20/20, celebration banner appears: *"Profile Ready & Calibrated"*.
  - Initial Gaussian profile is fitted with shrinkage and Leave-One-Out calibration anchors.
  - Click **"Continue to Sign In"**.

### Test 3: Existing User Authentication
1. On the Sign In page (`/login`), enter username `tester1` and password `password123`.
2. Type at your natural pace and click **"Sign In with Behavioural Telemetry"**.
- [ ] **Expected**:
  - Result card renders with **ALLOW** badge.
  - Risk gauge displays your anomaly score (typically $< 35\%$).
  - Explanatory reasons confirm: *"Typing rhythm matches your enrolled profile"*.
  - Click **"Proceed to Telemetry Dashboard"**.

### Test 4: Privacy Payload Inspector Audit
1. On the Login or Enrollment screen, locate the **Payload Inspector** panel at the bottom.
2. Click to expand the panel.
- [ ] **Expected**:
  - Inspect the raw JSON about to be transmitted.
  - Confirm the payload contains **only** numeric `down` and `up` millisecond offsets.
  - Confirm **zero** key identities, key codes, or characters are present (Invariant P1).

### Test 5: Step-Up Challenge & Drift Adaptation
1. On the Sign In page, deliberately type with exaggerated slow pauses between keys (e.g. 500ms between each key).
2. Click **"Sign In"**.
- [ ] **Expected**:
  - Risk score exceeds $35\%$.
  - Step-Up Challenge modal opens requiring a 6-digit code.
  - Banner shows demo hint: **"Demo mode, so here is your code: NNNNNN"** (random per attempt).
3. Enter `000000` and submit.
- [ ] **Expected**: Red error *"Invalid code"*.
4. Enter the code shown and submit.
- [ ] **Expected**:
  - Second-factor succeeds.
  - Sample is stored with `source='stepup'` (Invariant S4: drift adaptation).
  - User is granted a session token and directed to the Dashboard.

### Test 6: Instant Bot Defense Demonstration
1. Open the **Debug Drawer** by clicking the **DEBUG** button in the top navigation or adding `?debug=1` to the URL.
2. Click the **"Replay as Constant-Timing Bot"** button.
- [ ] **Expected**:
  - The client immediately submits synthetic events with identical 80.0ms hold times ($\text{CV} < 0.02$).
  - Risk engine flags bot heuristic: decision is **DENIED** with $100\%$ risk.
  - Reason explains: *"automation_suspected: Keystroke intervals are unnaturally uniform"*.

### Test 7: Telemetry Dashboard & Predictive Analytics
1. Navigate to `/dashboard`.
- [ ] **Expected**:
  - **Score History & EWMA Control Chart**: plots your calibrated scores, center line $\mu_0 = 0.90$, EWMA line, and dynamic Lower Control Limit ($LCL_t$).
  - **Typing Tempo Chart**: plots $\ln(\text{total\_entry\_ms})$ and displays the AR model forecast band.
  - **Drift Magnitude**: shows percentage movement from enrollment baseline.
  - **Developer Maintenance Controls**: click **"Reset Profile to Enrolling"** to test Invariant S3 (resets profile status to enrolling without deleting the account).
