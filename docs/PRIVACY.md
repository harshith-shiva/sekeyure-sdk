# Sekeyure Privacy & Security Disclosure (docs/PRIVACY.md)

Sekeyure is designed under the principle of **Zero-Knowledge Behavioural Telemetry**. The SDK evaluates *how* a user types, never *what* they type.

---

## 1. Non-Negotiable Privacy Invariants

### Invariant P1: Key Identities are Never Received, Logged, or Stored
The server never receives `key`, `code`, `keyCode`, or character data.
- The browser capture library strips key identity locally upon physical keyup.
- Server-side Pydantic models enforce `extra="forbid"`. Any payload containing unexpected fields returns an immediate HTTP 422 Unprocessable Entity error.

### Invariant P2: Relative Timings Only (No Wall-Clock Client Timestamps)
Client timestamps are relative to the first keydown of that typing entry:
$$t^{\text{down}}_0 = 0.0\text{ ms}$$
No physical wall-clock time, time zone, or system clock information is transmitted in the capture payload.

### Invariant P3: Ephemeral Raw Events
Raw capture payloads are discarded immediately after feature extraction. Only the extracted numerical vector, tempo scalar, and derived covariance statistics are stored.

### Invariant P4: The SDK Never Sees Passwords
Password verification is decoupled from the SDK. In the demo application, bcrypt verifies the password *before* the SDK is invoked. The SDK receives numerical timings only.

### Invariant P5: Scoped Focus-Only Listeners
The browser capture module attaches strictly to the specified HTMLInputElement while focused. It never attaches listeners to `document` or `window`. Listeners are detached on blur and destroyed on unmount.

---

## 2. Telemetry Schema Audit

### What is Transmitted
```json
{
  "events": [
    { "down": 0.0, "up": 82.4 },
    { "down": 150.1, "up": 228.3 }
  ],
  "meta": {
    "n": 2,
    "duration_ms": 228.3,
    "client_version": "0.1.0",
    "timer_resolution_ms": 0.1,
    "invalid_reasons": []
  }
}
```

### What is Never Transmitted
- ❌ Key names (`"a"`, `"Enter"`, `"Backspace"`)
- ❌ Physical key codes (`"KeyA"`, `"Digit1"`)
- ❌ Virtual key codes (`65`, `13`)
- ❌ Client system wall-clock dates or times
- ❌ IP or geolocation data inside the capture model

---

## 3. Honest Privacy Disclosure: Password Length

> **Important Disclosure:**
> The length of the canonical feature vector reveals the number of characters $N$ in the user's password or PIN:
> $$\text{dimension} = 4N - 3 \implies N = \frac{\text{dimension} + 3}{4}$$
> 
> For example:
> - An 8-character password produces a 29-dimension vector.
> - A 4-digit PIN produces a 13-dimension vector.
> 
> While the characters themselves remain entirely private and mathematically unrecoverable from the timings, an administrator or adversary with database read access can infer the length of the enrolled credential. In high-security banking environments, fixed-length PINs or minimum password policies (e.g. 12+ characters) reduce the variance of this side information.

---

## 4. Security Invariants (S1 - S6)

- **S1**: The SDK is invoked strictly after bcrypt password verification. An incorrect password returns HTTP 401 `invalid_credentials` and touches zero SDK tables.
- **S2**: The `user_id` passed to the SDK is an internal UUID, never the user's plaintext username.
- **S3**: A single odd sample or length mismatch returns `skip` and never resets or deletes a profile. Profiles can only be reset via an explicit call to `reset_profile(user_id)`.
- **S4**: Profile poisoning defense: low-confidence samples are staged in `pending_samples` and only stored after second-factor OTP confirmation.
- **S5**: Fail-open design: if an unhandled SDK exception occurs, the system logs the error and gracefully falls back to password-only authentication (`decision: "skip"`).
- **S6 (removed)**: The app no longer rate limits. Do it at your reverse proxy before exposing it publicly.
