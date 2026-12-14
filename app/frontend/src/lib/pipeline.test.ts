import type { ApplicationSummary } from "./core";
import { applyFilters, countNow, countReached, NO_FILTERS, segmentHeights, shortDate } from "./pipeline";

function app(id: string, current: string, furthest: string, extra: Partial<ApplicationSummary> = {}): ApplicationSummary {
  return {
    id, company: `Co ${id}`, company_disclosed: true, role_title: "Data Analyst", channel: "job_board", via: null,
    location: null, work_mode: null, current_stage: current, closed_from_stage: null, furthest_stage: furthest,
    applied_on: "2026-12-01", last_activity_at: null, created_at: "2026-12-01T00:00:00Z", ...extra,
  };
}

const APPS = [
  app("1", "Applied", "Applied"),
  app("2", "Ghosted", "Acknowledged"),
  app("3", "Rejected", "Interviewing", { channel: "referral", via: "Referral from Dana K." }),
  app("4", "Interviewing", "Interviewing", { company: "Brightloom", applied_on: "2026-10-28" }),
  app("5", "Saved", "Saved", { applied_on: null }),
];

test("now and reached counts", () => {
  expect(countNow(APPS)).toEqual({ Applied: 1, Ghosted: 1, Rejected: 1, Interviewing: 1, Saved: 1 });
  expect(countReached(APPS)).toMatchObject({ Applied: 4, Acknowledged: 3, Screening: 2, Interviewing: 2, "Final round": 0 });
});

test("stage filter: in this stage now vs reached", () => {
  const ids = (f: Partial<typeof NO_FILTERS>) => applyFilters(APPS, { ...NO_FILTERS, ...f }).map((a) => a.id);
  expect(ids({ stages: ["Interviewing"] })).toEqual(["4"]);
  expect(ids({ stages: ["Interviewing"], mode: "reached" })).toEqual(["3", "4"]);
  expect(ids({ stages: ["Ghosted", "Saved"], mode: "reached" })).toEqual(["2", "5"]); // off-funnel: always "now"
});

test("search, channel and date filters combine", () => {
  const today = new Date(2026, 11, 14);
  const ids = (f: Partial<typeof NO_FILTERS>) => applyFilters(APPS, { ...NO_FILTERS, ...f }, today).map((a) => a.id);
  expect(ids({ query: "dana" })).toEqual(["3"]);
  expect(ids({ query: "BRIGHT" })).toEqual(["4"]);
  expect(ids({ channel: "referral" })).toEqual(["3"]);
  expect(ids({ appliedWithinDays: 30 })).toEqual(["1", "2", "3"]); // Brightloom 28 Oct is older, Saved has no date
});

test("segment heights shrink with sqrt and keep a minimum", () => {
  const h = segmentHeights([64, 16, 0], 100);
  expect(h[0]).toBe(100);
  expect(h[1]).toBe(50);
  expect(h[2]).toBe(6);
});

test("short dates", () => {
  const today = new Date(2026, 11, 14);
  expect(shortDate("2026-10-28", today)).toBe("28 Oct");
  expect(shortDate("2025-03-02T12:00:00Z", today)).toBe("2 Mar 2025");
  expect(shortDate(null, today)).toBe("—");
});
