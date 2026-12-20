# Sekeyure — Password-Field Behavioural Authentication SDK

> **Zero-knowledge behavioural typing rhythm authentication.** Measures *how* a user types their password, never *what* they type, and scores that rhythm against a per-user statistical and machine-learning model.

---

## 1. Overview & Key Capabilities

Sekeyure protects high-assurance authentication flows (banking, payments, government portals, enterprise SSO) by evaluating physical keystroke dynamics (hold times and inter-key flight intervals) during password entry.

- **Zero Key Identities (P1–P5)**: Key characters, physical key codes, and wall-clock times are strictly excluded from the server payload. The server receives numeric millisecond durations only.
- **Pure Mathematical Core**: Shrunk covariance estimation via Ledoit-Wolf, variance flooring, and Leave-One-Out (LOO) monotone calibration.
- **Predictive Analytics & Drift Tracking**:
  - EWMA vector drift tracking ($\alpha = 0.1$)
  - Dynamic EWMA score control chart with lower control limit ($LCL_t$)
  - Autoregressive AR($p$) tempo forecasting with AIC model order selection
- **Selective Enrollment & Profile Poisoning Defense (S4)**: Low-confidence samples are stored *only* after passing a second-factor step-up challenge, allowing natural user drift without opening doors to password thieves.
- **Fail-Open High Availability (S5)**: Any internal SDK anomaly gracefully falls back to password-only verification (`decision: "skip"`), preventing legitimate user lockouts.

---

## 2. Run it

### Docker (deployment)
```bash
SEKEYURE_DEMO_MODE=1 docker compose up --build   # testing
docker compose up --build -d                     # locked down
```
Open `http://localhost:8000`. Data lives in the `sekeyure-data` volume.

### Local development (PowerShell)
```powershell
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
$env:SEKEYURE_DEV = "1" ; uvicorn demo_app.app:app --reload --port 8000
# second terminal
cd frontend ; npm install ; npm run dev   # http://localhost:5173
```

### Settings

| Variable | Meaning |
|---|---|
| `SEKEYURE_DEMO_MODE` | `1` allows tuning, one-click confirmation and on-screen codes. `SEKEYURE_DEV=1` implies it. |
| `SEKEYURE_DEV` | Also enables the reset and delete buttons. |
| `SEKEYURE_JWT_SECRET` | 32+ characters; generated if unset. |
| `SEKEYURE_DATA_DIR` | Where the databases and generated secret are kept. |
| `SEKEYURE_CORS_ORIGINS` | Only needed if the frontend is on another origin. |
| `SEKEYURE_<NAME>` | Default for any value in `sekeyure/config.py`. |

### Before real users
- Replace `deliver()` in `demo_app/otp.py`; it only writes codes to the server log.
- Keep `SEKEYURE_DEMO_MODE=0`.
- Put it behind HTTPS and rate limit at the proxy. The app has no rate limiting of its own.
- SQLite suits a single instance. Run one copy with a persistent volume.

### Scoring
`S = 0.65 × Isolation Forest + 0.35 × Gaussian` (Gaussian only below 30 stored samples).
`risk = (1 − S) + 0.25·speed + 0.25·trend + 0.15·outliers`; allow below 0.35, deny from 0.65.

---

## 3. Repository Architecture

```
sekeyure-sdk/
├─ sekeyure/                    # Pure Python SDK package (no web framework dependencies)
│  ├─ __init__.py               # Exports SekeyureEngine + result models
│  ├─ config.py                 # Config dataclass with SEKEYURE_ env overrides
│  ├─ schemas.py                # Pydantic schemas enforcing extra="forbid" (P1)
│  ├─ capture_validation.py     # Server-side physical timing bounds validation
│  ├─ features.py               # Feature extraction (canonical 4N-3, independent 2N-1)
│  ├─ gaussian.py               # PURE: Ledoit-Wolf shrinkage + LOO monotone calibration
│  ├─ iforest.py                # PURE: Isolation Forest + 5-fold CV calibration
│  ├─ analytics/
│  │   ├─ ewma.py               # EWMA vector drift tracker + EWMA score control chart
│  │   ├─ ar_model.py           # AR(p) tempo forecaster via NumPy lstsq & AIC
│  │   └─ baselines.py          # Naive, MA(5), EWMA(0.3) forecaster baselines
│  ├─ risk_engine.py            # PURE: multi-signal risk calculation + bot heuristic
│  ├─ store.py                  # SQLite WAL persistence layer with schema migrations
│  ├─ settings.py               # Per-user tunable thresholds
│  ├─ pipeline.py               # Pipeline orchestration & selective enrollment
│  └─ training.py               # TrainingDispatcher interface & InlineDispatcher
├─ demo_app/                    # FastAPI demo backend
│  ├─ app.py                    # Endpoints (/register, /enroll/sample, /login, /step-up, /me/insights)
│  ├─ auth.py                   # bcrypt password hashing & 30-min JWT sessions
│  ├─ deps.py                   # Dependency injection & singletons
│  ├─ otp.py                    # One-time codes for the second step
│  └─ demo_store.py             # User account SQLite store (demo.db)
├─ client/
│  └─ sekeyure-client.js        # Framework-agnostic browser capture module (P1, P2, P5)
├─ frontend/                    # Vite + React + TypeScript (strict) + Tailwind + recharts
├─ tests/
│  ├─ unit/                     # Unit test suites (M0, M1, M2)
│  ├─ api/                      # API integration tests & invariant verifications (P1-P5, S1-S6)
│  ├─ simulate.py               # Synthetic typist generator (drift, fatigue, impostors, bots)
│  ├─ evaluate.py               # 50-user evaluation suite generating docs/EVALUATION.md
│  └─ analytics_benchmark.py    # Forecasting benchmark generating docs/analytics_benchmark.md
├─ docs/
│  ├─ IMPLEMENTATION_PLAN.md    # Milestone-by-milestone implementation plan
│  ├─ DECISIONS.md              # Architectural decisions & rationale log
│  ├─ ARCHITECTURE.md           # Mathematical foundations & design blueprint
│  ├─ PRIVACY.md                # Privacy invariants & honest disclosure
│  ├─ EVALUATION.md             # Benchmark metrics across 50 simulated users
│  ├─ analytics_benchmark.md    # Forecasting model comparative analysis
│  └─ MANUAL_TEST.md            # Interactive browser walk-through checklist
├─ requirements.txt             # Runtime dependencies
├─ requirements-dev.txt         # Development & testing dependencies
├─ pyproject.toml               # Build configuration
└─ README.md
```

---

## 4. Evaluation Summary (from `docs/EVALUATION.md`)

Evaluation executed over **50 simulated users** with 8-character passwords:

| Cohort | Samples | Median Calibrated Score | Allow Rate | Step-Up Rate | Deny Rate | Status |
|---|---|---|---|---|---|---|
| **Genuine Users** | 500 | **0.839** | 38.2% | 47.4% | 14.4% | **PASS** ($\ge 0.80$) |
| **Impostor Type (a)** | 100 | **0.091** | 0.0% | 0.0% | 100.0% | **PASS** ($\le 0.30$) |
| **Impostor Type (b)** | 100 | **0.125** | 0.0% | 0.0% | 100.0% | **PASS** (EER: 5.0%) |
| **Bot Automation (c)** | 50 | N/A | 0.0% | 0.0% | **100.0%** | **PASS** ($100\%$ deny) |

---

## 5. Documentation Directory

- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Architecture & Mathematical Blueprint](docs/ARCHITECTURE.md)
- [Privacy & Security Disclosure](docs/PRIVACY.md)
- [Evaluation Report](docs/EVALUATION.md)
- [Forecasting Analytics Benchmark](docs/analytics_benchmark.md)
- [Manual Test Walk-through](docs/MANUAL_TEST.md)
- [Decisions Log](docs/DECISIONS.md)


# Sekeyure

Sekeyure checks **how** a password is typed, not just **what** was typed. It learns a user's typing rhythm, scores each login against it, and tells your app to let the person in, ask for a second step, or refuse. Every score can be explained on a built-in telemetry dashboard.

It ships as three things:

| Part | What it is |
|---|---|
| `sekeyure/` | Python SDK (the scoring engine). Add it to your backend. |
| `client/sekeyure-client.js` | Browser capture script. Add it to your login page. |
| `demo_app/` + `frontend/` | A complete working app (FastAPI + React) showing everything, including the telemetry dashboard. |

---

## Contents

1. [How it works](#1-how-it-works)
2. [Try the demo app](#2-try-the-demo-app)
3. [Use it as an SDK, step by step](#3-use-it-as-an-sdk-step-by-step)
4. [Settings reference](#4-settings-reference)
5. [Put your changes on GitHub](#5-put-your-changes-on-github)
6. [Host it, step by step](#6-host-it-step-by-step)
7. [Security notes](#7-security-notes)
8. [Tests, layout, troubleshooting](#8-tests-layout-troubleshooting)

---

## 1. How it works

### What is captured
In the browser, `SekeyureCapture` watches one password field and records only **timings**: how long each key was held and when it was pressed and released. It never records which keys were pressed. Pasted, dropped, autofilled or edited (Backspace) entries are flagged as unusable, because they can't be measured.

### The three phases
Each user moves through three phases as samples accumulate.

| Phase | Samples stored | What scores a login |
|---|---|---|
| Enrolling | 0 to 19 | Nothing. The user types the password 20 times to build a profile. |
| Gaussian | 20 to 29 | Gaussian model only. |
| Combined | 30 and up | Isolation Forest and Gaussian together. |

The 20 and 30 are `ENROLL_SAMPLES` and `IFOREST_MIN_SAMPLES`; both are configurable.

### How a login is scored

1. **Gaussian score** (`S_G`): how far the attempt is from the user's average rhythm, measured as a Mahalanobis distance `d = √((x−μ)ᵀ Σ⁻¹ (x−μ))` and mapped to 0–1 (about 0.90 for a typical login, 0.70 at the edge of normal).
2. **Isolation Forest score** (`S_IF`): how easily random cuts isolate the attempt among the user's past logins. Easily isolated means unusual. It is mapped to 0–1 the same way.
3. **Combined score:** `S = 0.65 × S_IF + 0.35 × S_G` (Isolation Forest carries more weight; Gaussian alone before the forest is active).
4. **Three extra signals can only add risk:**
   - *Typing speed:* an autoregressive forecast of overall tempo; a login far from the forecast adds up to 0.25.
   - *Trend:* an EWMA control chart over recent accepted scores; a falling trend adds up to 0.25.
   - *Outlier keys:* the share of individual timings more than 2.5σ from normal adds up to 0.15.
5. **Risk:** `risk = clip((1 − S) + 0.25·speed + 0.25·trend + 0.15·outliers, 0, 1)`
6. **Decision:**

| Risk | Decision | Your app should |
|---|---|---|
| below 0.35 | `allow` | Sign the user in. |
| 0.35 to 0.65 | `step_up` | Ask for a second factor. |
| 0.65 or more | `deny` | Refuse entry. |
| (unusable capture) | `skip` | Ask the user to retype, or fall back to a second factor. |

A detected bot (suspiciously uniform timing) is always risk 1.0. All thresholds and weights are configurable.

### Learning
A strong `allow` is learned automatically. An attempt the user confirms ("yes, it was me", by one-time code or, in demo mode, one click) is learned too, and the models retrain immediately. Rejected attempts are never learned, so a stranger can't poison the profile.

### The telemetry dashboard
For every attempt the dashboard shows, with that attempt's own numbers:

- why it passed or failed, and which phase the user is in;
- each score (Gaussian, Isolation Forest, combined, speed, trend, outliers, bot check), its formula, why it is calculated that way, and how many points it added to risk;
- which keys differed from the user's usual typing;
- graphs of scores, risk makeup and typing speed over time, each explained;
- the settings for each score, next to it.

A user whose attempt was denied still gets a limited, read-only session to see all of this, but is not signed in.

---

## 2. Try the demo app

You need Python 3.10+ and Node 20+.

**Windows (PowerShell)**
```powershell
git clone https://github.com/harshith-shiva/sekeyure-sdk.git
cd sekeyure-sdk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest

$env:SEKEYURE_DEV = "1"          # demo mode plus reset/delete buttons
uvicorn demo_app.app:app --reload --port 8000
```
In a second terminal:
```powershell
cd sekeyure-sdk\frontend
npm install
npm run dev
```

**macOS / Linux**
```bash
git clone https://github.com/harshith-shiva/sekeyure-sdk.git && cd sekeyure-sdk
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && pytest
SEKEYURE_DEV=1 uvicorn demo_app.app:app --reload --port 8000
# second terminal
cd frontend && npm install && npm run dev
```

Open http://localhost:5173, then:

1. **Register** a username and a password of 8 or more characters.
2. **Enroll:** type the password 20 times, pressing Enter each time. Type it normally and don't use Backspace.
3. **Sign in.** Open the **Dashboard** to see the explanation.
4. Ask a friend to type your password to see a `deny`, and still open the dashboard from that denied session.
5. In the dashboard, open a score's **Configure** section to change thresholds, then choose how to confirm attempts (code or one click).

Once `npm run build` has produced `frontend/dist`, the Python server serves the whole app on one port, so http://localhost:8000 works too.

---

## 3. Use it as an SDK, step by step

Your app keeps owning users, passwords, sessions and second-factor delivery. The SDK only answers: *does this typing look like this person?*

```
Browser                                  Your server
-------                                  -----------
SekeyureCapture on password field
     |  password + timing payload  --->  1. verify the password (your code)
     |                                   2. engine.authenticate(user_id, payload)
     |  <--- decision                    3. act: allow / step_up / deny / skip
```

### Step 1. Install the SDK from GitHub

First push this version of the repo (see [section 5](#5-put-your-changes-on-github)); the install won't work from older commits. Then, in your own project:

```bash
pip install "git+https://github.com/harshith-shiva/sekeyure-sdk.git"
```

Pin a release instead of the moving branch once you have tagged one:

```bash
pip install "git+https://github.com/harshith-shiva/sekeyure-sdk.git@v0.2.0"
```

For a private repo, use an SSH URL (`git+ssh://git@github.com/harshith-shiva/sekeyure-sdk.git`) or a token. The core install needs only numpy, scikit-learn, scipy, pydantic and joblib. Add `".[demo]"` if you also want to run the bundled server.

### Step 2. Create the engine once, at startup

```python
from sekeyure import SekeyureEngine, Config

engine = SekeyureEngine(Config(), db_path="/var/lib/myapp/sekeyure.db")
```

It stores profiles and models in SQLite at `db_path`. Use a path on persistent storage and create **one** engine per process.

### Step 3. Create a profile at registration

```python
engine.get_or_create_profile(
    user_id=user.id,                       # your internal id, not the username
    password_length=len(password),
    vector_dim=4 * len(password) - 3,
)
```

Passwords of 8 to 64 characters work. A user who changes their password needs `engine.reset_profile(user.id)` and a fresh enrollment.

### Step 4. Add capture to your login page

Copy `client/sekeyure-client.js` into your site (or, for a public repo, load it from a CDN, pinned to a tag):

```html
<input id="password" type="password" autocomplete="current-password">
<script src="https://cdn.jsdelivr.net/gh/harshith-shiva/sekeyure-sdk@v0.2.0/client/sekeyure-client.js"></script>
<script>
  const input = document.getElementById("password");
  const capture = new SekeyureCapture(input);
  capture.start();

  async function submit(username) {
    // Fast typists press Enter before the last key is released: wait for it
    for (let i = 0; i < 20 && capture.pendingKeys() > 0; i++) {
      await new Promise((r) => setTimeout(r, 15));
    }
    const res = await fetch("/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password: input.value, capture: capture.getPayload() }),
    });
    input.value = "";      // always start the next attempt empty
    capture.reset();
    return res.json();
  }
</script>
```

The payload looks like `{"events": [{"down": 0.0, "up": 85.3}, ...], "meta": {...}}`. For React, copy `frontend/src/hooks/useSekeyure.ts` and `frontend/src/client/sekeyure-client.ts`; the login page in `frontend/src/pages/Login.tsx` shows the full pattern.

### Step 5. Enrollment endpoint

```python
@app.post("/enroll")
def enroll(c: WithCapture):
    user = verified_user(c)                       # check the password first
    if engine.profile_status(user["id"]).status == "active":
        raise HTTPException(409, "already_enrolled")   # a password alone must not add samples
    res = engine.submit_enrollment_sample(user["id"], c.capture)
    return {"accepted": res.accepted, "collected": res.collected, "complete": res.complete}
```

Call it for the first 20 sign-ins. `res.accepted` is false when a sample is unusable (for example a paste); show the user a message and let them retry.

### Step 6. Login endpoint

```python
from sekeyure import EnrollmentRequired

@app.post("/login")
def login(c: WithCapture):
    user = verified_user(c)            # 1. password first, always
    try:
        res = engine.authenticate(user["id"], c.capture)   # 2. score the typing
    except EnrollmentRequired:
        return {"status": "enroll"}

    if res.decision == "allow":
        return {"status": "ok", "session": make_session(user)}
    if res.decision == "step_up":
        send_code(user)                # your second factor
        return {"status": "second_factor_required", "trial_id": res.trial_id}
    if res.decision == "deny":
        return {"status": "denied"}
    return {"status": "retype"}        # "skip": the capture couldn't be measured
```

### Step 7. Confirm a second factor (this is what trains the model)

```python
@app.post("/second-factor-passed")
def second_factor_passed(user, trial_id):
    # Only after YOUR second factor really succeeded
    engine.confirm_step_up(user.id, trial_id)
    return {"status": "ok", "session": make_session(user)}
```

### Step 8. Optional: explanations for your own UI

```python
data = engine.get_insights(user.id)
data["attempts"][0]      # full breakdown of the latest attempt
data["history"]          # scores over time
```

Each attempt contains every score, intermediate value and per-key timing, saved as it was at that moment. That is what feeds the bundled dashboard (`frontend/src/pages/Dashboard.tsx`).

### Complete working examples

| File | What it shows |
|---|---|
| `examples/minimal_integration.py` | The whole flow with no web framework. Run: `python examples/minimal_integration.py` from the repo root. |
| `examples/fastapi_integration.py` | The three additions to a FastAPI login. Run: `uvicorn examples.fastapi_integration:app --port 9000`. |
| `demo_app/app.py` | The full reference, including restricted sessions, one-time codes and settings. |

Both examples use a simulated typist so they run without a browser. The same calls work with any web framework, because the SDK is plain Python.

### Per-user settings in code

```python
engine.update_settings(user.id, {"RISK_ALLOW_MAX": 0.45, "IFOREST_WEIGHT": 0.7})
engine.update_settings(user.id, {"RISK_ALLOW_MAX": None})   # None restores the default
```
Invalid values raise `ValueError`. Defaults for everyone come from `Config`.

### SDK reference

| Call | Returns |
|---|---|
| `get_or_create_profile(user_id, password_length, vector_dim)` | Creates or fetches a profile. |
| `profile_status(user_id)` | `status` (`enrolling`, `active`, `locked`), `phase`, `collected`, `needed`. |
| `submit_enrollment_sample(user_id, capture)` | `accepted`, `reject_reason`, `collected`, `complete`. |
| `authenticate(user_id, capture)` | `decision`, `phase`, `score`, `risk`, `signals`, `reasons`, `stored`, `trial_id`, `skip_reason`. Raises `EnrollmentRequired`. |
| `confirm_step_up(user_id, trial_id, enforce_floor=True)` | `stored`. Learns an attempt the user confirmed. |
| `get_insights(user_id)` | Dashboard data. |
| `update_settings(user_id, changes)` / `settings_for(user_id)` | Per-user tuning. |
| `reset_profile(user_id)` | Deletes the user's samples and models. |

### Failure behaviour
If `authenticate` raises anything other than `EnrollmentRequired`, decide whether to fail open (password only, as `demo_app` does) or fail closed. A capture the SDK can't use returns `skip` rather than an error.

### Limits
- Scores one fixed password's rhythm; it can't protect free-text fields.
- SQLite: run one app instance with persistent storage.
- Touch screens can't be measured; the demo sends those users to a second factor.

---

## 4. Settings reference

Every field in `sekeyure/config.py` can be set globally with an environment variable named `SEKEYURE_<NAME>`, for example `SEKEYURE_ENROLL_SAMPLES=25`. The ones marked ✓ can also be tuned per user from the dashboard or `update_settings`.

| Setting | Default | Meaning | Per user |
|---|---|---|---|
| `ENROLL_SAMPLES` | 20 | Samples needed before login scoring starts. | |
| `IFOREST_MIN_SAMPLES` | 30 | Stored samples before Isolation Forest joins the score. | ✓ |
| `IFOREST_WEIGHT` | 0.65 | Isolation Forest's share of the combined score. | ✓ |
| `RISK_ALLOW_MAX` | 0.35 | Allow below this risk. | ✓ |
| `RISK_DENY_MIN` | 0.65 | Deny from this risk. | ✓ |
| `RISK_WEIGHT_AR` | 0.25 | Most risk the speed signal can add. | ✓ |
| `AR_Z_FREE`, `AR_Z_SPAN` | 2.0, 2.0 | Speed tolerance and ramp, in standard deviations. | ✓ |
| `RISK_WEIGHT_CHART` | 0.25 | Most risk the trend signal can add. | ✓ |
| `EWMA_LAMBDA`, `CHART_L` | 0.2, 3.0 | Trend smoothing and control-limit width. | ✓ |
| `RISK_WEIGHT_OUTLIER` | 0.15 | Most risk outlier keys can add. | ✓ |
| `OUTLIER_Z`, `RISK_OUTLIER_NORM` | 2.5, 0.25 | Outlier cutoff, and the share of outliers that gives full outlier risk. | ✓ |
| `BOT_HOLD_CV_THRESHOLD` | 0.02 | Key holds more uniform than this are treated as a bot. | ✓ |
| `GAUSSIAN_STORE_THRESHOLD` | 0.70 | Auto-learn an allowed login at or above this score (Gaussian phase). | ✓ |
| `IFOREST_STORE_THRESHOLD` | 0.80 | Same, in the combined phase. | ✓ |
| `STEPUP_STORE_FLOOR` | 0.40 | Confirmed attempts below this score are never learned. | ✓ |
| `CONFIRM_MODE` | `otp` | `otp` (one-time code) or `click` (one click; demo mode only). | ✓ |
| `SLIDING_WINDOW` | 100 | Newest samples used for training. | |
| `PENDING_SAMPLE_TTL_SEC` | 1800 | How long an attempt can be confirmed after the fact. | |

### Demo server variables

| Variable | Meaning |
|---|---|
| `SEKEYURE_DEMO_MODE` | `1` lets users tune settings, confirm with one click and see one-time codes on screen. **Testing only.** |
| `SEKEYURE_DEV` | `1` also enables reset/delete buttons and implies demo mode. |
| `SEKEYURE_JWT_SECRET` | 32+ characters. If unset, one is generated and stored in the data directory. |
| `SEKEYURE_DATA_DIR` | Folder for the databases and generated secret. |
| `SEKEYURE_CORS_ORIGINS` | Comma-separated origins, only if the frontend is on another domain. |
| `PORT` | Port inside Docker (default 8000). Most hosts set this for you. |

---

## 5. Put your changes on GitHub

Do this from the project folder after unzipping the new version over your clone.

```bash
git status                                  # review what changed
git add -A
git commit -m "Combined scoring, explainable dashboard, configurable confirmation, deployment"
git push origin main                        # use your branch name if it isn't main
```

Publish a version people (and your install commands) can pin to:

```bash
git tag v0.2.0
git push origin v0.2.0
```

`.gitignore` keeps databases, `node_modules`, `.venv` and secrets out of the repo. If `sekeyure.db` or `demo.db` were committed earlier, they hold typing data. Remove them from git with `git rm --cached sekeyure.db demo.db` and commit.

---

## 6. Host it, step by step

This puts the whole app (API and website) on one small Linux server with HTTPS. It assumes Ubuntu 22.04 or 24.04, a domain name, and about 1 GB of RAM or more. The steps were written for that setup; adapt as needed for other hosts.

### Step 1. Get a server and a domain
Create a VPS from any provider and note its public IP. At your DNS provider, add an **A record** pointing your domain (for example `auth.example.com`) to that IP. Open ports 22, 80 and 443 in the provider's firewall.

### Step 2. Install Docker
```bash
ssh root@YOUR_SERVER_IP
curl -fsSL https://get.docker.com | sh
```

### Step 3. Get the code
```bash
git clone https://github.com/harshith-shiva/sekeyure-sdk.git
cd sekeyure-sdk
```

### Step 4. Configure
```bash
cp .env.example .env
nano .env
```
Set a secret and keep demo mode off:
```
SEKEYURE_DEMO_MODE=0
SEKEYURE_JWT_SECRET=<paste output of: openssl rand -hex 32>
```
Use `SEKEYURE_DEMO_MODE=1` only for a private test deployment: it lets anyone with a password bypass the typing check.

### Step 5. Keep the app private to the server
Edit `docker-compose.yml` so only the proxy can reach it, by changing the ports line to:
```yaml
    ports: ["127.0.0.1:8000:8000"]
```

### Step 6. Start it
```bash
docker compose up --build -d
curl http://127.0.0.1:8000/api/health        # should print {"ok":true}
```
Data persists in the `sekeyure-data` Docker volume.

### Step 7. HTTPS with nginx
```bash
apt update && apt install -y nginx certbot python3-certbot-nginx
```
Create `/etc/nginx/conf.d/sekeyure.conf` (replace the domain), including rate limiting, which the app itself does not do:
```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=10r/m;

server {
    server_name auth.example.com;

    location = /api/login {
        limit_req zone=login burst=10 nodelay;
        proxy_pass http://127.0.0.1:8000;
        include /etc/nginx/proxy_params;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        include /etc/nginx/proxy_params;
    }
}
```
Then:
```bash
nginx -t && systemctl reload nginx
certbot --nginx -d auth.example.com
```
Visit `https://auth.example.com`. Browsers only expose precise key timing on secure pages or localhost, so HTTPS matters here.

### Step 8. One-time codes
In the default (non-demo) mode, one-time codes are written to the server log rather than sent. Replace `deliver()` in `demo_app/otp.py` with your email or SMS provider before real users rely on it. To see codes while testing: `docker compose logs -f`.

### Step 9. Update later
```bash
cd sekeyure-sdk && git pull
docker compose up --build -d
```

### Step 10. Back up
```bash
docker run --rm -v sekeyure-sdk_sekeyure-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/sekeyure-backup.tgz -C /data .
```
(The volume name is prefixed with the folder name; check with `docker volume ls`.)

### Hosting on a platform instead (Railway and similar)
The image is one service: the Python server also serves the built website, so **there is no separate frontend to host**, and no CORS setup is needed. Any host that runs a Dockerfile works if it gives you a **persistent volume mounted at `/data`** and runs **exactly one instance** (storage is SQLite).

The container starts as root only to fix the ownership of the mounted volume, then switches to an unprivileged `app` user (`docker-entrypoint.sh`). Railway mounts volumes as root, so you do **not** need to set `RAILWAY_RUN_UID`.

Railway steps: push to GitHub, **New Project → GitHub Repo**, add variables `SEKEYURE_JWT_SECRET` (64+ random characters) and `SEKEYURE_DEMO_MODE`, attach a volume at `/data`, then **Settings → Networking → Generate Domain**. Set the health check path to `/api/health`.

---

## 7. Security notes

- **Always verify the password before calling the SDK.** The SDK scores typing, not identity.
- **Demo mode off in production.** It enables one-click confirmation and on-screen codes.
- **No built-in rate limiting.** Set it at your proxy (Step 7 above).
- **A denied user sees their own telemetry.** With demo mode off, per-key baseline timings are hidden from them, because those would help an impostor copy a rhythm.
- **Pasted or autofilled passwords aren't accepted for scoring.** The user is asked to retype, so a copied password can't skip the check.
- **Typing data is personal data.** Timings are stored per user; treat the database accordingly and back it up securely.
- **Behavioural scores are a signal, not proof.** Keep a second factor for step-ups.

---

## 8. Tests, layout, troubleshooting

```bash
pytest                 # 28 tests
```

```
sekeyure/        SDK: engine, models, risk logic, settings, storage
client/          Browser capture script (plain JavaScript)
demo_app/        FastAPI reference server, one-time codes, JWT sessions
frontend/        React app: login, enrollment, telemetry dashboard
examples/        Minimal and FastAPI integration examples
tests/           Unit and API tests, plus a simulated-user generator
docs/            Architecture, privacy and decision notes
```

| Problem | Fix |
|---|---|
| Enrollment keeps rejecting samples | Type the password in one go, without Backspace, paste or autofill. |
| "Length mismatch" | The password length changed. Reset the profile and enroll again. |
| Genuine logins often ask for confirmation | Raise `RISK_ALLOW_MAX`, or lower `IFOREST_WEIGHT`, from the dashboard. The profile also tightens as samples grow. |
| Dashboard settings are read-only | The server isn't in demo mode (`SEKEYURE_DEMO_MODE=1`). |
| `pip install git+...` fails | Make sure the packaging commit is pushed; older commits lack the packaging fix. |
| Login works locally but not on the host | Use HTTPS, and check `docker compose logs`. |