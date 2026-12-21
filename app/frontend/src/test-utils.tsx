import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { AppRoutes } from "./App";
import type { Analytics, Rate } from "./lib/analytics";
import { ApplicationsProvider } from "./lib/applications";
import { ConnectionsProvider } from "./lib/connections";
import type {
  ApplicationDetail,
  ApplicationSummary,
  GmailConnection,
  GmailStatus,
  ReviewDetail,
  Settings,
  TriageStatus,
} from "./lib/core";
import { SettingsProvider } from "./lib/settings";

export const TOKEN = "x".repeat(43);

export const SETTINGS: Settings = {
  version: "0.1.0",
  schema_version: 2,
  data_dir: "/home/me/.local/share/OfferSeer",
  db_path: "/home/me/.local/share/OfferSeer/offerseer.sqlite3",
  device: { id: "01J0", name: "workstation", profile: "compute", detected_profile: "compute", profile_override: null },
  hardware: { os: "Linux 6.8", ram_gb: 31.2, gpu: "NVIDIA GeForce RTX 3080" },
  keyring: { backend: "keyring.backends.SecretService.Keyring", available: true },
};

export function summary(id: string, current: string, furthest: string, extra: Partial<ApplicationSummary> = {}) {
  return {
    id, company: `Company ${id}`, company_disclosed: true, role_title: "Data Analyst", channel: "job_board",
    via: null, location: null, work_mode: null, current_stage: current, closed_from_stage: null,
    furthest_stage: furthest, applied_on: "2026-12-01", last_activity_at: "2026-12-01T12:00:00.000Z",
    created_at: "2026-12-01T12:00:00.000Z", ...extra,
  } as ApplicationSummary;
}

export function detailOf(a: ApplicationSummary, extra: Partial<ApplicationDetail> = {}): ApplicationDetail {
  return {
    ...a,
    fields: {
      company: a.company, role_title: a.role_title, channel: a.channel, job_board: null, referrer_name: null,
      recruiter_name: null, recruiter_organisation: null, recruiter_type: null, client_disclosed: true,
      location: null, work_mode: null, job_url: null, salary_min: null, salary_max: null, notes: null,
      applied_on: a.applied_on,
    },
    allowed_moves: [
      { to: "Screening", kind: "forward" },
      { to: "Withdrawn", kind: "close" },
      { to: "Rejected", kind: "close" },
    ],
    timeline: [
      { kind: "stage", id: "e1", occurred_at: "2026-12-01T12:00:00.000Z", from_stage: null, to_stage: a.current_stage,
        source: "you", is_correction: false, note: null },
    ],
    ...extra,
  };
}

/** A rate as the core sends it. The range is made up: tests that show one pass their own. */
export function rateOf(count: number, total: number, low = 0.1, high = 0.9): Rate {
  return {
    count, total, low: total ? low : null, high: total ? high : null,
    confidence: total < 5 ? "low" : total < 10 ? "small" : "ok",
  };
}

export function noAnalytics(): Analytics {
  const none = rateOf(0, 0);
  const timing = { count: 0, median_days: null, confidence: "low" as const };
  return {
    first_applied_on: null, sample_count: 0,
    outbound: {
      total: 0, this_week: 0, waiting: 0, replied: none, interviewed: none, ghosted: none, rejected: none,
      first_reply: timing, rejection: timing, funnel: [], biggest_drop: null,
    },
    inbound: { total: 0, taken_up: none, funnel: [] },
    channels: [],
    referral: { segments: [], probability_referral_better: null },
    weeks: { items: [], earlier: 0, undated: 0 },
  };
}

export const RULES = {
  since: "2026-08-16", from_hiring_systems: true, keywords: true, label: null, skip_promotions: true, custom_query: null,
};

export function gmailConnection(extra: Partial<GmailConnection> = {}): GmailConnection {
  return {
    account: "your.name@gmail.com", status: "connected", rules: { ...RULES }, query: "after:2026/08/16 (from:(greenhouse.io))",
    email_count: 312, last_check_at: "2026-12-14T10:42:00Z", last_success_at: "2026-12-14T10:42:00Z",
    last_message_at: "2026-12-14T08:02:00Z", auth_failures: 0, broken_since: null, last_error: null, last_error_at: null,
    ...extra,
  };
}

export function gmailStatus(connection: GmailConnection | null = null, extra: Partial<GmailStatus> = {}): GmailStatus {
  return {
    keyring_available: true, connection,
    progress: { running: false, phase: null, total: 0, done: 0, started_at: null },
    next_check_at: null, history: [], ...extra,
  };
}

export function triageStatus(review = 0, extra: Partial<TriageStatus> = {}): TriageStatus {
  return {
    counts: { auto: 40, review, confirmed: 0, ignored: 12, waiting: 0 }, unprocessed: 0,
    progress: { running: false, total: 0, done: 0 }, generation: 1,
    local_ai: { enabled: true, model: "llama3.1:8b", profile: "compute", used: true }, ...extra,
  };
}

export function reviewItem(id: string, extra: Partial<ReviewDetail> = {}): ReviewDetail {
  return {
    id, subject: "Next steps for your application", from_name: "Talent team", from_addr: "talent@quarryhealth.example",
    sent_at: "2026-12-12T16:04:00Z", label: "interview_invite", confidence: 0.58,
    reason: "no hiring-system template matched; the local AI read it as an interview invite (58%)",
    company: "Quarry Health", candidate_count: 1, ats: null,
    body_text: "Could you share your availability for a 60-minute conversation?", status: "review", method: "llm",
    role_title: null, application_id: "q1", proposed_stage: "Interviewing", gmail_url: "https://mail.google.com/mail/?authuser=me#all/1a",
    candidates: [{ id: "q1", company: "Quarry Health", role_title: "Analytics Lead", current_stage: "Screening",
      allowed_moves: [{ to: "Interviewing", kind: "forward" }, { to: "Rejected", kind: "close" }] }],
    ...extra,
  };
}

type Call = { method: string; path: string; body: unknown; headers: Headers };

/** An in-memory stand-in for the Python core's HTTP API. */
export function fakeCore(
  apps: ApplicationSummary[] = [],
  gmailStart: GmailStatus = gmailStatus(),
  reviewStart: ReviewDetail[] = [],
  analytics: Analytics = noAnalytics(),
) {
  vi.stubEnv("VITE_CORE_URL", "http://127.0.0.1:9");
  vi.stubEnv("VITE_CORE_TOKEN", TOKEN);
  const calls: Call[] = [];
  const settings = structuredClone(SETTINGS);
  const list = [...apps];
  let ghosting = { after_apply_days: 30, after_interview_days: 14 };
  const json = (body: unknown, status = 200) => Response.json(body, { status });
  const gmail = structuredClone(gmailStart);
  const review = structuredClone(reviewStart);
  let localAI = { enabled: true, model: "llama3.1:8b", url: "http://127.0.0.1:11434" };
  const triage = () => triageStatus(review.length);
  const duplicates: { ids: string[]; keep: string; reasons: string[]; applications: ApplicationSummary[] }[] = [];
  const authError = (message: string) => json({ detail: { kind: "auth", message } }, 400);

  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = url.replace(/^https?:\/\/[^/]+/, "");
    const method = init.method ?? "GET";
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body, headers: new Headers(init.headers) });

    if (path === "/api/settings") return json(settings);
    if (path === "/api/analytics") return json(analytics);
    if (path === "/api/gmail/status") return json(gmail);
    if (path === "/api/triage/status" || path === "/api/triage/run") return json(triage());
    if (path === "/api/review") return json({ items: review });
    const rv = path.match(/^\/api\/review\/([^/]+)(\/confirm)?$/);
    if (rv) {
      const item = review.find((r) => r.id === decodeURIComponent(rv[1]));
      if (!item) return json({ detail: "no email" }, 404);
      if (rv[2]) {
        review.splice(review.indexOf(item), 1);
        return json(triage());
      }
      return json(item);
    }
    if (path.startsWith("/api/emails/")) return json(reviewItem("x"));
    if (path === "/api/settings/local-ai") {
      if (method === "PUT") localAI = body;
      return json(localAI);
    }
    if (path === "/api/settings/local-ai/test")
      return json({ available: false, models: [], model_installed: false, error: "Ollama isn't reachable" });
    if (path === "/api/gmail/connect") {
      if (body.app_password !== "abcd efgh ijkl mnop") return authError("Google didn't accept this address and app password.");
      gmail.connection = gmailConnection({ account: body.address, status: "setup", email_count: 0, last_check_at: null });
      return json(gmail);
    }
    if (path === "/api/gmail/preview") {
      if (!gmail.connection) return json({ detail: { kind: "not_connected", message: "not connected" } }, 409);
      return json({ query: body.rules?.custom_query ?? "after:2026/08/16 (from:(greenhouse.io))", count: 312,
        newest: [{ subject: "Thank you for applying to Brightloom", from_name: "Greenhouse", from_addr: "no-reply@greenhouse.io",
          sent_at: "2026-12-10T09:00:00Z" }] });
    }
    if (path === "/api/gmail/rules") {
      gmail.connection!.rules = body;
      return json(gmail);
    }
    if (path === "/api/gmail/import") {
      if (body.rules) gmail.connection!.rules = body.rules;
      gmail.connection!.status = "connected";
      gmail.progress = { running: true, phase: "downloading", total: 312, done: 40, started_at: null };
      return json(gmail);
    }
    if (path === "/api/gmail/reconnect") {
      if (body.app_password !== "abcd efgh ijkl mnop") return authError("Google didn't accept this address and app password.");
      Object.assign(gmail.connection!, { status: "connected", auth_failures: 0, broken_since: null });
      return json(gmail);
    }
    if (path === "/api/gmail/disconnect") {
      gmail.connection!.status = "disconnected";
      return json(gmail);
    }
    if (path === "/api/gmail/sync") return json(gmail);
    if (path === "/api/settings/device-profile") {
      settings.device.profile_override = body.profile_override;
      settings.device.profile = body.profile_override ?? settings.device.detected_profile;
      return json({ profile: settings.device.profile, profile_override: body.profile_override });
    }
    if (path === "/api/settings/keyring-test") return json({ backend: "x", available: true, ok: true, error: null });
    if (path === "/api/settings/ghosting") {
      if (method === "PUT") ghosting = body;
      return json(ghosting);
    }
    if (path === "/api/applications" && method === "GET") return json({ applications: list, newly_ghosted: 0 });
    if (path === "/api/applications" && method === "POST") {
      if (!body.role_title) return json({ detail: [{ msg: "Value error, role is required" }] }, 422);
      const a = summary(`new${list.length}`, body.stage, body.stage, { company: body.company, role_title: body.role_title });
      list.unshift(a);
      return json(detailOf(a), 201);
    }
    if (path === "/api/applications/duplicates") return json({ groups: duplicates });
    if (path === "/api/applications/not-duplicates") {
      duplicates.splice(0, duplicates.length, ...duplicates.filter((g) => !g.ids.every((i: string) => body.ids.includes(i))));
      return json({ groups: duplicates });
    }
    const mg = path.match(/^\/api\/applications\/([^/]+)\/merge$/);
    if (mg) {
      const keep = list.find((x) => x.id === decodeURIComponent(mg[1]))!;
      for (const id of body.merge_ids) list.splice(list.findIndex((x) => x.id === id), 1);
      if (body.role_title) keep.role_title = body.role_title;
      if (body.company) keep.company = body.company;
      duplicates.splice(0, duplicates.length, ...duplicates.filter((g) => !g.ids.includes(keep.id)));
      return json({ ...detailOf(keep), hidden_events: 1 });
    }
    if (path === "/api/applications/suggestions") return json({ companies: [], referrers: [], recruiters: [], job_boards: [] });
    if (path === "/api/applications/export.csv") return new Response("id,company\n1,Acme\n");
    const m = path.match(/^\/api\/applications\/([^/]+)(\/moves|\/notes)?$/);
    if (m) {
      const a = list.find((x) => x.id === decodeURIComponent(m[1]));
      if (!a) return json({ detail: "no application" }, 404);
      if (m[2] === "/moves") {
        a.current_stage = body.to_stage;
        return json(detailOf(a));
      }
      if (method === "DELETE") {
        list.splice(list.indexOf(a), 1);
        return new Response(null, { status: 204 });
      }
      return json(detailOf(a));
    }
    return json({ detail: "not found" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, list, fetchMock, gmail, review, duplicates };
}

export function renderAt(path: string) {
  return render(
    <SettingsProvider>
      <ApplicationsProvider>
        <ConnectionsProvider>
          <MemoryRouter initialEntries={[path]}>
            <AppRoutes />
          </MemoryRouter>
        </ConnectionsProvider>
      </ApplicationsProvider>
    </SettingsProvider>,
  );
}
