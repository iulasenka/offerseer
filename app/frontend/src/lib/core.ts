/**
 * Talking to the local core (Python, on 127.0.0.1).
 * In the app window, the Go shell (Wails) tells us the core's port and per-launch token.
 * In browser-only development (make dev-web), they come from Vite env variables.
 */

export type CoreConnection = { baseUrl: string; token: string };

let connection: Promise<CoreConnection> | null = null;

type WailsApp = { CoreConnection: () => Promise<CoreConnection> };

/** Methods the Go shell exposes (see app/app.go), present only inside the app window. */
function wailsApp(): WailsApp | undefined {
  return (window as unknown as { go?: { main?: { App?: WailsApp } } }).go?.main?.App;
}

async function resolveConnection(): Promise<CoreConnection> {
  const shell = wailsApp();
  if (shell) return shell.CoreConnection();
  const baseUrl = import.meta.env.VITE_CORE_URL as string | undefined;
  const token = import.meta.env.VITE_CORE_TOKEN as string | undefined;
  if (!baseUrl || !token) {
    throw new Error("Core connection not configured. Start the UI with `make dev` or `make dev-web`.");
  }
  return { baseUrl, token };
}

export function getConnection(): Promise<CoreConnection> {
  connection ??= resolveConnection().catch((err) => {
    connection = null; // allow a retry
    throw err;
  });
  return connection;
}

/** Tests only: forget the cached connection. */
export function resetConnectionForTests(): void {
  connection = null;
}

export class CoreError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** Turn FastAPI error details (a string, or a list of validation errors) into one readable sentence. */
export function describeError(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String(detail.message);
  if (Array.isArray(detail)) {
    return detail
      .map((d) => String((d as { msg?: string }).msg ?? d).replace(/^Value error, /, ""))
      .join("; ");
  }
  return JSON.stringify(detail);
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const { baseUrl, token } = await getConnection();
  const res = await fetch(baseUrl + path, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new CoreError(describeError(detail), res.status);
  }
  return res;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await request(path, init);
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export async function apiText(path: string): Promise<string> {
  return (await request(path)).text();
}

export type Profile = "compute" | "light";

export type Settings = {
  version: string;
  schema_version: number;
  data_dir: string;
  db_path: string;
  device: {
    id: string;
    name: string;
    profile: Profile;
    detected_profile: Profile;
    profile_override: Profile | null;
  };
  hardware: { os: string; ram_gb: number; gpu: string | null };
  keyring: { backend: string; available: boolean };
};

export type KeyringTest = { backend: string; available: boolean; ok: boolean; error: string | null };

export const coreApi = {
  settings: () => api<Settings>("/api/settings"),
  setProfile: (profile_override: Profile | null) =>
    api<{ profile: Profile; profile_override: Profile | null }>("/api/settings/device-profile", {
      method: "PUT",
      body: JSON.stringify({ profile_override }),
    }),
  keyringTest: () => api<KeyringTest>("/api/settings/keyring-test", { method: "POST" }),
};

// ------------------------------------------------------------------ applications (Stage 1)

export type Channel = "job_board" | "company_site" | "referral" | "recruiter" | "network";
export type WorkMode = "onsite" | "hybrid" | "remote";
export type RecruiterType = "in_house" | "agency";
export type MoveKind = "forward" | "accept" | "pause" | "close" | "resume" | "reopen";

export const CHANNEL_LABEL: Record<Channel, string> = {
  job_board: "Job board",
  company_site: "Company website",
  referral: "Referral",
  recruiter: "Recruiter",
  network: "Network",
};

export type ApplicationSummary = {
  id: string;
  company: string;
  company_disclosed: boolean;
  role_title: string;
  channel: Channel;
  via: string | null;
  location: string | null;
  work_mode: WorkMode | null;
  current_stage: string;
  closed_from_stage: string | null;
  furthest_stage: string;
  applied_on: string | null;
  last_activity_at: string | null;
  created_at: string;
};

export type ApplicationFields = {
  company: string | null;
  role_title: string;
  channel: Channel;
  job_board: string | null;
  referrer_name: string | null;
  recruiter_name: string | null;
  recruiter_organisation: string | null;
  recruiter_type: RecruiterType | null;
  client_disclosed: boolean;
  location: string | null;
  work_mode: WorkMode | null;
  job_url: string | null;
  salary_min: number | null;
  salary_max: number | null;
  notes: string | null;
  applied_on: string | null;
};

export type ApplicationCreate = ApplicationFields & { stage: string; stage_on: string | null };

export type TimelineItem =
  | {
      kind: "stage";
      id: string;
      occurred_at: string;
      from_stage: string | null;
      to_stage: string;
      source: "you" | "timer" | "email" | "seed";
      is_correction: boolean;
      note: string | null;
    }
  | { kind: "note"; id: string; occurred_at: string; text: string }
  | {
      kind: "email";
      id: string;
      occurred_at: string;
      subject: string | null;
      from: string | null;
      label: EmailLabel;
      method: "rule" | "learned" | "llm" | "you";
      stage_event_id: string | null;
      gmail_url: string | null;
    };

export type ApplicationDetail = ApplicationSummary & {
  fields: ApplicationFields;
  allowed_moves: { to: string; kind: MoveKind }[];
  timeline: TimelineItem[];
};

export type Suggestions = {
  companies: string[];
  referrers: string[];
  recruiters: { name: string; organisation: string | null }[];
  job_boards: string[];
};

export type DuplicateGroup = {
  ids: string[];
  keep: string;
  reasons: string[];
  applications: ApplicationSummary[];
};

export type Ghosting = { after_apply_days: number; after_interview_days: number };

export type MoveRequest = { to_stage: string; occurred_on?: string | null; note?: string | null; correction?: boolean };

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

export const applicationsApi = {
  list: () => api<{ applications: ApplicationSummary[]; newly_ghosted: number }>("/api/applications"),
  get: (id: string) => api<ApplicationDetail>(`/api/applications/${encodeURIComponent(id)}`),
  create: (body: ApplicationCreate) => api<ApplicationDetail>("/api/applications", json("POST", body)),
  update: (id: string, body: ApplicationFields) =>
    api<ApplicationDetail>(`/api/applications/${encodeURIComponent(id)}`, json("PUT", body)),
  remove: (id: string) => api<void>(`/api/applications/${encodeURIComponent(id)}`, { method: "DELETE" }),
  move: (id: string, body: MoveRequest) =>
    api<ApplicationDetail>(`/api/applications/${encodeURIComponent(id)}/moves`, json("POST", body)),
  addNote: (id: string, text: string, occurred_on?: string | null) =>
    api<ApplicationDetail>(`/api/applications/${encodeURIComponent(id)}/notes`, json("POST", { text, occurred_on })),
  deleteNote: (id: string, noteId: string) =>
    api<ApplicationDetail>(`/api/applications/${encodeURIComponent(id)}/notes/${encodeURIComponent(noteId)}`, {
      method: "DELETE",
    }),
  suggestions: () => api<Suggestions>("/api/applications/suggestions"),
  exportCsv: () => apiText("/api/applications/export.csv"),
  duplicates: () => api<{ groups: DuplicateGroup[] }>("/api/applications/duplicates"),
  notDuplicates: (ids: string[]) =>
    api<{ groups: DuplicateGroup[] }>("/api/applications/not-duplicates", json("POST", { ids })),
  merge: (keepId: string, body: { merge_ids: string[]; company?: string | null; role_title?: string | null }) =>
    api<ApplicationDetail & { hidden_events: number }>(
      `/api/applications/${encodeURIComponent(keepId)}/merge`,
      json("POST", body),
    ),
  getGhosting: () => api<Ghosting>("/api/settings/ghosting"),
  setGhosting: (body: Ghosting) => api<Ghosting>("/api/settings/ghosting", json("PUT", body)),
};

// ------------------------------------------------------------------ Gmail (Stage 2)

export type GmailRules = {
  since: string;
  from_hiring_systems: boolean;
  keywords: boolean;
  label: string | null;
  skip_promotions: boolean;
  custom_query: string | null;
};

export type GmailConnection = {
  account: string;
  status: "setup" | "connected" | "needs_reconnect" | "disconnected";
  rules: GmailRules;
  query: string | null;
  email_count: number;
  last_check_at: string | null;
  last_success_at: string | null;
  last_message_at: string | null;
  auth_failures: number;
  broken_since: string | null;
  last_error: string | null;
  last_error_at: string | null;
};

export type GmailStatus = {
  keyring_available: boolean;
  connection: GmailConnection | null;
  progress: { running: boolean; phase: string | null; total: number; done: number; started_at: string | null };
  next_check_at: string | null;
  history: { at: string; event: string; detail: string | null }[];
};

export type GmailPreview = {
  query: string;
  count: number;
  newest: { subject: string | null; from_name: string | null; from_addr: string | null; sent_at: string | null }[];
};

const post = (body?: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body ?? {}) });

export const gmailApi = {
  status: () => api<GmailStatus>("/api/gmail/status"),
  test: (address: string, app_password: string) =>
    api<{ ok: boolean; account: string }>("/api/gmail/test", post({ address, app_password })),
  connect: (address: string, app_password: string) =>
    api<GmailStatus>("/api/gmail/connect", post({ address, app_password })),
  preview: (rules?: GmailRules) => api<GmailPreview>("/api/gmail/preview", post({ rules: rules ?? null })),
  setRules: (rules: GmailRules) =>
    api<GmailStatus>("/api/gmail/rules", { method: "PUT", body: JSON.stringify(rules) }),
  startImport: (rules?: GmailRules) => api<GmailStatus>("/api/gmail/import", post({ rules: rules ?? null })),
  reconnect: (app_password: string) => api<GmailStatus>("/api/gmail/reconnect", post({ app_password })),
  disconnect: () => api<GmailStatus>("/api/gmail/disconnect", post()),
  syncNow: () => api<GmailStatus>("/api/gmail/sync", post()),
};

// ------------------------------------------------------------------ emails -> applications (Stage 3)

export type EmailLabel =
  | "application_received"
  | "rejection"
  | "interview_invite"
  | "scheduling"
  | "follow_up"
  | "offer"
  | "recruiter_outreach"
  | "feedback"
  | "other";

export const LABEL_TEXT: Record<EmailLabel, string> = {
  application_received: "Application received",
  rejection: "Rejection",
  interview_invite: "Interview invite",
  scheduling: "Scheduling",
  follow_up: "Follow-up or request",
  offer: "Offer",
  recruiter_outreach: "Recruiter outreach",
  feedback: "Feedback",
  other: "Not job-related",
};

export type TriageStatus = {
  counts: { auto: number; review: number; confirmed: number; ignored: number; waiting: number };
  unprocessed: number;
  progress: { running: boolean; total: number; done: number };
  generation: number;
  local_ai: { enabled: boolean; model: string; profile: Profile; used: boolean };
};

export type ReviewSummary = {
  id: string;
  subject: string | null;
  from_name: string | null;
  from_addr: string | null;
  sent_at: string | null;
  label: EmailLabel | null;
  confidence: number | null;
  reason: string | null;
  company: string | null;
  candidate_count: number;
  ats: string | null;
};

export type ReviewCandidate = {
  id: string;
  company: string;
  role_title: string;
  current_stage: string;
  allowed_moves: { to: string; kind: MoveKind }[];
};

export type ReviewDetail = ReviewSummary & {
  body_text: string | null;
  status: string;
  method: string | null;
  role_title: string | null;
  application_id: string | null;
  proposed_stage: string | null;
  candidates: ReviewCandidate[];
  gmail_url: string | null;
};

export type ReviewDecision = {
  label: EmailLabel;
  application_id?: string | null;
  new_application?: (Partial<ApplicationFields> & { role_title: string; channel: Channel }) | null;
  to_stage?: string | null;
  occurred_on?: string | null;
  remember?: boolean;
  remember_whole_sender?: boolean;
};

export type LocalAI = { enabled: boolean; model: string; url: string };
export type LocalAICheck = { available: boolean; models: string[]; model_installed: boolean; error: string | null };

export const reviewApi = {
  status: () => api<TriageStatus>("/api/triage/status"),
  run: () => api<TriageStatus>("/api/triage/run", { method: "POST" }),
  list: () => api<{ items: ReviewSummary[] }>("/api/review"),
  get: (id: string) => api<ReviewDetail>(`/api/review/${encodeURIComponent(id)}`),
  confirm: (id: string, d: ReviewDecision) =>
    api<TriageStatus>(`/api/review/${encodeURIComponent(id)}/confirm`, { method: "POST", body: JSON.stringify(d) }),
  sendToReview: (id: string) =>
    api<ReviewDetail>(`/api/emails/${encodeURIComponent(id)}/send-to-review`, { method: "POST" }),
  localAI: () => api<LocalAI>("/api/settings/local-ai"),
  setLocalAI: (s: LocalAI) => api<LocalAI>("/api/settings/local-ai", { method: "PUT", body: JSON.stringify(s) }),
  testLocalAI: () => api<LocalAICheck>("/api/settings/local-ai/test", { method: "POST" }),
};
