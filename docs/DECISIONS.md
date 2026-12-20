# Architecture and Design Decisions (docs/DECISIONS.md)

This document records sensible defaults, design trade-offs, and decisions made when implementing the Sekeyure SDK according to the specification.

---

### D-01: Legacy Code Disposition
- **Decision:** Relocate the old developer-only `listener.py` to `tools/dev_listener.py` as a manual diagnostic utility.
- **Rationale:** Section 3 defect 21 specifies that `listener.py` hooks the entire keyboard system-wide, violating Privacy Invariant P5. It must never be imported in SDK production code. The browser capture module `client/sekeyure-client.js` is the production capture path.

### D-02: Units and Timings
- **Decision:** All timestamps and durations across the entire SDK pipeline (capture events, hold, dd, uu, ud, variance floors, statistics) are standardized to **milliseconds (`ms`) as floats**.
- **Rationale:** Defect 10 & 22 identify that second-based units caused near-zero eigenvalues and numerical instability with tiny regularizations like `1e-6`.

### D-03: Feature Representation and Views
- **Decision:** 
  - Feature extraction derives length $N$ strictly from the valid keystroke events (not `final_length` or caller-provided metadata).
  - Stored canonical feature vector: full 4-family vector $[ \text{hold} \mid \text{dd} \mid \text{uu} \mid \text{ud} ]$ of length $4N - 3$.
  - Gaussian independent view: $[ \text{hold} \mid \text{ud} ]$ of length $2N - 1$.
  - Isolation Forest view: full vector ($4N - 3$).
  - Derived views are projected on demand; only the full vector is stored in `samples.vector`.
- **Rationale:** Resolves Defect 5 (linear dependency $\text{ud} = \text{dd} - \text{hold}$ and $\text{uu} = \text{dd} + \text{hold}_{i+1} - \text{hold}_i$) preventing singular covariance matrices in Gaussian modeling.

### D-04: Gaussian Regularization and Monotone Calibration
- **Decision:**
  - Covariance estimation uses `sklearn.covariance.LedoitWolf` fitted on the independent view $(n, 2N-1)$.
  - A diagonal variance floor $\max(\sigma_j^2, \text{STD\_FLOOR\_MS}^2)$ with $\text{STD\_FLOOR\_MS} = 1.5\text{ ms}$ is enforced.
  - Variance inflation $\text{ENROLL\_VARIANCE\_INFLATION} = 1.3$ decays linearly to $1.0$ as sample count grows from 20 to 40.
  - Calibration: Leave-One-Out (LOO) distances are computed during training to find $d_{\text{med}}$ and $d_{\text{p95}}$. Monotone mapping:
    - $d \le d_{\text{med}} \implies 1.0 - 0.1 \times (d / d_{\text{med}})$
    - $d > d_{\text{med}} \implies 0.90 \times \exp\left( - a \cdot (d - d_{\text{med}}) \right)$, where $a = \ln(0.9 / 0.7) / \max(d_{\text{p95}} - d_{\text{med}}, 1e-4)$.
- **Rationale:** Solves Defect 14 & 22, guaranteeing genuine scores center around $\approx 0.90$ with p95 at $\approx 0.70$.

### D-05: Isolation Forest Calibration
- **Decision:**
  - 5-fold cross-validation on the training set generates out-of-fold raw anomaly scores (`decision_function`).
  - Median $a_{\text{med}}$ and 95th percentile $a_{\text{p95}}$ of the out-of-fold scores anchor the calibration mapping.
- **Rationale:** Solves Defect 12 & 15. Prevents in-sample optimistic calibration.

### D-06: Database Migration and Architecture
- **Decision:**
  - Evolve the existing `sekeyure.db` database schema without data loss:
    - `users` (profiles): add `vector_dim`, `created_at`, ensure `status` has values `'enrolling'`, `'active'`, `'locked'`.
    - `samples`: add `tempo REAL`, `source TEXT` (`'enroll' | 'auth' | 'stepup'`), index `(user_id, ts)`.
    - `authentication_results` / `score_history`: allow nullable `sample_id`, add `user_id`, `phase`, `risk`, `outlier_count`, `signals`, `stored`.
    - Add `pending_samples` (TTL 5 min) and `analytics_state`.
  - WAL mode enabled, `BEGIN IMMEDIATE` for read-modify-write transactions.
- **Rationale:** Conforms to Section 3 Defect 9, 18, and Section 11 specifications.

### D-07: Selective Enrollment and Drift Adaptation
- **Decision:**
  - Auto-storage occurs strictly when decision is `allow` and score meets `GAUSSIAN_STORE_THRESHOLD` (0.70) or `IFOREST_STORE_THRESHOLD` (0.80).
  - Samples in `step_up` are staged in `pending_samples`. When step-up succeeds and score $\ge \text{STEPUP\_STORE\_FLOOR}$ (0.40), the sample is committed with `source='stepup'`.
- **Rationale:** Conforms to Security Invariant S4 (poisoning guard) while enabling drift adaptation for genuine users.
