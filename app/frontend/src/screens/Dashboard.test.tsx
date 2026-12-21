import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import { percent, referralVerdict, type Analytics } from "../lib/analytics";
import { resetConnectionForTests } from "../lib/core";
import { fakeCore, gmailConnection, gmailStatus, noAnalytics, rateOf, renderAt, triageStatus } from "../test-utils";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
});

function funnel(stages: string[], counts: number[]) {
  return stages.map((stage, i) => ({ stage, count: counts[i], conversion: i ? rateOf(counts[i], counts[i - 1]) : null }));
}

function analytics(): Analytics {
  return {
    ...noAnalytics(),
    first_applied_on: "2026-09-07",
    outbound: {
      total: 53, this_week: 3, waiting: 14, replied: rateOf(17, 53, 0.212, 0.4543), interviewed: rateOf(7, 53),
      ghosted: rateOf(26, 53), rejected: rateOf(9, 51),
      first_reply: { count: 17, median_days: 8.5, confidence: "ok" },
      rejection: { count: 4, median_days: 1, confidence: "low" },
      funnel: funnel(["Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer", "Accepted"],
        [53, 34, 11, 7, 3, 1, 0]),
      biggest_drop: { from_stage: "Acknowledged", to_stage: "Screening", conversion: rateOf(11, 34) },
    },
    inbound: {
      total: 4, taken_up: rateOf(3, 4),
      funnel: funnel(["Approached", "Screening", "Interviewing", "Final round", "Offer", "Accepted"], [4, 2, 1, 1, 1, 0]),
    },
    channels: [
      { key: "job_board", total: 40, confidence: "ok", replied: rateOf(8, 40), interviewed: rateOf(2, 40) },
      { key: "referral", total: 9, confidence: "small", replied: rateOf(6, 9), interviewed: rateOf(4, 9) },
      { key: "network", total: 4, confidence: "low", replied: rateOf(3, 4), interviewed: rateOf(1, 4) },
    ],
    referral: {
      segments: [
        { key: "referral", total: 9, confidence: "small", replied: rateOf(6, 9), interviewed: rateOf(4, 9) },
        { key: "cold", total: 40, confidence: "ok", replied: rateOf(8, 40), interviewed: rateOf(2, 40) },
      ],
      probability_referral_better: 0.973,
    },
    weeks: {
      items: [
        { start: "2026-12-07", replied: rateOf(1, 3) },
        { start: "2026-12-14", replied: rateOf(0, 0) },
      ],
      earlier: 2,
      undated: 1,
    },
  };
}

async function show(data = analytics(), gmail = gmailStatus()) {
  const core = fakeCore([], gmail, [], data);
  renderAt("/");
  await screen.findByRole("region", { name: "Response rate" });
  return core;
}

test("the headline numbers show their range and how many they come from", async () => {
  await show();
  const tile = (name: string) => screen.getByRole("region", { name });
  expect(tile("Applications sent")).toHaveTextContent("53+3 this week");
  expect(tile("Response rate")).toHaveTextContent("32%");
  expect(tile("Response rate")).toHaveTextContent("17 of 53");
  expect(tile("Response rate")).toHaveTextContent("95% range 21–45%");
  expect(tile("Response rate")).toHaveTextContent("14 still waiting");
  expect(tile("Reached interview")).toHaveTextContent("13%");
  expect(tile("Median first reply")).toHaveTextContent("8.5 days");
  expect(tile("Median first reply")).toHaveTextContent("Rejections: 1 day (from 4)");
  expect(tile("Ghosted")).toHaveTextContent("49%");
});

test("both funnels show counts and conversion from the stage before", async () => {
  await show();
  const out = within(screen.getByRole("list", { name: "Funnel of applications you sent" })).getAllByRole("listitem");
  expect(out).toHaveLength(7);
  expect(out[0]).toHaveTextContent(/^Applied53$/);
  expect(out[2]).toHaveTextContent("Screening11 · 32%range 10–90%");
  expect(out[2]).not.toHaveTextContent("low confidence");
  expect(out[5]).toHaveTextContent("low confidence"); // 1 of 3
  const inbound = within(screen.getByRole("list", { name: "Funnel of recruiter approaches" })).getAllByRole("listitem");
  expect(inbound[0]).toHaveTextContent(/^Approached4$/);
  expect(screen.getByTestId("taken-up")).toHaveTextContent("You took up 3 of 4 (75%");
});

test("the biggest drop is the same percentage as that step of the funnel", async () => {
  await show();
  expect(screen.getByTestId("biggest-drop")).toHaveTextContent(
    "Biggest drop: Acknowledged → Screening (32%). Look at targeting and resume fit first.",
  );
});

test("a biggest drop from a small sample says so", async () => {
  const data = analytics();
  data.outbound.biggest_drop = { from_stage: "Interviewing", to_stage: "Final round", conversion: rateOf(2, 7) };
  await show(data);
  expect(screen.getByTestId("biggest-drop")).toHaveTextContent("small sample");
});

test("segments under 5 say low confidence, under 10 small sample, and both are greyed", async () => {
  await show();
  const table = within(screen.getByRole("table", { name: "Conversion by channel" }));
  const row = (name: RegExp) => table.getByRole("rowheader", { name }).closest("tr")!;
  expect(row(/Network/)).toHaveTextContent("low confidence");
  expect(row(/Network/)).toHaveClass("few");
  expect(row(/Referral/)).toHaveTextContent("small sample");
  expect(row(/Referral/)).toHaveClass("few");
  expect(row(/Job board/)).not.toHaveTextContent(/low confidence|small sample/);
  expect(row(/Job board/)).not.toHaveClass("few");
});

test("a headline number from fewer than 5 is marked too", async () => {
  const data = analytics();
  data.outbound.replied = rateOf(2, 4);
  await show(data);
  expect(screen.getByRole("region", { name: "Response rate" })).toHaveTextContent("low confidence");
});

test("weeks can be read as a table, and what's missing from the chart is said", async () => {
  await show();
  const rows = within(screen.getByRole("table", { name: "Applications and reply rate by week applied" })).getAllByRole("row");
  expect(rows[1]).toHaveTextContent("3 applications");
  expect(rows[1]).toHaveTextContent("33%, 95% range 10–90%, low confidence");
  expect(rows[2]).toHaveTextContent("0 applications—");
  expect(screen.getByText(/2 older applications/)).toBeInTheDocument();
  expect(screen.getByText(/1 application without a known date applied/)).toBeInTheDocument();
});

test("sample data and the last Gmail sync are shown", async () => {
  await show({ ...analytics(), sample_count: 70 }, gmailStatus(gmailConnection({ last_success_at: new Date("2026-03-10T12:00:00").toISOString() })));
  expect(screen.getByText("includes 70 sample applications")).toBeInTheDocument();
  expect(await screen.findByText(/last Gmail sync 10 Mar/)).toBeInTheDocument();
});

test("with nothing to measure, it points to Applications", async () => {
  fakeCore();
  renderAt("/");
  expect(await screen.findByText("Nothing to measure yet")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Go to Applications" })).toHaveAttribute("href", "/applications");
});

test("with only recruiter approaches, there are no made-up outbound rates", async () => {
  await show({ ...noAnalytics(), inbound: analytics().inbound });
  expect(screen.getByRole("region", { name: "Response rate" })).toHaveTextContent("—");
  expect(screen.getByTestId("taken-up")).toBeInTheDocument();
  expect(screen.queryByRole("table", { name: "Conversion by channel" })).toBeNull();
});

test("a failure can be retried", async () => {
  const { fetchMock } = fakeCore([], gmailStatus(), [], analytics());
  const working = fetchMock.getMockImplementation()!;
  let down = true;
  fetchMock.mockImplementation(async (url, init) =>
    down && url.endsWith("/api/analytics") ? Response.json({ detail: "core is busy" }, { status: 503 }) : working(url, init),
  );
  renderAt("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("core is busy");
  down = false;
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByRole("region", { name: "Response rate" });
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
});

test("the numbers update when emails have been processed", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const data = analytics();
  const { fetchMock } = fakeCore([], gmailStatus(), [], data);
  const working = fetchMock.getMockImplementation()!;
  let generation = 1;
  fetchMock.mockImplementation(async (url, init) =>
    url.endsWith("/api/triage/status") ? Response.json(triageStatus(0, { generation })) : working(url, init),
  );
  renderAt("/");
  expect(await screen.findByRole("region", { name: "Applications sent" })).toHaveTextContent("53");
  generation = 2;
  data.outbound.total = 54;
  await act(() => vi.advanceTimersByTimeAsync(61_000));
  await waitFor(() => expect(screen.getByRole("region", { name: "Applications sent" })).toHaveTextContent("54"));
});

test("percentages round halves up, like a spreadsheet", () => {
  expect(percent({ count: 23, total: 40 })).toBe("58%");
  expect(percent({ count: 1, total: 8 })).toBe("13%");
  expect(percent({ count: 0, total: 0 })).toBe("—");
});

test.each([
  [null, /Too few/],
  [0.5, /Too close/],
  [0.79, /Too close/],
  [0.85, /probably get more replies.*85%/],
  [0.973, /very likely get more replies.*97%/],
  [0.9999, /over 99%/],
  [0.03, /very likely get fewer replies.*97%/],
])("referral verdict for %s", (p, text) => {
  expect(referralVerdict(p)).toMatch(text);
});
