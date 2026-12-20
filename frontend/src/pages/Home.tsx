import React from "react";
import { Link } from "react-router-dom";
import { ShieldCheck, UserPlus, LogIn, Lock, EyeOff, Cpu } from "lucide-react";

export const Home: React.FC = () => {
  return (
    <div className="max-w-4xl mx-auto py-12 px-4 space-y-12">
      {/* Hero Header */}
      <div className="border border-instrument bg-parchment-50 p-8 sm:p-12 rounded-lg shadow-instrument relative overflow-hidden">
        <div className="absolute top-0 right-0 p-4 font-mono text-[11px] text-muted tracking-widest border-l border-b border-instrument bg-parchment-200/50">
          SYS REF: SDK-2026-V1
        </div>

        <div className="inline-flex items-center space-x-2 px-2.5 py-1 rounded bg-parchment-200 text-ink/80 text-xs font-mono mb-6 border border-instrument">
          <ShieldCheck className="w-4 h-4 text-emerald-600" />
          <span>ZERO-KNOWLEDGE BEHAVIOURAL TELEMETRY</span>
        </div>

        <h1 className="font-serif text-3xl sm:text-5xl font-bold tracking-tight text-ink max-w-2xl leading-tight">
          Password-field behavioural authentication.
        </h1>

        <p className="mt-4 text-base sm:text-lg text-ink/80 max-w-2xl leading-relaxed">
          When you type your password or PIN, Sekeyure measures <em>how</em> you type, never <em>what</em> you type, scoring your keystroke flight and hold rhythm against your per-user behavioural model.
        </p>

        {/* Clear Action Paths */}
        <div className="mt-8 pt-8 border-t border-instrument grid sm:grid-cols-2 gap-4">
          <Link
            to="/register"
            className="p-5 rounded-md border-2 border-ink bg-ink text-parchment-50 hover:bg-ink-deep hover:border-hazard transition-all group flex items-start space-x-4 shadow-md"
          >
            <div className="p-2.5 rounded bg-zinc-800 text-emerald-400 group-hover:bg-hazard group-hover:text-white transition-colors">
              <UserPlus className="w-6 h-6" />
            </div>
            <div>
              <span className="font-serif font-bold text-lg block text-white group-hover:text-hazard transition-colors">
                I'm new, register
              </span>
              <span className="text-xs font-mono text-zinc-300 block mt-1">
                Collect 20 clean samples to calibrate your baseline rhythm.
              </span>
            </div>
          </Link>

          <Link
            to="/login"
            className="p-5 rounded-md border-2 border-instrument bg-parchment-100 hover:border-ink hover:bg-parchment-200 transition-all group flex items-start space-x-4 shadow-instrument"
          >
            <div className="p-2.5 rounded bg-parchment-300 text-ink group-hover:bg-ink group-hover:text-parchment-50 transition-colors">
              <LogIn className="w-6 h-6" />
            </div>
            <div>
              <span className="font-serif font-bold text-lg block text-ink">
                I'm back, sign in
              </span>
              <span className="text-xs font-mono text-muted block mt-1">
                Authenticate with single-stroke behavioural rhythm scoring.
              </span>
            </div>
          </Link>
        </div>
      </div>

      {/* Scientific Invariants & Instrument Details */}
      <div className="grid sm:grid-cols-3 gap-4">
        <div className="border border-instrument bg-parchment-50 p-5 rounded shadow-instrument">
          <div className="w-8 h-8 rounded bg-parchment-200 border border-instrument flex items-center justify-center text-ink mb-3">
            <EyeOff className="w-4 h-4 text-emerald-700" />
          </div>
          <h3 className="font-serif font-bold text-base text-ink mb-1">
            Privacy Invariants
          </h3>
          <p className="text-xs font-mono text-muted leading-relaxed">
            The server never logs, receives, or stores key identities, keyCodes, or characters. Captures contain only relative millisecond durations.
          </p>
        </div>

        <div className="border border-instrument bg-parchment-50 p-5 rounded shadow-instrument">
          <div className="w-8 h-8 rounded bg-parchment-200 border border-instrument flex items-center justify-center text-ink mb-3">
            <Cpu className="w-4 h-4 text-hazard" />
          </div>
          <h3 className="font-serif font-bold text-base text-ink mb-1">
            Predictive Analytics
          </h3>
          <p className="text-xs font-mono text-muted leading-relaxed">
            Combines Ledoit-Wolf shrinkage, Leave-One-Out monotone calibration, EWMA control charts, and AR(p) tempo forecasting.
          </p>
        </div>

        <div className="border border-instrument bg-parchment-50 p-5 rounded shadow-instrument">
          <div className="w-8 h-8 rounded bg-parchment-200 border border-instrument flex items-center justify-center text-ink mb-3">
            <Lock className="w-4 h-4 text-amber-600" />
          </div>
          <h3 className="font-serif font-bold text-base text-ink mb-1">
            Drift Adaptation
          </h3>
          <p className="text-xs font-mono text-muted leading-relaxed">
            Profile poisoning guard: low-confidence samples are stored only after you confirm the attempt was yours.
          </p>
        </div>
      </div>
    </div>
  );
};
