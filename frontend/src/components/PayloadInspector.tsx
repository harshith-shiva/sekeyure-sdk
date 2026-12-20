import React, { useState } from "react";
import { ChevronDown, ChevronRight, Eye, ShieldCheck, Copy, Check } from "lucide-react";
import { CapturePayload } from "../client/sekeyure-client";

interface PayloadInspectorProps {
  payload: CapturePayload | null;
}

export const PayloadInspector: React.FC<PayloadInspectorProps> = ({ payload }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  const formattedJson = payload ? JSON.stringify(payload, null, 2) : "{\n  \"events\": [],\n  \"meta\": {}\n}";

  const handleCopy = () => {
    navigator.clipboard.writeText(formattedJson);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="border border-instrument bg-parchment-50 rounded shadow-instrument overflow-hidden">
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-full px-4 py-2.5 flex items-center justify-between text-left hover:bg-parchment-200/50 transition-colors"
      >
        <div className="flex items-center space-x-2">
          <Eye className="w-4 h-4 text-ink/70" />
          <span className="text-xs font-mono font-semibold tracking-wider text-ink uppercase">
            PAYLOAD INSPECTOR (PRIVACY VERIFICATION)
          </span>
          <span className="text-[10px] bg-emerald-100 text-emerald-800 font-mono px-1.5 py-0.5 rounded border border-emerald-300">
            P1 ENFORCED
          </span>
        </div>
        <div className="flex items-center space-x-2 text-xs font-mono text-muted">
          <span>{payload ? `${payload.events.length} events` : "idle"}</span>
          {isOpen ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
        </div>
      </button>

      {isOpen && (
        <div className="border-t border-instrument bg-panel-dark text-zinc-300 p-4">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center space-x-1.5 text-xs font-mono text-emerald-400">
              <ShieldCheck className="w-4 h-4" />
              <span>Verify with your own eyes: zero characters, keys, or keyCode fields.</span>
            </div>
            <button
              type="button"
              onClick={handleCopy}
              className="flex items-center space-x-1 text-xs font-mono text-zinc-400 hover:text-white px-2 py-1 rounded bg-zinc-800 border border-zinc-700"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copied ? "Copied" : "Copy JSON"}</span>
            </button>
          </div>

          <pre className="text-xs font-mono bg-zinc-950 p-3 rounded border border-zinc-800 overflow-x-auto text-emerald-300 max-h-56 leading-relaxed">
            {formattedJson}
          </pre>

          <p className="mt-2 text-[11px] font-mono text-zinc-400">
            Schema requires extra="forbid". Any rogue attribute like "key" or "code" causes HTTP 422 immediately.
          </p>
        </div>
      )}
    </div>
  );
};
