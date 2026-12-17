import { fireEvent, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { resetConnectionForTests } from "../lib/core";
import { detailOf, fakeCore, gmailConnection, gmailStatus, renderAt, reviewItem, summary } from "../test-utils";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
});

function clock(zone: string, now: string) {
  vi.stubEnv("TZ", zone);
  vi.useFakeTimers({ toFake: ["Date"] }); // only the date: findBy* still needs real timeouts
  vi.setSystemTime(new Date(now));
}

// Each of these moments is on a different day in UTC.
describe.each([
  ["America/Los_Angeles", "2026-12-17T20:00:00-08:00", "2026-12-17"],
  ["Asia/Tokyo", "2026-12-18T07:00:00+09:00", "2026-12-18"],
  ["Europe/London", "2026-07-15T00:30:00+01:00", "2026-07-15"],
])("today in %s", (zone, now, today) => {
  beforeEach(() => clock(zone, now));

  test("is the latest date in Review", async () => {
    fakeCore([], gmailStatus(), [reviewItem("e1")]);
    renderAt("/review");
    expect(await screen.findByLabelText("Date")).toHaveAttribute("max", today);
  });

  test("is the latest date in the Gmail rules", async () => {
    fakeCore([], gmailStatus(gmailConnection()));
    renderAt("/connections/gmail/rules");
    expect(await screen.findByLabelText("From")).toHaveAttribute("max", today);
  });
});

describe("the date Review fills in", () => {
  beforeEach(() => clock("America/Los_Angeles", "2026-12-17T20:00:00-08:00"));

  // Sent at 19:00 local time, which is already tomorrow in UTC.
  const tonight = { sent_at: "2026-12-18T03:00:00Z" };

  test.each(["Confirm", "Not job-related"])("is never in the future when you press %s", async (button) => {
    const { calls } = fakeCore([], gmailStatus(), [reviewItem("e1", tonight)]);
    renderAt("/review");
    const date = await screen.findByLabelText<HTMLInputElement>("Date");
    await waitFor(() => expect(date).toHaveValue("2026-12-17"));
    expect(date.checkValidity()).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: button }));
    await waitFor(() => expect(calls.some((c) => c.path === "/api/review/e1/confirm")).toBe(true));
    expect(calls.find((c) => c.path === "/api/review/e1/confirm")!.body).toMatchObject({ occurred_on: "2026-12-17" });
  });

  test.each([
    ["2026-12-12T16:04:00Z", "2026-12-12"],
    [null, ""],
  ])("for an email sent %s is %j", async (sent_at, expected) => {
    fakeCore([], gmailStatus(), [reviewItem("e1", { sent_at })]);
    renderAt("/review");
    expect(await screen.findByLabelText("Date")).toHaveValue(expected);
  });
});

// Each was sent on a different day in UTC.
describe.each([
  ["America/Los_Angeles", "2026-12-11T04:00:00Z", "2026-12-10", "10 Dec"],
  ["Asia/Tokyo", "2026-12-09T22:00:00Z", "2026-12-10", "10 Dec"],
])("an email's day in %s", (zone, sent_at, day, shown) => {
  beforeEach(() => clock(zone, "2026-12-17T12:00:00Z"));

  test("is filled in for Review", async () => {
    fakeCore([], gmailStatus(), [reviewItem("e1", { sent_at })]);
    renderAt("/review");
    expect(await screen.findByLabelText("Date")).toHaveValue(day);
  });

  test("shows on the timeline", async () => {
    const a = summary("a1", "Screening", "Screening", { company: "Brightloom" });
    const { fetchMock } = fakeCore([a]);
    const base = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (url: string, init: RequestInit = {}) =>
      url.endsWith("/api/applications/a1")
        ? Response.json(detailOf(a, { timeline: [
            { kind: "email", id: "m1", occurred_at: sent_at, subject: "Interview invitation", from: "Brightloom",
              label: "interview_invite", method: "rule", stage_event_id: null, gmail_url: null },
          ] }))
        : base(url, init));
    renderAt("/applications");
    fireEvent.click(await screen.findByRole("button", { name: /Brightloom/ }));
    const row = (await screen.findByText("✉ Interview invitation")).closest("li");
    expect(row?.querySelector(".tl-date")).toHaveTextContent(shown);
  });
});

test("the import start date doesn't shift at UTC+14", async () => {
  clock("Pacific/Kiritimati", "2026-12-17T12:00:00Z");
  fakeCore([], gmailStatus(gmailConnection()));
  renderAt("/connections");
  expect(await screen.findByTestId("gmail-facts")).toHaveTextContent("imported since 16 Aug");
});
