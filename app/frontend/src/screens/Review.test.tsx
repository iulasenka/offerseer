import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import { resetConnectionForTests } from "../lib/core";
import { detailOf, fakeCore, gmailStatus, renderAt, reviewItem, summary } from "../test-utils";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
});

test("empty queue", async () => {
  fakeCore();
  renderAt("/review");
  expect(await screen.findByText("Nothing to review.")).toBeInTheDocument();
});

test("shows the email, why the app is unsure, and the stage change; confirm sends the decision", async () => {
  const { calls } = fakeCore([], gmailStatus(), [
    reviewItem("e1"),
    reviewItem("e2", { subject: "Your weekly job alerts", label: "other", confidence: 0.52, candidates: [], application_id: null }),
  ]);
  renderAt("/review");
  const nav = screen.getByRole("navigation", { name: "Main" });
  expect(await within(nav).findByLabelText("2 to review")).toBeInTheDocument();

  expect(await screen.findByRole("heading", { name: "Next steps for your application" })).toBeInTheDocument();
  expect(screen.getByText(/Why the app is unsure/)).toBeInTheDocument();
  expect(screen.getByText(/60-minute conversation/)).toBeInTheDocument();
  expect(screen.getByText(/Stage if you confirm/)).toHaveTextContent("Screening");
  expect(screen.getByLabelText("New stage")).toHaveValue("Interviewing");

  fireEvent.click(screen.getByLabelText("Treat similar emails from this sender the same way"));
  fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/review/e1/confirm")).toBe(true));
  const body = calls.find((c) => c.path === "/api/review/e1/confirm")!.body;
  expect(body).toMatchObject({ label: "interview_invite", application_id: "q1", to_stage: "Interviewing", remember: true,
    remember_whole_sender: false });

  // Moves on to the next email.
  expect(await screen.findByRole("heading", { name: "Your weekly job alerts" })).toBeInTheDocument();
  expect(within(nav).getByLabelText("1 to review")).toBeInTheDocument();
});

test("a withdrawn offer: Rejected is preselected for an accepted application", async () => {
  const { calls } = fakeCore([], gmailStatus(), [
    reviewItem("e4", { label: "rejection", proposed_stage: "Rejected", candidates: [{ id: "q1", company: "Quarry Health",
      role_title: "Analytics Lead", current_stage: "Accepted",
      allowed_moves: [{ to: "Offer", kind: "reopen" }, { to: "Rejected", kind: "close" }] }] }),
  ]);
  renderAt("/review");
  expect(await screen.findByLabelText("New stage")).toHaveValue("Rejected");
  expect(screen.getByText(/Stage if you confirm/)).toHaveTextContent("Accepted");
  fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/review/e4/confirm")).toBe(true));
  expect(calls.find((c) => c.path === "/api/review/e4/confirm")!.body).toMatchObject({ to_stage: "Rejected" });
});

test("create a new application from an email", async () => {
  const { calls } = fakeCore([], gmailStatus(), [
    reviewItem("e3", { subject: "Thanks for applying", label: "application_received", candidates: [], application_id: null,
      company: "Fernway", role_title: "Analytics Manager", proposed_stage: null }),
  ]);
  renderAt("/review");
  expect(await screen.findByLabelText("Application")).toHaveValue("__new__");
  expect(screen.getByLabelText("Company")).toHaveValue("Fernway");
  expect(screen.getByLabelText("New stage")).toHaveValue("Acknowledged");
  fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/review/e3/confirm")).toBe(true));
  expect(calls.find((c) => c.path === "/api/review/e3/confirm")!.body).toMatchObject({
    new_application: { company: "Fernway", role_title: "Analytics Manager" }, to_stage: "Acknowledged",
  });
});

test("not job-related and skip", async () => {
  const { calls } = fakeCore([], gmailStatus(), [reviewItem("a1"), reviewItem("a2", { subject: "Second" })]);
  renderAt("/review");
  await screen.findByRole("heading", { name: "Next steps for your application" });
  fireEvent.click(screen.getByRole("button", { name: "Skip for now" }));
  expect(await screen.findByRole("heading", { name: "Second" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Not job-related" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/review/a2/confirm")).toBe(true));
  expect(calls.find((c) => c.path === "/api/review/a2/confirm")!.body).toMatchObject({ label: "other" });
});

test("emails show on the application timeline and can be sent back to review", async () => {
  const a = summary("a1", "Rejected", "Acknowledged", { company: "Brightloom" });
  const { calls, fetchMock } = fakeCore([a]);
  const base = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (url: string, init: RequestInit = {}) => {
    if (url.endsWith("/api/applications/a1")) {
      return Response.json(detailOf(a, { timeline: [
        { kind: "email", id: "m1", occurred_at: "2026-12-10T09:00:00Z", subject: "Update on your application",
          from: "Brightloom", label: "rejection", method: "rule", stage_event_id: "e9", gmail_url: null },
      ] }));
    }
    return base(url, init);
  });
  renderAt("/applications");
  fireEvent.click(await screen.findByRole("button", { name: /Brightloom/ }));
  expect(await screen.findByText("✉ Update on your application")).toBeInTheDocument();
  expect(screen.getByText(/Rejection · sorted by rules/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Wrong? Send to review" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/emails/m1/send-to-review")).toBe(true));
});

test("local AI settings", async () => {
  fakeCore();
  renderAt("/settings");
  expect(await screen.findByRole("heading", { name: "Local AI for sorting emails" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Check Ollama" }));
  expect(await screen.findByText(/Ollama isn't reachable/)).toBeInTheDocument();
  expect(screen.getByText(/ollama pull llama3.1:8b/)).toBeInTheDocument();
});

test("follow-up is one of the types", async () => {
  fakeCore([], gmailStatus(), [reviewItem("f1", { label: "follow_up", proposed_stage: null })]);
  renderAt("/review");
  const type = await screen.findByLabelText("Type");
  expect(type).toHaveValue("follow_up");
  expect(within(type).getByRole("option", { name: "Follow-up or request" })).toBeInTheDocument();
  expect(screen.getByLabelText("New stage")).toHaveValue("");
});
