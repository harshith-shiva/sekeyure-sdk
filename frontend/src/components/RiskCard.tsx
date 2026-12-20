import React from "react";
import { ShieldCheck, ShieldAlert, AlertTriangle, Info } from "lucide-react";

interface RiskCardProps {
  decision: "allow" | "step_up" | "deny" | "skip";
  risk?: number;
  score?: number;
  phase?: string;
  reasons?: string[];
  signals?: Record<string, any>;
  skipReason?: string;
  limits?: { allow: number; deny: number };
}

export const RiskCard: React.FC<RiskCardProps> = ({
  decision,
  risk = 0,
  phase = "gaussian",
  reasons = [],
  signals,
  skipReason,
  limits = { allow: 0.35, deny: 0.65 },
}) => {
  const riskPct = Math.round(risk * 100);

  // Configuration thresholds for display:
  // allow: < 35%, step-up: 35-64%, deny: >= 65%
  let badgeColor = "bg-emerald-500 text-white";
  let badgeText = "ALLOW";
  let icon = <ShieldCheck className="w-6 h-6 text-emerald-600" />;

  if (decision === "step_up") {
    badgeColor = "bg-amber-500 text-white";
    badgeText = "STEP-UP CHALLENGE REQUIRED";
    icon = <AlertTriangle className="w-6 h-6 text-amber-600" />;
  } else if (decision === "deny") {
    badgeColor = "bg-hazard text-white";
    badgeText = "AUTHENTICATION DENIED";
    icon = <ShieldAlert className="w-6 h-6 text-hazard" />;
  } else if (decision === "skip") {
    badgeColor = "bg-zinc-600 text-white";
    badgeText = "CHECK SKIPPED (FAIL-OPEN)";
    icon = <Info className="w-6 h-6 text-zinc-600" />;
  }

  return (
    <div className="bg-parchment-50 border border-instrument rounded-lg p-5 shadow-instrument">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-instrument pb-4 mb-4">
        <div className="flex items-center space-x-3">
          <div className="p-2 rounded bg-parchment-200 border border-instrument">
            {icon}
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <span className={`text-xs font-mono font-bold px-2 py-0.5 rounded tracking-wider ${badgeColor}`}>
                {badgeText}
              </span>
              <span className="text-xs font-mono uppercase bg-parchment-200 px-2 py-0.5 rounded text-muted border border-instrument">
                PHASE: {phase}
              </span>
            </div>
            <h3 className="font-serif font-bold text-lg text-ink mt-0.5">
              Behavioural Telemetry Evaluation
            </h3>
          </div>
        </div>

        {decision !== "skip" && (
          <div className="flex items-baseline space-x-2">
            <span className="text-xs font-mono text-muted uppercase">ANOMALY RISK:</span>
            <span className="text-2xl font-mono font-bold text-ink">
              {riskPct}%
            </span>
          </div>
        )}
      </div>

      {/* Risk Gauge Bar */}
      {decision !== "skip" && (
        <div className="mb-4">
          <div className="flex justify-between text-[11px] font-mono text-muted mb-1">
            <span>allow below {Math.round(limits.allow * 100)}%</span>
            <span>deny from {Math.round(limits.deny * 100)}%</span>
          </div>
          <div className="w-full h-3 bg-parchment-200 rounded-full overflow-hidden p-0.5 border border-instrument relative">
            {/* Guide markers */}
            <div className="absolute top-0 bottom-0 w-px bg-amber-400 z-10" style={{ left: `${limits.allow * 100}%` }} />
            <div className="absolute top-0 bottom-0 w-px bg-red-400 z-10" style={{ left: `${limits.deny * 100}%` }} />
            <div
              style={{ width: `${Math.min(100, Math.max(2, riskPct))}%` }}
              className={`h-full rounded-full transition-all duration-500 ${
                decision === "allow"
                  ? "bg-emerald-500"
                  : decision === "step_up"
                  ? "bg-amber-500"
                  : "bg-hazard"
              }`}
            />
          </div>
        </div>
      )}

      {/* Signals Breakdown */}
      {signals && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-4 bg-parchment-200/60 p-3 rounded border border-instrument font-mono text-xs">
          <div>
            <span className="text-muted block text-[10px]">MODEL SCORE</span>
            <span className="font-bold text-ink">{signals.score ?? "N/A"}</span>
          </div>
          <div>
            <span className="text-muted block text-[10px]">AR SPEED RISK</span>
            <span className="font-bold text-ink">{signals.ar_risk ?? "0.0"}</span>
          </div>
          <div>
            <span className="text-muted block text-[10px]">CONTROL CHART</span>
            <span className="font-bold text-ink">{signals.chart_risk ?? "0.0"}</span>
          </div>
          <div>
            <span className="text-muted block text-[10px]">OUTLIERS</span>
            <span className="font-bold text-ink">{signals.outlier_count ?? 0}</span>
          </div>
        </div>
      )}

      {/* Decision Explanations */}
      {reasons.length > 0 && (
        <div className="space-y-1">
          <span className="text-xs font-mono text-muted uppercase tracking-wider block mb-1">
            EXPLANATORY FACTORS (POSITIONS ONLY, NEVER CHARACTERS):
          </span>
          <ul className="space-y-1">
            {reasons.map((r, i) => (
              <li key={i} className="text-xs font-mono text-ink/90 flex items-start space-x-2">
                <span className="text-hazard font-bold">›</span>
                <span>{r}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {skipReason && (
        <p className="text-xs font-mono text-muted mt-2">
          Notice: Authenticated via password-only fallback ({skipReason}).
        </p>
      )}
    </div>
  );
};
