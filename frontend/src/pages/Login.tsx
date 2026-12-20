import React, { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { LogIn, ArrowRight, AlertCircle, Bot } from "lucide-react";
import { useSekeyure } from "../hooks/useSekeyure";
import { RhythmStrip } from "../components/RhythmStrip";
import { PayloadInspector } from "../components/PayloadInspector";
import { RiskCard } from "../components/RiskCard";
import { ConfirmPanel } from "../components/ConfirmPanel";
import { api, setToken, LoginResult, CapturePayload } from "../api/client";

interface LoginProps {
  onApiResponse?: (data: any) => void;
}

export const Login: React.FC<LoginProps> = ({ onApiResponse }) => {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [loginResult, setLoginResult] = useState<LoginResult | null>(null);
  const [confirmed, setConfirmed] = useState<string | null>(null);

  const { getPayload, reset, settle, latestPayload } = useSekeyure(inputRef);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoginResult(null);

    if (!username || !password) {
      setError("Please provide username and password");
      return;
    }

    if (isLoading) return;
    setIsLoading(true);
    setConfirmed(null);
    await settle();
    const capture = getPayload();

    try {
      const res = await api.login(username.trim(), password, capture);
      if (onApiResponse) onApiResponse(res);

      if (res.status === "enrollment_required") {
        sessionStorage.setItem("enroll_username", username.trim());
        sessionStorage.setItem("enroll_collected", String(res.collected ?? 0));
        navigate("/enroll");
        return;
      }
      if (res.status === "retype") {
        setError(res.message || "Type your password again.");
        return;
      }
      setLoginResult(res);
      if (res.token) setToken(res.token);
    } catch (err: any) {
      setError(err.message === "invalid_credentials" ? "Invalid username or password" : err.message || "Sign in failed");
    } finally {
      // Always start the next attempt from an empty box
      setPassword("");
      reset();
      setIsLoading(false);
      inputRef.current?.focus();
    }
  };

  // Bot automation replay action
  const handleReplayAsBot = async () => {
    if (!username || !password) {
      setError("Please enter username and password before running bot replay");
      return;
    }

    // Build constant-timing bot payload
    const N = password.length;
    const events = [];
    for (let i = 0; i < N; i++) {
      const down = i * 150.0;
      events.push({ down, up: down + 80.0 });
    }

    const botPayload: CapturePayload = {
      events,
      meta: {
        n: N,
        duration_ms: (N - 1) * 150.0 + 80.0,
        client_version: "0.1.0-bot",
        timer_resolution_ms: 0.1,
        invalid_reasons: [],
      },
    };

    setIsLoading(true);
    setError(null);
    try {
      const res = await api.login(username.trim(), password, botPayload);
      if (onApiResponse) onApiResponse(res);
      if (res.token) setToken(res.token);
      setLoginResult(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto py-10 px-4 space-y-6">
      {/* Login Box */}
      <div className="bg-parchment-50 border border-instrument rounded-lg p-6 sm:p-8 shadow-instrument">
        <div className="flex items-center justify-between border-b border-instrument pb-4 mb-6">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded bg-ink flex items-center justify-center text-parchment-50">
              <LogIn className="w-5 h-5" />
            </div>
            <div>
              <h2 className="font-serif font-bold text-2xl text-ink">
                Sign In
              </h2>
              <span className="text-xs font-mono text-muted uppercase tracking-wider">
                MEASURING FLIGHT &amp; HOLD RHYTHM
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={handleReplayAsBot}
            className="hidden sm:flex items-center space-x-1 px-2.5 py-1 text-xs font-mono rounded bg-hazard/10 border border-hazard/40 text-hazard hover:bg-hazard hover:text-white transition-colors"
            title="Demonstrate instant bot automation defense"
          >
            <Bot className="w-3.5 h-3.5" />
            <span>Replay as Bot</span>
          </button>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-xs font-mono p-3 rounded mb-6 flex items-start space-x-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-mono text-muted mb-1 uppercase tracking-wider">
              Username
            </label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-3 py-2 bg-white border border-instrument rounded font-mono text-sm focus:outline-none focus:ring-2 focus:ring-ink"
              placeholder="Username"
              autoFocus
            />
          </div>

          <div>
            <div className="flex justify-between items-baseline mb-1">
              <label className="block text-xs font-mono text-muted uppercase tracking-wider">
                Password
              </label>
              <span className="text-[11px] font-mono text-muted">
                Type naturally (never backspace)
              </span>
            </div>
            <input
              ref={inputRef}
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-4 py-2.5 bg-white border border-instrument rounded font-mono text-sm tracking-widest focus:outline-none focus:ring-2 focus:ring-ink"
              placeholder="••••••••"
              autoComplete="current-password"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full mt-4 py-2.5 px-4 bg-ink hover:bg-ink-deep text-parchment-50 font-mono text-xs font-bold rounded flex items-center justify-center space-x-2 transition-colors disabled:opacity-50"
          >
            <span>{isLoading ? "Authenticating Rhythm..." : "Sign In with Behavioural Telemetry"}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </form>
      </div>

      {/* Result Card if available */}
      {loginResult && loginResult.decision && (
        <div className="space-y-4 animate-in fade-in duration-200">
          <RiskCard
            decision={loginResult.decision}
            risk={loginResult.risk}
            score={loginResult.signals?.score}
            phase={loginResult.phase}
            reasons={loginResult.reasons}
            signals={loginResult.signals}
            skipReason={loginResult.skip_reason}
          />

          {confirmed ? (
            <p role="status" className="text-xs font-mono p-3 rounded bg-emerald-100 text-emerald-900">{confirmed}</p>
          ) : (
            <ConfirmPanel
              key={loginResult.trial_id ?? loginResult.challenge_id}
              mode={loginResult.confirm_mode ?? "otp"}
              decision={loginResult.decision}
              scope={loginResult.status === "ok" ? "full" : "telemetry"}
              trialId={loginResult.stored ? null : loginResult.trial_id}
              challenge={loginResult.challenge_id ? { challenge_id: loginResult.challenge_id, demo_code: loginResult.demo_code } : null}
              onDone={(msg) => {
                setConfirmed(msg);
                setLoginResult({ ...loginResult, status: "ok" });
              }}
            />
          )}

          <div className="text-center pt-2">
            <button
              type="button"
              onClick={() => navigate("/dashboard")}
              className="inline-flex items-center space-x-2 px-6 py-2.5 bg-ink hover:bg-ink-deep text-parchment-50 font-mono text-xs font-bold rounded shadow"
            >
              <span>See why in the telemetry dashboard</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Live Behavioural Rhythm Strip */}
      <RhythmStrip payload={latestPayload} />

      {/* Payload Inspector */}
      <PayloadInspector payload={latestPayload} />
    </div>
  );
};
