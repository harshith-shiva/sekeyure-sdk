import { CapturePayload } from "../client/sekeyure-client";
export type { CapturePayload };

const TOKEN_KEY = "sekeyure_auth_token";

export interface RegisterResult {
  needed: number;
  collected: number;
}

export interface EnrollSampleResult {
  accepted: boolean;
  reject_reason: string | null;
  collected: number;
  needed: number;
  complete: boolean;
}

export interface Challenge {
  challenge_id: string;
  demo_code?: string;
}

export interface LoginResult extends Partial<Challenge> {
  status: "ok" | "enrollment_required" | "step_up_required" | "denied" | "retype";
  decision?: "allow" | "step_up" | "deny" | "skip";
  token?: string;
  risk?: number;
  phase?: string;
  signals?: Record<string, any>;
  reasons?: string[];
  message?: string;
  confirm_mode?: "otp" | "click";
  trial_id?: string | null;
  stored?: boolean;
  collected?: number;
  needed?: number;
  skip_reason?: string;
}

export interface StepUpResult {
  status: "ok";
  token: string;
  stored: boolean;
}

export interface Feature {
  family: "hold" | "dd" | "uu" | "ud";
  pos: number;
  value: number;
  mean: number;
  std: number;
  z: number;
  outlier: boolean;
  if_delta: number | null;
}

export interface Attempt {
  id: number;
  ts: number;
  phase: string;
  decision: "allow" | "step_up" | "deny";
  reasons: string[];
  stored: boolean;
  confirmed?: boolean;
  store_note: string;
  trial_id: string | null;
  samples_used: number;
  thresholds: { allow_max: number; deny_min: number; store: number };
  gaussian: { score: number; distance: number; d_med: number; d_p95: number; n: number; dim: number };
  iforest: null | { score: number; raw: number; s_med: number; s_p05: number; dim: number };
  combined: { score: number; weight_iforest: number };
  ar: any;
  chart: any;
  outlier: { count: number; dim: number; z_limit: number; norm: number; risk: number; positions: number[] };
  bot: { flag: boolean; hold_cv: number; cv_limit: number };
  risk: {
    total: number;
    contributions: { model: number; ar: number; chart: number; outlier: number };
    weights: { ar: number; chart: number; outlier: number };
  };
  features: Feature[];
}

export interface Setting {
  key: string;
  label: string;
  value: number | string;
  default: number | string;
  min?: number;
  max?: number;
  step?: number;
  help: string;
}

export interface InsightsData {
  phase: "enrolling" | "gaussian" | "iforest";
  status: string;
  collected: number;
  needed: number;
  iforest_min: number;
  window: number;
  retrain_every: number;
  sources: Record<string, number>;
  history: Array<Record<string, any>>;
  attempts: Attempt[];
  tempo: { series: number[]; forecast: { next: number; lo: number; hi: number } | null; ar_order: number | null };
  drift: { magnitude: number; alpha: number; diff_norm: number; base_norm: number };
  settings: Setting[];
  access: {
    scope: "full" | "telemetry";
    can_tune: boolean;
    details_hidden: boolean;
    confirm_mode: "otp" | "click";
    dev_tools: boolean;
  };
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
  window.dispatchEvent(new Event("sekeyure-auth"));
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event("sekeyure-auth"));
}

export function tokenScope(): "full" | "telemetry" | null {
  const token = getToken();
  if (!token) return null;
  try {
    const claims = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return claims.exp * 1000 > Date.now() ? claims.scope ?? "full" : null;
  } catch {
    return null;
  }
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> || {}),
  };

  const token = getToken();
  if (token && !headers["Authorization"]) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(endpoint, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let errorDetail = res.statusText;
    try {
      const data = await res.json();
      if (data.detail) errorDetail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore
    }
    const err = new Error(errorDetail);
    (err as any).status = res.status;
    throw err;
  }

  return res.json();
}

export const api = {
  health: () => request<{ ok: boolean }>("/api/health"),

  register: (username: string, password: string) =>
    request<RegisterResult>("/api/register", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  enrollSample: (username: string, password: string, capture: CapturePayload) =>
    request<EnrollSampleResult>("/api/enroll/sample", {
      method: "POST",
      body: JSON.stringify({ username, password, capture }),
    }),

  login: (username: string, password: string, capture: CapturePayload) =>
    request<LoginResult>("/api/login", {
      method: "POST",
      body: JSON.stringify({ username, password, capture }),
    }),

  verifyStepUp: (challenge_id: string, code: string) =>
    request<StepUpResult>("/api/step-up/verify", {
      method: "POST",
      body: JSON.stringify({ challenge_id, code }),
    }),

  getInsights: () => request<InsightsData>("/api/me/insights"),

  requestCode: (trial_id: string) =>
    request<Challenge>("/api/attempts/request-code", { method: "POST", body: JSON.stringify({ trial_id }) }),

  confirmAttempt: (trial_id: string) =>
    request<StepUpResult>("/api/attempts/confirm", { method: "POST", body: JSON.stringify({ trial_id }) }),

  saveSettings: (changes: Record<string, unknown>) =>
    request<{ status: string }>("/api/me/settings", { method: "PUT", body: JSON.stringify({ changes }) }),

  resetProfile: () =>
    request<{ status: string; message: string }>("/api/dev/reset-profile", {
      method: "POST",
    }),

  deleteUser: () =>
    request<{ status: string }>("/api/dev/user", {
      method: "DELETE",
    }),
};
