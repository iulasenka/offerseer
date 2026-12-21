/** The Dashboard's data (core: analytics.py) and how its numbers are written. */
import { api, type Channel } from "./core";

export type Confidence = "low" | "small" | "ok";
export type Rate = { count: number; total: number; low: number | null; high: number | null; confidence: Confidence };
export type Timing = { count: number; median_days: number | null; confidence: Confidence };
export type FunnelRow = { stage: string; count: number; conversion: Rate | null };
export type Segment = { key: Channel | "cold"; total: number; confidence: Confidence; replied: Rate; interviewed: Rate };
export type Week = { start: string; replied: Rate };

export type Analytics = {
  first_applied_on: string | null;
  sample_count: number;
  outbound: {
    total: number;
    this_week: number;
    waiting: number;
    replied: Rate;
    interviewed: Rate;
    ghosted: Rate;
    rejected: Rate;
    first_reply: Timing;
    rejection: Timing;
    funnel: FunnelRow[];
    biggest_drop: { from_stage: string; to_stage: string; conversion: Rate } | null;
  };
  inbound: { total: number; taken_up: Rate; funnel: FunnelRow[] };
  channels: Segment[];
  referral: { segments: Segment[]; probability_referral_better: number | null };
  weeks: { items: Week[]; earlier: number; undated: number };
};

export const analyticsApi = { get: () => api<Analytics>("/api/analytics") };

export function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

/** Rounds halves up, as a spreadsheet does (23 of 40 is 58%; 23 / 40 * 100 would give 57%). */
export function percent(r: Pick<Rate, "count" | "total">): string {
  return r.total ? `${Math.round((100 * r.count) / r.total)}%` : "—";
}

/** "21–43%": the 95% range. */
export function range(r: Rate): string {
  return r.low === null || r.high === null ? "" : `${Math.round(r.low * 100)}–${Math.round(r.high * 100)}%`;
}

export function days(n: number | null): string {
  if (n === null) return "—";
  return n === 0 ? "Same day" : plural(n, "day");
}

/** What the Beta-Binomial comparison lets you say about referrals against cold applications. */
export function referralVerdict(p: number | null): string {
  if (p === null) return "Too few to compare: it takes at least 5 of each.";
  const better = p >= 0.5;
  const sure = better ? p : 1 - p;
  if (sure < 0.8) return "Too close to call: there's no clear difference in replies yet.";
  const chance = sure >= 0.995 ? "over 99%" : `${Math.floor(sure * 100)}%`;
  const how = sure >= 0.95 ? "very likely" : "probably";
  return `Referrals ${how} get ${better ? "more" : "fewer"} replies than cold applications (${chance} probability).`;
}
