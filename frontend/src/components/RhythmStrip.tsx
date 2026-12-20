import React from "react";
import { CapturePayload } from "../client/sekeyure-client";

interface RhythmStripProps {
  payload: CapturePayload | null;
  outlierPositions?: number[];
}

export const RhythmStrip: React.FC<RhythmStripProps> = ({ payload, outlierPositions = [] }) => {
  if (!payload || payload.events.length === 0) {
    return (
      <div className="bg-panel-dark border border-panel-border rounded p-4 text-center">
        <div className="text-xs font-mono text-zinc-400 uppercase tracking-widest mb-1">
          LIVE BEHAVIOURAL RHYTHM STRIP
        </div>
        <p className="text-xs font-mono text-zinc-500">
          Awaiting input — rhythm telemetry will render dynamically as you type
        </p>
      </div>
    );
  }

  const events = payload.events;
  const holds = events.map((e) => Math.round(e.up - e.down));
  const maxHold = Math.max(...holds, 120);

  return (
    <div className="bg-panel-dark border border-panel-border rounded p-4 shadow-panel">
      <div className="flex items-center justify-between border-b border-panel-border/80 pb-2 mb-3">
        <div className="flex items-center space-x-2">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-xs font-mono uppercase tracking-wider text-zinc-300 font-semibold">
            BEHAVIOURAL RHYTHM TELEMETRY
          </span>
        </div>
        <div className="text-xs font-mono text-zinc-400">
          {events.length} KEYS // {payload.meta.duration_ms} ms DURATION
        </div>
      </div>

      <div className="overflow-x-auto pb-2">
        <div className="flex items-end space-x-2 min-w-max pt-4 px-1">
          {events.map((e, idx) => {
            const holdMs = Math.round(e.up - e.down);
            const heightPercent = Math.min(100, Math.max(15, (holdMs / maxHold) * 80));
            const isOutlier = outlierPositions.includes(idx);

            // Inter-key flight to next key
            let flightMs: number | null = null;
            if (idx < events.length - 1) {
              flightMs = Math.round(events[idx + 1].down - e.down);
            }

            return (
              <div key={idx} className="flex items-end space-x-1">
                {/* Hold Bar Column */}
                <div className="flex flex-col items-center">
                  <span className="text-[10px] font-mono text-zinc-400 mb-1">
                    {holdMs}ms
                  </span>
                  <div
                    style={{ height: `${heightPercent}px` }}
                    className={`w-9 rounded-t transition-all duration-200 flex items-center justify-center ${
                      isOutlier
                        ? "bg-hazard text-white ring-1 ring-hazard"
                        : "bg-zinc-700 hover:bg-zinc-600 text-zinc-300"
                    }`}
                  >
                    <span className="text-[9px] font-mono opacity-80">HOLD</span>
                  </div>
                  <div className="text-[10px] font-mono text-zinc-400 mt-1 border-t border-zinc-700 w-full text-center pt-0.5">
                    pos {idx + 1}
                  </div>
                </div>

                {/* Gap / Flight to next key */}
                {flightMs !== null && (
                  <div className="flex flex-col items-center justify-center pb-5">
                    <span className="text-[9px] font-mono text-zinc-400 mb-0.5">
                      {flightMs}ms
                    </span>
                    <div className="w-6 h-px bg-zinc-600 border-t border-dashed border-zinc-500" />
                    <span className="text-[8px] font-mono text-zinc-500">dd</span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-2 pt-2 border-t border-panel-border/60 flex items-center justify-between text-[11px] font-mono text-zinc-400">
        <span>* Measured relative to down[0]. Key identities & characters strictly suppressed (P1).</span>
        {outlierPositions.length > 0 && (
          <span className="text-hazard font-semibold">
            ▲ Outlier rhythms on key positions: {outlierPositions.map(p => p + 1).join(", ")}
          </span>
        )}
      </div>
    </div>
  );
};
