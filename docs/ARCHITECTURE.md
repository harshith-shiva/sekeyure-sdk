# Sekeyure Architectural Blueprint (docs/ARCHITECTURE.md)

Sekeyure is a password-field behavioural authentication SDK. When a user enters their credentials, Sekeyure measures *how* they type, never *what* they type, and scores that rhythm against a per-user statistical and machine learning model.

---

## 1. System Topology & Layers

The codebase is organized into strictly decoupled, uni-directional dependency layers:

```
Config  ───>  Schemas  ───>  Pure Math Modules  ───>  Store (SQLite)  ───>  Pipeline / Engine  ───>  Demo Backend  ───>  Frontend
                             - features.py                                  (SekeyureEngine)        (FastAPI)            (Vite/React)
                             - gaussian.py
                             - iforest.py
                             - analytics/
                             - risk_engine.py
```

### Dependency Rules
- **Pure Math Modules**: `gaussian.py`, `iforest.py`, `analytics/ewma.py`, `analytics/ar_model.py`, and `risk_engine.py` are strictly pure functions and classes. They depend only on NumPy / SciPy / scikit-learn and `config.py`. They contain **zero** database, network, or web framework imports.
- **Store Layer (`sekeyure/store.py`)**: Centralizes all SQLite access with WAL mode, context-managed connections, versioned schema migrations, and `BEGIN IMMEDIATE` transactions for read-modify-write safety.
- **Pipeline Orchestrator (`sekeyure/pipeline.py`)**: Exports `SekeyureEngine` managing enrollment, authentication, selective storage, and step-up sample confirmation.
- **Demo Application (`demo_app/`)**: Consumes `SekeyureEngine` as a real-world banking or enterprise portal would: verifies passwords with bcrypt *before* invoking behavioural telemetry, issues JWT sessions, and issues full or restricted (telemetry-only) sessions.

---

## 2. Keystroke Mechanics & Feature Geometry

### 2.1 Raw Event Capture Contract
Client keystrokes are paired by physical key identity inside the browser capture module (`client/sekeyure-client.js`) and emitted without key identifiers:

$$\text{events} = \left[ \{ \text{down}: t^{\text{down}}_i, \text{up}: t^{\text{up}}_i \} \right]_{i=0}^{N-1}$$

Timestamps are normalized relative to the initial keydown: $t^{\text{down}}_0 = 0.0\text{ ms}$.

### 2.2 Canonical Full Vector ($4N - 3$)
For $N$ keystrokes, the server extracts four timing families:
1. **Hold Times** ($N$ dimensions): $\text{hold}_i = t^{\text{up}}_i - t^{\text{down}}_i \quad (i = 0 \dots N-1)$
2. **Down-to-Down Intervals** ($N-1$ dimensions): $\text{dd}_i = t^{\text{down}}_{i+1} - t^{\text{down}}_i \quad (i = 0 \dots N-2)$
3. **Up-to-Up Intervals** ($N-1$ dimensions): $\text{uu}_i = t^{\text{up}}_{i+1} - t^{\text{up}}_i \quad (i = 0 \dots N-2)$
4. **Up-to-Down Flight Intervals** ($N-1$ dimensions): $\text{ud}_i = t^{\text{down}}_{i+1} - t^{\text{up}}_i \quad (i = 0 \dots N-2)$

$$\vec{v}_{\text{full}} = \left[ \text{hold} \mid \text{dd} \mid \text{uu} \mid \text{ud} \right] \in \mathbb{R}^{4N - 3}$$

### 2.3 Independent Feature View ($2N - 1$)
The full 4-family representation contains exact linear dependencies:
$$\text{ud}_i = \text{dd}_i - \text{hold}_i$$
$$\text{uu}_i = \text{dd}_i + \text{hold}_{i+1} - \text{hold}_i$$

Because of this algebraic redundancy, the true rank of the timing manifold is $2N - 1$. Applying sample covariance inversion to the full vector results in exact singularity. Sekeyure resolves this by projecting to the linearly independent view:
$$\vec{v}_{\text{indep}} = \left[ \text{hold} \mid \text{ud} \right] \in \mathbb{R}^{2N - 1}$$

---

## 3. Statistical Modeling & Calibration

### 3.1 Gaussian Modeling with Ledoit-Wolf Shrinkage
For early user profiles with sample size $n \approx 20$ and feature dimensionality $d = 2N - 1$ (e.g. $d = 15$ for an 8-char password), empirical sample covariance matrices are ill-conditioned. 

Sekeyure applies:
1. **Ledoit-Wolf Shrinkage**: Pulls the empirical covariance toward an isotropic target matrix:
   $$\hat{\Sigma}_{\text{shrunk}} = (1 - \hat{\delta}) \hat{\Sigma} + \hat{\delta} \mu I$$
2. **Variance Floor**: Diagonal elements are clamped to $\sigma_j^2 \ge \text{STD\_FLOOR\_MS}^2$ ($\text{STD\_FLOOR\_MS} = 1.5\text{ ms}$).
3. **Decaying Variance Inflation**: For newly enrolled users ($20 \le n < 40$), variance is scaled by an inflation factor decaying from $1.3$ to $1.0$ to compensate for single-sitting enrollment rigidity.
4. **Precision Matrix Calculation**: $P = \hat{\Sigma}_{\text{shrunk}}^{-1}$ via Moore-Penrose pseudo-inverse.

### 3.2 Monotone Leave-One-Out (LOO) Calibration
Raw Mahalanobis distance $d(x, \mu) = \sqrt{(x - \mu)^T P (x - \mu)}$ scales with $\sqrt{d}$ and differs per user. To avoid arbitrary heuristic cutoffs, the model computes leave-one-out distances during training:
$$d_{\text{med}} = \text{median}(d_{\text{loo}}), \quad d_{\text{p95}} = \text{percentile}(d_{\text{loo}}, 95)$$

The calibrated score $s \in [0.0, 1.0]$ is computed via a monotone mapping:
$$s(d) = \begin{cases} 
1.0 - 0.10 \cdot \left(\frac{d}{d_{\text{med}}}\right) & \text{if } d \le d_{\text{med}} \\
0.90 \cdot \exp\left( - \frac{\ln(0.9/0.7)}{d_{\text{p95}} - d_{\text{med}}} \cdot (d - d_{\text{med}}) \right) & \text{if } d > d_{\text{med}}
\end{cases}$$
This mathematically anchors genuine median scores to $\approx 0.90$ and 95th-percentile bounds to $\approx 0.70$.

### 3.3 Isolation Forest Phase ($n \ge 50$)
When stored clean samples reach 50, Sekeyure activates an Isolation Forest on the full vector ($4N - 3$). The decision function is calibrated using 5-fold cross-validation out-of-fold scores to prevent optimistic in-sample bias.

---

## 4. Predictive Analytics & Risk Engine

### 4.1 EWMA Drift Tracking & Control Chart
- **Vector Drift Tracker**: Maintains EWMA ($\alpha = 0.1$) of the feature vector across stored samples.
- **Score Control Chart**: Monitors sustained score erosion over time:
  $$z_t = \lambda s_t + (1 - \lambda) z_{t-1}, \quad z_0 = \mu_0$$
  $$\text{LCL}_t = \mu_0 - L \sigma_0 \sqrt{ \frac{\lambda}{2 - \lambda} \left(1 - (1 - \lambda)^{2t}\right) }$$
  Trips when $z_t < \text{LCL}_t$. If sustained for $\ge 5$ logins with step-ups passed, triggers `suggest_refresh: true`.

### 4.2 Autoregressive Tempo Modeling (AR(p))
- Series: $\text{tempo} = \ln(\text{total\_entry\_ms})$ of stored samples.
- Fitted using `numpy.linalg.lstsq` with order $p \in [1, 3]$ selected via Akaike Information Criterion (AIC).
- Generates one-step forecast $\hat{y}$ with residual std $\sigma_r$, outputting anomaly risk:
  $$\text{ar\_risk} = \text{clip}\left(\frac{|z_{\text{ar}}| - 2}{2}, 0, 1\right), \quad z_{\text{ar}} = \frac{y - \hat{y}}{\sigma_r}$$

### 4.3 Honest Note on Login-Index Time Series
Typing tempo is indexed by discrete **login order index**, not physical wall-clock time. Logins occur irregularly (hours or days apart). While AR assumes equidistant sampling, empirical testing confirms login-order modeling captures typist momentum and fatigue without requiring wall-clock tracking (protecting Invariant P2).

---

## 5. Risk Calculation & Store Policy

```
model_risk   = 1 - score
outlier_risk = clip((outlier_count / dim) / 0.25, 0, 1)
risk = clip( model_risk + 0.25*ar_risk + 0.25*chart_risk + 0.15*outlier_risk, 0, 1 )
```

- $\text{risk} < 0.35 \implies \text{allow}$
- $0.35 \le \text{risk} < 0.65 \implies \text{step\_up}$
- $\text{risk} \ge 0.65 \implies \text{deny}$
- **Bot heuristic**: Hold CV $< 0.02$ or identical flight intervals forces $\text{deny}$.

### Selective Storage (Poisoning Guard S4)
Samples are stored automatically *only* when decision is `allow` and score meets store threshold (0.70 Gaussian / 0.80 iforest). Borderline samples trigger `step_up` and are stored only after second-factor confirmation, enabling genuine drift adaptation while locking out impostors.

---

## 6. Extension Seams (Out of Scope for this brief)
- `TrainingDispatcher`: interface ready for RabbitMQ / Celery asynchronous workers.
- `pending_samples`: interface ready for Redis TTL store.
- Rate limiter: clean interface ready for distributed Redis token bucket.
