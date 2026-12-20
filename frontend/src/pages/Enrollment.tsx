import React, { useState, useRef, useEffect } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, RotateCcw, AlertCircle, ArrowRight, Sparkles } from "lucide-react";
import { useSekeyure } from "../hooks/useSekeyure";
import { RhythmStrip } from "../components/RhythmStrip";
import { PayloadInspector } from "../components/PayloadInspector";
import { api, CapturePayload } from "../api/client";

export const Enrollment: React.FC = () => {
  const inputRef = useRef<HTMLInputElement>(null);

  const [username, setUsername] = useState(() => sessionStorage.getItem("enroll_username") || "");
  const [passwordInput, setPasswordInput] = useState("");
  const [collected, setCollected] = useState(() => Number(sessionStorage.getItem("enroll_collected")) || 0);
  const [needed, setNeeded] = useState(20);
  const [isComplete, setIsComplete] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error" | "info"; msg: string } | null>(null);
  const [lastPayload, setLastPayload] = useState<CapturePayload | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { getPayload, reset, settle } = useSekeyure(inputRef, {
    onInvalid: (reasons) => {
      if (reasons.includes("edit_keys")) {
        setFeedback({
          type: "error",
          msg: "You used backspace or edit keys. Retype it cleanly without edits.",
        });
      } else if (reasons.includes("paste")) {
        setFeedback({
          type: "error",
          msg: "Looks pasted. Type keys individually so rhythm can be measured.",
        });
      }
    },
  });

  const progressPercent = Math.min(100, Math.round((collected / needed) * 100));

  // Focus the password box once, if the username is already known
  useEffect(() => {
    if (username) inputRef.current?.focus();
  }, []);

  const handleKeyDown = async (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      if (isSubmitting || e.repeat) return;
      if (!username) {
        setFeedback({ type: "error", msg: "Please enter your enrolled username first." });
        return;
      }

      if (!passwordInput) {
        setFeedback({ type: "info", msg: "Please type your password." });
        return;
      }

      await submitSample();
    }
  };

  const submitSample = async () => {
    setIsSubmitting(true);
    await settle();
    const payload = getPayload();
    setLastPayload(payload);

    try {
      const res = await api.enrollSample(username, passwordInput, payload);
      if (res.accepted) {
        sessionStorage.setItem("enroll_collected", String(res.collected));
        setCollected(res.collected);
        setNeeded(res.needed);
        setFeedback({
          type: "success",
          msg: `Sample #${res.collected} accepted cleanly.`,
        });

        if (res.complete) {
          setIsComplete(true);
        }
      } else {
        // Plain language translation of reject reason
        let humanReason = res.reject_reason || "Invalid sample";
        if (humanReason === "paste") humanReason = "Looks pasted. Type naturally on your physical keyboard.";
        if (humanReason === "edit_keys") humanReason = "You used backspace. Please retype it cleanly in one flow.";
        if (humanReason === "too_short") humanReason = "Key count too short for enrolled password length.";
        if (humanReason === "length_mismatch") humanReason = "Key count does not match your password length.";
        if (humanReason === "autofill_speed") humanReason = "That was too fast to be human typing (autofill detected).";
        if (humanReason === "touch_device") humanReason = "Enrollment needs a physical keyboard.";

        setFeedback({
          type: "error",
          msg: humanReason,
        });
      }
    } catch (err: any) {
      if (err.message === "already_enrolled") {
        setIsComplete(true);
      } else if (err.message === "invalid_credentials") {
        setFeedback({ type: "error", msg: "Wrong password. Must match your registration password." });
      } else {
        setFeedback({ type: "error", msg: err.message || "Enrollment submission failed" });
      }
    } finally {
      setIsSubmitting(false);
      // Clear password field and reset capture for next stroke
      setPasswordInput("");
      reset();
      inputRef.current?.focus();
    }
  };

  return (
    <div className="max-w-2xl mx-auto py-10 px-4 space-y-6">
      {/* Progress Card */}
      <div className="bg-parchment-50 border border-instrument rounded-lg p-6 shadow-instrument">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-instrument pb-4 mb-6">
          <div>
            <div className="flex items-center space-x-2">
              <span className="text-xs font-mono font-bold uppercase bg-amber-100 text-amber-800 px-2 py-0.5 rounded border border-amber-300">
                CALIBRATION IN PROGRESS
              </span>
              <span className="text-xs font-mono text-muted">
                {collected} / {needed} SAMPLES
              </span>
            </div>
            <h2 className="font-serif font-bold text-2xl text-ink mt-1">
              Rhythm Profile Enrollment
            </h2>
          </div>

          {/* Progress Ring / Gauge */}
          <div className="flex items-center space-x-3 bg-parchment-200/80 px-4 py-2 rounded-full border border-instrument">
            <div className="relative w-10 h-10 flex items-center justify-center">
              <svg className="w-10 h-10 transform -rotate-90">
                <circle
                  cx="20"
                  cy="20"
                  r="16"
                  stroke="#E2DBD0"
                  strokeWidth="3.5"
                  fill="transparent"
                />
                <circle
                  cx="20"
                  cy="20"
                  r="16"
                  stroke="#10B981"
                  strokeWidth="3.5"
                  fill="transparent"
                  strokeDasharray={100}
                  strokeDashoffset={100 - progressPercent}
                  strokeLinecap="round"
                  className="transition-all duration-300"
                />
              </svg>
              <span className="absolute text-[10px] font-mono font-bold text-ink">
                {progressPercent}%
              </span>
            </div>
            <div>
              <span className="text-xs font-mono font-bold text-ink block">
                {collected} of {needed} clean samples
              </span>
              <span className="text-[10px] font-mono text-muted">
                {needed - collected} more required
              </span>
            </div>
          </div>
        </div>

        {/* Graduation State */}
        {isComplete ? (
          <div className="bg-emerald-50 border border-emerald-300 rounded-lg p-6 text-center space-y-4 animate-in zoom-in-95 duration-300">
            <div className="w-12 h-12 rounded-full bg-emerald-500 text-white flex items-center justify-center mx-auto shadow-md">
              <Sparkles className="w-6 h-6" />
            </div>
            <div>
              <h3 className="font-serif font-bold text-xl text-emerald-950">
                Profile Ready &amp; Calibrated
              </h3>
              <p className="text-xs font-mono text-emerald-800 max-w-md mx-auto mt-1 leading-relaxed">
                Your profile is trained. Sign in to see how each attempt is scored.
              </p>
            </div>
            <div className="pt-2">
              <Link
                to="/login"
                className="inline-flex items-center space-x-2 px-6 py-2.5 bg-ink text-parchment-50 font-mono text-xs font-bold rounded-md hover:bg-ink-deep transition-colors shadow-instrument"
              >
                <span>Continue to Sign In</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-mono text-muted mb-1 uppercase tracking-wider">
                Enrollment Username
              </label>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full px-3 py-1.5 bg-white border border-instrument rounded font-mono text-sm focus:outline-none focus:ring-2 focus:ring-ink"
                placeholder="Username you registered with"
              />
            </div>

            <div>
              <div className="flex justify-between items-baseline mb-1">
                <label className="block text-xs font-mono text-muted uppercase tracking-wider">
                  Type your password &amp; press Enter
                </label>
                <span className="text-[11px] font-mono text-muted italic">
                  "Type it like you do when you log in. Don't think about it."
                </span>
              </div>
              <input
                ref={inputRef}
                type="password"
                value={passwordInput}
                onChange={(e) => setPasswordInput(e.target.value)}
                onKeyDown={handleKeyDown}
                readOnly={isSubmitting}
                placeholder="Type password and hit Enter..."
                className="w-full px-4 py-3 bg-white border-2 border-instrument focus:border-ink rounded font-mono text-base tracking-widest focus:outline-none shadow-sm transition-colors"
                autoComplete="off"
              />
            </div>

            {/* aria-live Result Line */}
            <div aria-live="polite" className="min-h-[28px]">
              {feedback && (
                <div
                  className={`text-xs font-mono px-3 py-1.5 rounded flex items-center space-x-2 ${
                    feedback.type === "success"
                      ? "bg-emerald-100 text-emerald-900 border border-emerald-300"
                      : feedback.type === "error"
                      ? "bg-red-100 text-red-900 border border-red-300"
                      : "bg-parchment-200 text-ink border border-instrument"
                  }`}
                >
                  {feedback.type === "success" ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                  ) : (
                    <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
                  )}
                  <span>{feedback.msg}</span>
                </div>
              )}
            </div>

            <div className="flex items-center justify-between text-xs font-mono text-muted pt-2 border-t border-instrument">
              <span>Clears automatically after each Enter keydown.</span>
              <button
                type="button"
                onClick={() => {
                  setPasswordInput("");
                  reset();
                  setFeedback(null);
                  inputRef.current?.focus();
                }}
                className="flex items-center space-x-1 hover:text-ink text-[11px]"
              >
                <RotateCcw className="w-3 h-3" />
                <span>Reset current stroke</span>
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Live Behavioural Rhythm Strip */}
      <RhythmStrip payload={lastPayload} />

      {/* Privacy Payload Inspector */}
      <PayloadInspector payload={lastPayload} />
    </div>
  );
};
