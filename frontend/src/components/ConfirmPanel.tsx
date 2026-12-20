import React, { useState } from "react";
import { api, setToken, Challenge } from "../api/client";

interface Props {
  mode: "otp" | "click";
  decision?: string;
  scope: "full" | "telemetry";
  trialId?: string | null;
  challenge?: Challenge | null;
  onDone: (message: string) => void;
}

const button = "px-4 py-2 rounded bg-ink text-parchment-50 text-xs font-mono font-bold disabled:opacity-50";

/** "Was this you?" by one click (demo mode) or by one-time code. */
export const ConfirmPanel: React.FC<Props> = ({ mode, decision, scope, trialId, challenge: initial, onDone }) => {
  const [challenge, setChallenge] = useState<Challenge | null>(initial ?? null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!trialId && !challenge) return null;
  // A deny can't be overridden with a code, just as in a real app
  if (mode === "otp" && decision === "deny" && scope !== "full") return null;

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err: any) {
      const messages: Record<string, string> = {
        invalid_stepup_code: "That code isn’t right. Check it and try again.",
        code_expired: "That code has expired. Request a new one.",
      };
      setError(messages[err.message] ?? err.message);
      if (err.message === "code_expired") setChallenge(null);
    } finally {
      setBusy(false);
    }
  };

  const finish = (res: { token: string; stored: boolean }) => {
    setToken(res.token);
    onDone(res.stored ? "Confirmed. This attempt was added to your training data." : "Confirmed. You’re signed in; this attempt wasn’t added to training.");
  };

  return (
    <div className="bg-amber-50 border border-amber-300 rounded-lg p-4 space-y-3 text-xs font-mono text-amber-950">
      <p className="font-bold text-sm">Was this attempt really you?</p>
      {mode === "click" && trialId ? (
        <button className={button} disabled={busy} onClick={() => run(async () => finish(await api.confirmAttempt(trialId)))}>
          Yes, it was me. Use it for training
        </button>
      ) : challenge ? (
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => finish(await api.verifyStepUp(challenge.challenge_id, code)));
          }}
        >
          <p>
            {challenge.demo_code
              ? <>Demo mode, so here is your code: <strong className="text-sm">{challenge.demo_code}</strong></>
              : "Enter the 6-digit code we sent you."}
          </p>
          <div className="flex gap-2">
            <input
              aria-label="6-digit code"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              className="w-32 px-3 py-1.5 rounded border border-amber-300 bg-white text-center tracking-widest text-base"
            />
            <button className={button} disabled={busy || code.length !== 6}>Verify code</button>
          </div>
        </form>
      ) : (
        <button className={button} disabled={busy} onClick={() => run(async () => setChallenge(await api.requestCode(trialId!)))}>
          Send me a code
        </button>
      )}
      {error && <p role="alert" className="text-red-700">{error}</p>}
    </div>
  );
};
