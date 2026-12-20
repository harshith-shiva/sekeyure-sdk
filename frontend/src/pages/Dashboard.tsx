import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart,
  ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, clearToken, tokenScope, Attempt, Feature, InsightsData } from "../api/client";
import { Card, Formula, SettingsContext } from "../components/Explain";
import { ConfirmPanel } from "../components/ConfirmPanel";

const n = (v: number | null | undefined, d = 3) => (v == null ? "n/a" : v.toFixed(d));
const clip = (v: number) => Math.min(1, Math.max(0, v));
const WORDS = { allow: "Passed", step_up: "Needs confirmation", deny: "Failed" };
const TONE = { allow: "bg-emerald-600", step_up: "bg-amber-600", deny: "bg-red-600" };
const NAMES = { hold: "Hold of key", dd: "Press-to-press after key", uu: "Release-to-release after key", ud: "Gap after key" };

const verdict = (risk: number, a: Attempt) =>
  risk < a.thresholds.allow_max ? "pass" : risk < a.thresholds.deny_min ? "needs confirmation" : "fail";

const sentence = (f: Feature) =>
  `${NAMES[f.family]} ${f.pos}: ${f.value} ms, usually ${f.mean} ms (${f.z > 0 ? "+" : ""}${f.z}σ)`;

const Plot: React.FC<{ children: React.ReactElement }> = ({ children }) => (
  <div className="h-64 w-full"><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>
);
const axes = (domain?: [number | "auto", number | "auto"], key = "i") => [
  <CartesianGrid key="g" strokeDasharray="3 3" stroke="#E2DBD0" />,
  <XAxis key="x" dataKey={key} tick={{ fontSize: 11 }} />,
  <YAxis key="y" domain={domain} tick={{ fontSize: 11 }} />,
  <Tooltip key="t" />,
  <Legend key="l" />,
];

function Components({ a }: { a: Attempt }) {
  const { gaussian: g, iforest: f, combined, ar, chart, outlier, bot, risk } = a;
  const c = risk.contributions;
  const extra = c.ar + c.chart + c.outlier;
  const rate = Math.log(0.9 / 0.7);
  const w = combined.weight_iforest;
  return (
    <>
      <Card
        title="Total risk"
        value={n(risk.total)}
        effect={`${WORDS[a.decision]}: pass below ${a.thresholds.allow_max}, fail from ${a.thresholds.deny_min}`}
        settings={["RISK_ALLOW_MAX", "RISK_DENY_MIN"]}
        why="The rhythm mismatch is the base. The other three signals can only add to it, so a good speed or trend never hides a bad rhythm."
      >
        <Formula>{`risk = clip( (1 − S) + w_ar·r_ar + w_chart·r_chart + w_out·r_out , 0, 1 )
     = ${n(c.model)} + ${n(c.ar)} + ${n(c.chart)} + ${n(c.outlier)}
     = ${n(risk.total)}
To pass, S needed to be above ${n(1 - (a.thresholds.allow_max - extra))} (it was ${n(combined.score)}).`}</Formula>
      </Card>

      <Card
        title="Gaussian score"
        value={n(g.score)}
        effect={`${Math.round((1 - w) * 100)}% of the combined score. Alone it would ${verdict(clip(1 - g.score + extra), a)}.`}
        why="Measures the distance from your average while allowing for timings that naturally vary together. Ledoit-Wolf shrinkage keeps this stable with few samples, a 1.5 ms floor stops very steady keys dominating, and calibrating on left-out samples makes your typical login score about 0.90."
      >
        <Formula>{`x = your ${g.dim} hold and gap timings, μ and Σ = their mean and covariance (n=${g.n})
d = √((x−μ)ᵀ Σ⁻¹ (x−μ)) = ${n(g.distance, 2)}
typical d_med = ${n(g.d_med, 2)}, edge d_p95 = ${n(g.d_p95, 2)}
if d ≤ d_med:  S_G = 1 − 0.10·d/d_med
else:          S_G = 0.90·e^(−k(d−d_med)),  k = ln(0.90/0.70)/(d_p95−d_med) = ${n(rate / (g.d_p95 - g.d_med))}
S_G = ${n(g.score)}`}</Formula>
      </Card>

      <Card
        title="Isolation Forest score"
        value={f ? n(f.score) : "not active"}
        effect={f ? `${Math.round(w * 100)}% of the combined score. Alone it would ${verdict(clip(1 - f.score + extra), a)}.` : "Not enough stored samples yet, so it added nothing to this attempt."}
        settings={["IFOREST_MIN_SAMPLES", "IFOREST_WEIGHT"]}
        why="It splits your past logins with random cuts; an unusual attempt gets separated in fewer cuts. It makes no bell-curve assumption, so it can catch shapes the Gaussian misses. It needs more samples to be reliable, and its anchors come from data each fold didn’t train on."
      >
        {f && <Formula>{`E[h] = average cuts needed to isolate x (${f.dim} timings, 200 trees)
anomaly = 2^(−E[h]/c(n))        raw = 0.5 − anomaly = ${n(f.raw, 4)}
typical s_med = ${n(f.s_med, 4)}, edge s_p05 = ${n(f.s_p05, 4)}
if raw ≥ s_med: S_IF = 0.90 + min(0.10, 0.10·(raw−s_med)/(s_med−s_p05))
else:           S_IF = 0.90·e^(−k(s_med−raw)),  k = ln(0.90/0.70)/(s_med−s_p05)
S_IF = ${n(f.score)}`}</Formula>}
      </Card>

      <Card
        title="Combined model score"
        value={n(combined.score)}
        effect={`Adds 1 − S = ${n(c.model)} to risk.`}
        why="A weighted average leans on the forest while the Gaussian still steadies it. Before the forest is active, the Gaussian score is used on its own."
      >
        <Formula>{f
          ? `S = w·S_IF + (1−w)·S_G = ${n(w, 2)}×${n(f.score)} + ${n(1 - w, 2)}×${n(g.score)} = ${n(combined.score)}`
          : `S = S_G = ${n(combined.score)}`}</Formula>
      </Card>

      <Card
        title="Typing speed (AR forecast)"
        value={n(ar.risk, 2)}
        effect={`Added ${n(c.ar)} to risk.`}
        settings={["RISK_WEIGHT_AR", "AR_Z_FREE", "AR_Z_SPAN"]}
        why="Your overall speed moves over days, so it is compared with a forecast from your recent logins, not a fixed average. The logarithm makes a 10% change count the same for fast and slow typists."
      >
        {ar.active ? <Formula>{`y = ln(total ms) = ln(${n(ar.total_ms, 0)}) = ${n(ar.tempo)}
ŷ = β₀ + Σ βᵢ·y(t−i) = ${n(ar.forecast)}   (AR(${ar.order}), order picked by AIC = 2k + n·ln σ²)
β = [${ar.beta.map((b: number) => n(b, 2)).join(", ")}]
z = (y − ŷ)/σ = (${n(ar.tempo)} − ${n(ar.forecast)}) / ${n(ar.sigma)} = ${n(ar.z, 2)}
r_ar = clip((|z| − ${ar.z_free}) / ${ar.z_span}, 0, 1) = ${n(ar.risk, 2)}
added = ${risk.weights.ar} × ${n(ar.risk, 2)} = ${n(c.ar)}`}</Formula>
          : <p>Starts after {ar.min_history} stored samples (you had {ar.history}).</p>}
      </Card>

      <Card
        title="Score trend (EWMA control chart)"
        value={n(chart.risk, 2)}
        effect={`Added ${n(c.chart)} to risk.${chart.out_of_control ? " The trend is below its control limit." : ""}`}
        settings={["RISK_WEIGHT_CHART", "EWMA_LAMBDA", "CHART_L"]}
        why="One odd login barely moves a smoothed average, but several in a row do. Only accepted logins and this attempt are included, so rejected tries by someone else don’t count against you."
      >
        <Formula>{`z_t = λ·S + (1−λ)·z_(t−1) = ${chart.lambda}×${n(combined.score)} + ${n(1 - chart.lambda, 2)}×${n(chart.previous)} = ${n(chart.ewma)}
μ₀ = ${n(chart.mu0)}, σ₀ = ${n(chart.sigma0)}  (scores on left-out training samples)
LCL = μ₀ − L·σ₀·√(λ/(2−λ)·(1−(1−λ)^2t)) = ${n(chart.lcl)}   (L=${chart.L}, t=${chart.points})
r_chart = clip((μ₀ − z_t)/(μ₀ − LCL), 0, 1) = ${n(chart.risk, 2)}
added = ${risk.weights.chart} × ${n(chart.risk, 2)} = ${n(c.chart)}`}</Formula>
      </Card>

      <Card
        title="Outlier timings"
        value={String(outlier.count)}
        effect={`Added ${n(c.outlier)} to risk.${outlier.positions.length ? ` Keys ${outlier.positions.join(", ")}.` : ""}`}
        settings={["RISK_WEIGHT_OUTLIER", "OUTLIER_Z", "RISK_OUTLIER_NORM"]}
        why="An average score can hide one or two very wrong keys, so they are counted separately."
      >
        <Formula>{`outlier if |z| > ${outlier.z_limit}, where z = (x − μ)/σ
r_out = clip((${outlier.count}/${outlier.dim}) / ${outlier.norm}, 0, 1) = ${n(outlier.risk, 2)}
added = ${risk.weights.outlier} × ${n(outlier.risk, 2)} = ${n(c.outlier)}`}</Formula>
      </Card>

      <Card
        title="Bot check"
        value={bot.flag ? "automated" : "human"}
        effect={bot.flag ? "Overrides everything: risk is set to 1.0." : "Added nothing."}
        settings={["BOT_HOLD_CV_THRESHOLD"]}
        why="People never hold every key for exactly the same time or keep perfectly even spacing. Scripts do."
      >
        <Formula>{`CV = std(hold)/mean(hold) = ${n(bot.hold_cv, 4)}   flagged if below ${bot.cv_limit}, or all key spacings are identical`}</Formula>
      </Card>
    </>
  );
}

function Differences({ a }: { a: Attempt }) {
  const [all, setAll] = useState(false);
  const limit = a.outlier.z_limit;
  const rows = a.features.filter((f) => all || f.family === "hold" || f.family === "ud");
  const bars = Array.from({ length: a.features.filter((f) => f.family === "hold").length }, (_, i) => ({
    key: i + 1,
    "Hold z": a.features.find((f) => f.family === "hold" && f.pos === i + 1)?.z,
    "Gap z": a.features.find((f) => f.family === "ud" && f.pos === i + 1)?.z,
  }));
  return (
    <Card
      title="Where this attempt differed"
      why="Each timing is compared with your own average in units of your own spread, so a naturally variable key is judged more leniently. Positions are key numbers only; characters are never recorded."
    >
      <p>Bars show z for each key position. Beyond the dashed lines (±{limit}) counts as an outlier.</p>
      <Plot>
        <BarChart data={bars}>
          {axes(undefined, "key")}
          <ReferenceLine y={limit} stroke="#E54D2E" strokeDasharray="4 4" />
          <ReferenceLine y={-limit} stroke="#E54D2E" strokeDasharray="4 4" />
          <Bar dataKey="Hold z" fill="#18191D" />
          <Bar dataKey="Gap z" fill="#2563EB" />
        </BarChart>
      </Plot>
      <Formula>{`z = (this time − your average) / your spread
forest effect = raw(attempt with this one timing set to your average) − raw(attempt)
a positive effect means that timing made the forest more suspicious`}</Formula>
      <label className="flex gap-2"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Also show press-to-press and release-to-release timings (used by the forest only)</label>
      <div className="overflow-x-auto max-h-96">
        <table className="w-full text-left">
          <thead><tr>{["Timing", "This attempt", "Your average", "Spread", "z", "Forest effect"].map((h) => <th key={h} className="pr-3 py-1 sticky top-0 bg-parchment-50">{h}</th>)}</tr></thead>
          <tbody>
            {rows.map((f) => (
              <tr key={f.family + f.pos} className={Math.abs(f.z) > limit ? "bg-red-100" : ""}>
                <td className="pr-3 py-1">{NAMES[f.family]} {f.pos}</td>
                <td>{f.value} ms</td><td>{f.mean} ms</td><td>±{f.std}</td><td>{f.z}</td><td>{n(f.if_delta, 4)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export const Dashboard: React.FC = () => {
  const navigate = useNavigate();
  const [data, setData] = useState<InsightsData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [draft, setDraft] = useState<Record<string, unknown>>({});

  const signOut = () => { clearToken(); navigate("/login"); };

  const load = async () => {
    setError(null);
    try {
      setData(await api.getInsights());
    } catch (err: any) {
      if (err.status === 401) signOut();
      else setError(err.message || "Couldn’t load telemetry");
    }
  };

  useEffect(() => {
    if (!tokenScope()) signOut();
    else load();
  }, []);

  if (!data) {
    return (
      <div className="max-w-md mx-auto py-16 text-center font-mono text-xs space-y-3">
        <p>{error ?? "Loading telemetry…"}</p>
        {error && <button className="underline" onClick={load}>Try again</button>}
      </div>
    );
  }

  const { access, drift, tempo, history } = data;
  const a = data.attempts.find((x) => x.id === selected) ?? data.attempts[0];
  const limitScope = access.scope === "telemetry";

  const save = async (changes: Record<string, unknown>) => {
    setNotice(null);
    try {
      await api.saveSettings(changes);
      setDraft({});
      await load();
      setNotice("Settings saved. They apply from your next sign-in attempt.");
    } catch (err: any) {
      setNotice(err.message);
    }
  };

  const devAction = async (question: string, action: () => Promise<unknown>, after: () => void) => {
    if (!confirm(question)) return;
    try {
      await action();
      after();
    } catch (err: any) {
      setNotice(err.message);
    }
  };

  const phases = [
    { id: "enrolling", name: "1. Enrolling", text: `Collecting your first ${data.needed} samples.` },
    { id: "gaussian", name: "2. Gaussian", text: `Gaussian only, until ${data.iforest_min} stored samples.` },
    { id: "iforest", name: "3. Combined", text: "Isolation Forest and Gaussian together." },
  ];
  const worst = a ? [...a.features].sort((x, y) => Math.abs(y.z) - Math.abs(x.z)).slice(0, 3) : [];
  const tempoRows: Array<Record<string, number>> = tempo.series.map((t, i) => ({ i: i + 1, Tempo: t }));
  if (tempo.forecast) tempoRows.push({ i: tempoRows.length + 1, Forecast: tempo.forecast.next });

  return (
    <SettingsContext.Provider value={{ settings: data.settings, draft, locked: !access.can_tune, change: (k, v) => setDraft((d) => ({ ...d, [k]: v })) }}>
      <div className="max-w-5xl mx-auto py-8 px-4 space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-serif font-bold text-3xl">Telemetry dashboard</h1>
          <div className="flex gap-3 text-xs font-mono">
            <button className="underline" onClick={load}>Refresh</button>
            <Link className="underline" to="/login">Try signing in again</Link>
          </div>
        </header>

        {limitScope && (
          <p className="p-3 rounded border border-amber-300 bg-amber-50 text-xs font-mono">
            You’re not signed in: your last attempt didn’t pass. This limited session shows your telemetry.
            {access.details_hidden && " Per-key timings are hidden on this server until you pass."}
          </p>
        )}
        {!access.can_tune && <p className="text-xs font-mono text-muted">Settings are read-only: this server isn’t in demo mode.</p>}
        {notice && <p role="status" className="p-3 rounded bg-ink text-parchment-50 text-xs font-mono">{notice}</p>}

        <ol className="grid sm:grid-cols-3 gap-2 text-xs font-mono">
          {phases.map((p) => (
            <li key={p.id} aria-current={p.id === data.phase ? "step" : undefined}
              className={`p-3 rounded border ${p.id === data.phase ? "border-ink bg-ink text-parchment-50" : "border-instrument bg-parchment-50"}`}>
              <strong className="block">{p.name}{p.id === data.phase ? " (you are here)" : ""}</strong>{p.text}
            </li>
          ))}
        </ol>

        {!a ? (
          <Card title="No scored attempts yet">
            <p>You have {data.collected} of {data.needed} samples. <Link className="underline" to={data.status === "active" ? "/login" : "/enroll"}>{data.status === "active" ? "Sign in" : "Continue enrollment"}</Link> and the explanation appears here.</p>
          </Card>
        ) : (
          <>
            <Card title={data.attempts[0] === a ? "Your last attempt" : "Earlier attempt"} value={n(a.risk.total, 2)}>
              <select aria-label="Choose attempt" className="px-2 py-1 rounded border border-instrument bg-white" value={a.id} onChange={(e) => setSelected(Number(e.target.value))}>
                {data.attempts.map((x, i) => (
                  <option key={x.id} value={x.id}>{i === 0 ? "Latest: " : ""}{new Date(x.ts * 1000).toLocaleString()} · {WORDS[x.decision]}</option>
                ))}
              </select>
              <p><span className={`px-2 py-1 rounded text-white font-bold ${TONE[a.decision]}`}>{WORDS[a.decision]}</span></p>
              <ul className="list-disc pl-5 space-y-1">{a.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
              {worst.length > 0 && (
                <div><strong>Biggest differences from your usual typing</strong>
                  <ul className="list-disc pl-5">{worst.map((f) => <li key={f.family + f.pos}>{sentence(f)}</li>)}</ul></div>
              )}
              <p>{a.store_note}.</p>
              {!a.stored && !a.confirmed && (
                <ConfirmPanel key={a.id + access.confirm_mode} mode={access.confirm_mode} decision={a.decision} scope={access.scope} trialId={a.trial_id}
                  onDone={(msg) => { setNotice(msg); load(); }} />
              )}
            </Card>
            <Components a={a} />
            {a.features.length > 0 && <Differences key={a.id} a={a} />}
          </>
        )}

        <Card title="Scores over time" why="Seeing both models beside their blend shows which one objected. The smoothed line reveals drift that single points hide."
          settings={["GAUSSIAN_STORE_THRESHOLD", "IFOREST_STORE_THRESHOLD"]}>
          <p>Higher is closer to you. EWMA is the smoothed combined score (z_t = λS + (1−λ)z_(t−1)); it matters when it drops below the LCL line.</p>
          <Plot>
            <LineChart data={history}>
              {axes([0, 1])}
              <Line dataKey="gaussian" name="Gaussian" stroke="#2563EB" />
              <Line dataKey="iforest" name="Forest" stroke="#9333EA" />
              <Line dataKey="score" name="Combined" stroke="#18191D" strokeWidth={2} />
              <Line dataKey="ewma" name="EWMA" stroke="#10B981" dot={false} />
              <Line dataKey="lcl" name="LCL" stroke="#E54D2E" strokeDasharray="4 4" dot={false} />
            </LineChart>
          </Plot>
        </Card>

        <Card title="What made up each risk" why="Stacking the four parts shows at a glance what pushed an attempt over a line.">
          <p>Each bar is one attempt; its height is the sum before capping at 1. Dashed lines are the current allow and deny limits.</p>
          <Plot>
            <ComposedChart data={history}>
              {axes([0, "auto"])}
              <Bar stackId="r" dataKey="c_model" name="Rhythm (1−S)" fill="#18191D" />
              <Bar stackId="r" dataKey="c_ar" name="Speed" fill="#2563EB" />
              <Bar stackId="r" dataKey="c_chart" name="Trend" fill="#10B981" />
              <Bar stackId="r" dataKey="c_outlier" name="Outliers" fill="#F59E0B" />
              {["RISK_ALLOW_MAX", "RISK_DENY_MIN"].map((k) => (
                <ReferenceLine key={k} y={Number(data.settings.find((s) => s.key === k)?.value)} stroke="#E54D2E" strokeDasharray="4 4" />
              ))}
            </ComposedChart>
          </Plot>
        </Card>

        <Card title="Typing speed over time" why="It shows the series the AR forecast learns from and where it expects your next login.">
          <p>tempo = ln(total entry ms) for stored samples; lower is faster. The shaded band is forecast ± 1.96σ, where about 95% of your logins should fall.</p>
          <Plot>
            <LineChart data={tempoRows}>
              {axes(["auto", "auto"])}
              {tempo.forecast && <ReferenceArea y1={tempo.forecast.lo} y2={tempo.forecast.hi} fill="#10B981" fillOpacity={0.12} ifOverflow="extendDomain" />}
              <Line dataKey="Tempo" stroke="#2563EB" />
              <Line dataKey="Forecast" stroke="#10B981" />
            </LineChart>
          </Plot>
        </Card>

        <Card title="Profile drift" value={`${(drift.magnitude * 100).toFixed(1)}%`} effect="Information only: drift adds nothing to the risk score."
          why="A slow average of your stored timings, compared with where you started, shows long-term change without reacting to one login.">
          <Formula>{`m = α·x + (1−α)·m, over learned logins (α = ${drift.alpha})
drift = ‖m − baseline‖ / ‖baseline‖ = ${n(drift.diff_norm, 1)} / ${n(drift.base_norm, 1)} = ${n(drift.magnitude, 4)}`}</Formula>
        </Card>

        <Card title="Training data and learning" value={String(data.collected)} settings={["CONFIRM_MODE", "STEPUP_STORE_FLOOR"]}
          why="Learning only from strong passes and confirmed attempts lets your profile follow you without learning from strangers.">
          <p>Stored samples by source: {Object.entries(data.sources).map(([k, v]) => `${({ enroll: "enrollment", auth: "automatic", stepup: "confirmed" } as Record<string, string>)[k] ?? k} ${v}`).join(", ") || "none"}.</p>
          <p>Models train on the newest {data.window} samples, again every {data.retrain_every} automatic ones and after every confirmation.</p>
          {access.can_tune && <button className="underline" onClick={() => save(Object.fromEntries(data.settings.map((s) => [s.key, null])))}>Restore all default settings</button>}
        </Card>

        {access.dev_tools && !limitScope && (
          <div className="flex flex-wrap gap-4 text-xs font-mono">
            <button className="underline" onClick={() => devAction("Erase your rhythm profile and enroll again?", api.resetProfile, () => { sessionStorage.removeItem("enroll_collected"); navigate("/enroll"); })}>Reset rhythm profile</button>
            <button className="underline text-red-700" onClick={() => devAction("Delete your account permanently?", api.deleteUser, () => { clearToken(); navigate("/"); })}>Delete account</button>
          </div>
        )}

        {Object.keys(draft).length > 0 && (
          <div className="sticky bottom-3 flex items-center justify-between gap-3 p-3 rounded bg-ink text-parchment-50 text-xs font-mono shadow-panel">
            <span>{Object.keys(draft).length} unsaved setting(s)</span>
            <span className="flex gap-4">
              <button onClick={() => setDraft({})}>Discard</button>
              <button className="font-bold underline" onClick={() => save(draft)}>Save settings</button>
            </span>
          </div>
        )}
      </div>
    </SettingsContext.Provider>
  );
};
