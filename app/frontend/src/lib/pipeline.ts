/**
 * Funnel counts and list filtering for the Applications screen (FR-2.7). Pure functions: easy to test.
 * Mirrors core/src/offerseer_core/stages.py (RANK, FUNNEL).
 */
import type { ApplicationSummary, Channel } from "./core";

export const FUNNEL = ["Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer", "Accepted"];
export const BEFORE_APPLYING = ["Saved", "Approached"];
export const PAUSED = ["On hold", "Ghosted"];
export const CLOSED = ["Rejected", "Withdrawn", "Position closed", "Not pursued"];
export const RANK: Record<string, number> = Object.fromEntries(
  ["Saved", "Approached", ...FUNNEL].map((s, i) => [s, i]),
);

export type FunnelMode = "now" | "reached";

export function countNow(apps: ApplicationSummary[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const a of apps) counts[a.current_stage] = (counts[a.current_stage] ?? 0) + 1;
  return counts;
}

/** How many applications ever got at least as far as each funnel stage. */
export function countReached(apps: ApplicationSummary[]): Record<string, number> {
  return Object.fromEntries(
    FUNNEL.map((s) => [s, apps.filter((a) => (RANK[a.furthest_stage] ?? -1) >= RANK[s]).length]),
  );
}

export type Filters = {
  stages: string[]; // selected stages; empty = all
  mode: FunnelMode; // how funnel stages match: in it now, or reached it
  query: string;
  channel: Channel | "";
  appliedWithinDays: number | null;
};

export const NO_FILTERS: Filters = { stages: [], mode: "now", query: "", channel: "", appliedWithinDays: null };

export function matchesStage(a: ApplicationSummary, stage: string, mode: FunnelMode): boolean {
  if (mode === "reached" && FUNNEL.includes(stage)) return (RANK[a.furthest_stage] ?? -1) >= RANK[stage];
  return a.current_stage === stage;
}

export function applyFilters(apps: ApplicationSummary[], f: Filters, today: Date = new Date()): ApplicationSummary[] {
  const q = f.query.trim().toLocaleLowerCase();
  const since = f.appliedWithinDays === null ? null : isoDaysAgo(today, f.appliedWithinDays);
  return apps.filter(
    (a) =>
      (f.stages.length === 0 || f.stages.some((s) => matchesStage(a, s, f.mode))) &&
      (!f.channel || a.channel === f.channel) &&
      (since === null || (a.applied_on !== null && a.applied_on >= since)) &&
      (!q || [a.company, a.role_title, a.via, a.location].some((v) => v?.toLocaleLowerCase().includes(q))),
  );
}

export function isoDaysAgo(today: Date, days: number): string {
  const d = new Date(Date.UTC(today.getFullYear(), today.getMonth(), today.getDate() - days));
  return d.toISOString().slice(0, 10);
}

/** YYYY-MM-DD here, for a moment stored in UTC (an email's sent_at). "" when there isn't one. */
export function localDay(value: string | null): string {
  if (!value) return "";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "" : todayIso(d);
}

export function todayIso(today: Date = new Date()): string {
  return isoDaysAgo(today, 0);
}

/** Funnel segment heights: square-root scaling so small stages stay visible, never below `min`. */
export function segmentHeights(reached: number[], max: number, min = 0.06): number[] {
  const top = Math.max(1, ...reached);
  return reached.map((r) => Math.max(min, Math.sqrt(r / top)) * max);
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "28 Oct", or "28 Oct 2025" when not this year. Accepts YYYY-MM-DD or an ISO timestamp. */
export function shortDate(value: string | null, today: Date = new Date()): string {
  if (!value) return "—";
  const [y, m, d] = value.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}${y === today.getFullYear() ? "" : ` ${y}`}`;
}
