import React, { createContext, useContext } from "react";
import { Setting } from "../api/client";

export const SettingsContext = createContext<{
  settings: Setting[];
  draft: Record<string, unknown>;
  locked: boolean;
  change: (key: string, value: unknown) => void;
}>({ settings: [], draft: {}, locked: true, change: () => {} });

const Knob: React.FC<{ id: string }> = ({ id }) => {
  const { settings, draft, locked, change } = useContext(SettingsContext);
  const s = settings.find((x) => x.key === id);
  if (!s) return null;
  const value = (id in draft ? draft[id] ?? s.default : s.value) as string | number;
  const style = "w-24 px-2 py-1 rounded border border-instrument bg-white disabled:opacity-60";
  return (
    <label className="flex items-start gap-3">
      {id === "CONFIRM_MODE" ? (
        <select className={style} disabled={locked} value={value} onChange={(e) => change(id, e.target.value)}>
          <option value="otp">Code</option>
          <option value="click">Click</option>
        </select>
      ) : (
        <input
          type="number"
          className={style}
          disabled={locked}
          min={s.min}
          max={s.max}
          step={s.step}
          value={value}
          onChange={(e) => change(id, e.target.value === "" ? "" : Number(e.target.value))}
        />
      )}
      <span>
        <strong>{s.label}</strong>
        <span className="block text-muted">{s.help} Default {String(s.default)}.</span>
      </span>
    </label>
  );
};

export const Formula: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <pre className="bg-panel-dark text-emerald-300 rounded p-3 overflow-x-auto whitespace-pre-wrap leading-relaxed">{children}</pre>
);

interface CardProps {
  title: string;
  value?: string;
  effect?: string;
  settings?: string[];
  why?: React.ReactNode;
  children: React.ReactNode;
}

/** One metric: its value, what it added to risk, the maths, the reason, and its settings. */
export const Card: React.FC<CardProps> = ({ title, value, effect, settings, why, children }) => (
  <section className="bg-parchment-50 border border-instrument rounded-lg p-5 shadow-instrument text-xs font-mono space-y-3">
    <header className="flex flex-wrap items-baseline justify-between gap-2">
      <h3 className="font-serif font-bold text-lg text-ink">{title}</h3>
      {value && <span className="text-2xl font-bold">{value}</span>}
    </header>
    {effect && <p className="font-bold">{effect}</p>}
    {children}
    {why && <p className="text-ink/80 leading-relaxed"><strong>Why it’s calculated this way: </strong>{why}</p>}
    {settings && (
      <details>
        <summary className="cursor-pointer font-bold">Configure</summary>
        <div className="mt-3 space-y-3">{settings.map((k) => <Knob key={k} id={k} />)}</div>
      </details>
    )}
  </section>
);
