import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { AppRoutes } from "./App";
import { ApplicationsProvider } from "./lib/applications";
import type { ApplicationDetail, ApplicationSummary, Settings } from "./lib/core";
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

type Call = { method: string; path: string; body: unknown; headers: Headers };

/** An in-memory stand-in for the Python core's HTTP API. */
export function fakeCore(apps: ApplicationSummary[] = []) {
  vi.stubEnv("VITE_CORE_URL", "http://127.0.0.1:9");
  vi.stubEnv("VITE_CORE_TOKEN", TOKEN);
  const calls: Call[] = [];
  const settings = structuredClone(SETTINGS);
  const list = [...apps];
  let ghosting = { after_apply_days: 30, after_interview_days: 14 };
  const json = (body: unknown, status = 200) => Response.json(body, { status });

  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = url.replace(/^https?:\/\/[^/]+/, "");
    const method = init.method ?? "GET";
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body, headers: new Headers(init.headers) });

    if (path === "/api/settings") return json(settings);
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
  return { calls, list, fetchMock };
}

export function renderAt(path: string) {
  return render(
    <SettingsProvider>
      <ApplicationsProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </ApplicationsProvider>
    </SettingsProvider>,
  );
}
