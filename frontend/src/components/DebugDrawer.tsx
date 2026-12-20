import React from "react";
import { X, Bot, Terminal, Code2 } from "lucide-react";

interface DebugDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  lastApiResponse: any;
  onReplayAsBot?: () => void;
  outlierPositions?: number[];
  passwordLength?: number;
}

export const DebugDrawer: React.FC<DebugDrawerProps> = ({
  isOpen,
  onClose,
  lastApiResponse,
  onReplayAsBot,
  outlierPositions = [],
  passwordLength = 8,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-y-0 right-0 z-50 w-full sm:w-[480px] bg-panel-dark border-l border-panel-border text-zinc-200 shadow-2xl flex flex-col animate-in slide-in-from-right duration-200">
      {/* Header */}
      <div className="p-4 border-b border-panel-border flex items-center justify-between bg-zinc-950">
        <div className="flex items-center space-x-2">
          <Terminal className="w-5 h-5 text-hazard" />
          <div>
            <h3 className="font-mono font-bold text-sm tracking-wide text-white">
              DEBUG TELEMETRY DRAWER
            </h3>
            <span className="text-[10px] font-mono text-zinc-400">
              ACTIVATED VIA ?debug=1 OR HEADER TOGGLE
            </span>
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1 rounded text-zinc-400 hover:text-white hover:bg-zinc-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-6">
        {/* Outlier Positions Heat Strip */}
        <div>
          <span className="text-xs font-mono uppercase text-zinc-400 block mb-2 font-semibold">
            OUTLIER POSITION HEAT STRIP (|z| &gt; 2.5)
          </span>
          <div className="grid grid-cols-8 gap-1.5 p-3 bg-zinc-900 border border-zinc-800 rounded">
            {Array.from({ length: Math.max(passwordLength, 8) }).map((_, i) => {
              const isOutlier = outlierPositions.includes(i);
              return (
                <div
                  key={i}
                  className={`flex flex-col items-center justify-center p-2 rounded border text-center transition-colors ${
                    isOutlier
                      ? "bg-hazard/20 border-hazard text-hazard font-bold"
                      : "bg-zinc-800/80 border-zinc-700 text-zinc-400"
                  }`}
                >
                  <span className="text-[9px] font-mono">#{i + 1}</span>
                  <span className="text-xs font-mono font-bold">
                    {isOutlier ? "▲" : "•"}
                  </span>
                </div>
              );
            })}
          </div>
          <span className="text-[10px] font-mono text-zinc-400 mt-1 block">
            * Positions only. Keystroke identity is never known or revealed.
          </span>
        </div>

        {/* Live Bot Simulation Button */}
        {onReplayAsBot && (
          <div className="p-4 rounded border border-hazard/40 bg-hazard/10 space-y-2">
            <div className="flex items-center space-x-2 text-hazard font-mono text-xs font-bold">
              <Bot className="w-4 h-4" />
              <span>TEST BOT AUTOMATION DEFENSE</span>
            </div>
            <p className="text-xs font-mono text-zinc-300 leading-relaxed">
              Submits synthetic events with constant 80.0ms holds (CV &lt; 0.02) to verify the automation heuristic forces instant HTTP 200 deny.
            </p>
            <button
              type="button"
              onClick={onReplayAsBot}
              className="w-full py-2 px-3 rounded bg-hazard hover:bg-hazard-hover text-white text-xs font-mono font-bold flex items-center justify-center space-x-1.5 transition-colors shadow"
            >
              <Bot className="w-4 h-4" />
              <span>REPLAY LOGIN AS CONSTANT-TIMING BOT</span>
            </button>
          </div>
        )}

        {/* Full Raw API Response JSON */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-mono uppercase text-zinc-400 font-semibold flex items-center space-x-1.5">
              <Code2 className="w-4 h-4 text-emerald-400" />
              <span>LATEST SERVER RESPONSE JSON</span>
            </span>
          </div>
          <pre className="text-xs font-mono bg-zinc-950 p-3 rounded border border-zinc-800 overflow-x-auto text-emerald-300 max-h-72 leading-relaxed">
            {lastApiResponse
              ? JSON.stringify(lastApiResponse, null, 2)
              : "// No server response recorded in this session"}
          </pre>
        </div>
      </div>
    </div>
  );
};
