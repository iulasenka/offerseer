import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import { resetConnectionForTests } from "../lib/core";
import { fakeCore, gmailConnection, gmailStatus, renderAt } from "../test-utils";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
  delete (window as { go?: unknown }).go;
});

const broken = () =>
  gmailStatus(gmailConnection({ status: "needs_reconnect", auth_failures: 3, broken_since: "2026-12-12T08:14:00Z" }));

test("not connected: offers to connect Gmail", async () => {
  fakeCore();
  renderAt("/connections");
  const link = await screen.findByRole("link", { name: "Connect Gmail" });
  expect(link).toHaveAttribute("href", "/connections/gmail/setup");
  expect(screen.getByText("Not connected")).toBeInTheDocument();
});

test("setup: wrong password shows Google's answer, right one moves to rules, then import starts", async () => {
  const { calls } = fakeCore();
  renderAt("/connections/gmail/setup");
  fireEvent.change(await screen.findByLabelText("Gmail address"), { target: { value: "your.name@gmail.com" } });
  fireEvent.change(screen.getByLabelText("App password"), { target: { value: "wrong" } });
  fireEvent.click(screen.getByRole("button", { name: "Connect and test" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Google didn't accept");

  fireEvent.change(screen.getByLabelText("App password"), { target: { value: "abcd efgh ijkl mnop" } });
  fireEvent.click(screen.getByRole("button", { name: "Connect and test" }));
  expect(await screen.findByRole("heading", { name: "Choose which emails to import" })).toBeInTheDocument();
  expect(screen.getByText(/Connected to your.name@gmail.com/)).toBeInTheDocument();

  fireEvent.click(screen.getByLabelText("Everything with my Gmail label"));
  fireEvent.change(screen.getByLabelText("Gmail label"), { target: { value: "Job Search" } });
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  expect(await screen.findByText("312 emails match")).toBeInTheDocument();
  expect(screen.getByText("Thank you for applying to Brightloom")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Start importing" }));
  expect(await screen.findByText("Importing 40 of 312 emails…")).toBeInTheDocument();
  const started = calls.find((c) => c.path === "/api/gmail/import")!;
  expect((started.body as { rules: { label: string } }).rules.label).toBe("Job Search");
});

test("the app password goes only to the core, never into the page address", async () => {
  const { calls } = fakeCore();
  renderAt("/connections/gmail/setup");
  fireEvent.change(await screen.findByLabelText("Gmail address"), { target: { value: "your.name@gmail.com" } });
  fireEvent.change(screen.getByLabelText("App password"), { target: { value: "abcd efgh ijkl mnop" } });
  fireEvent.click(screen.getByRole("button", { name: "Connect and test" }));
  await screen.findByRole("heading", { name: "Choose which emails to import" });
  for (const c of calls) expect(c.path).not.toContain("abcd");
  expect(calls.filter((c) => JSON.stringify(c.body ?? "").includes("abcd")).map((c) => c.path)).toEqual([
    "/api/gmail/connect",
  ]);
});

test("advanced mode edits the Gmail search directly", async () => {
  fakeCore([], gmailStatus(gmailConnection()));
  renderAt("/connections/gmail/rules");
  fireEvent.click(await screen.findByLabelText("Advanced: edit as a Gmail search"));
  const box = screen.getByLabelText("Gmail search");
  expect(box).toHaveValue("after:2026/08/16 (from:(greenhouse.io))");
  expect(screen.getByLabelText("Everything with my Gmail label")).toBeDisabled();
  fireEvent.change(box, { target: { value: "label:jobs" } });
  fireEvent.click(screen.getByRole("button", { name: "Save rules" }));
  expect(await screen.findByRole("heading", { name: "Connections" })).toBeInTheDocument();
});

test("connected: shows account, count and history; disconnect asks first", async () => {
  const { calls } = fakeCore([], gmailStatus(gmailConnection(), {
    history: [{ at: "2026-12-14T10:42:00Z", event: "synced", detail: "4 new emails" }],
  }));
  renderAt("/connections");
  expect(await screen.findByTestId("gmail-facts")).toHaveTextContent("your.name@gmail.com · read-only");
  expect(screen.getByTestId("gmail-facts")).toHaveTextContent("312 emails imported since 16 Aug");
  expect(screen.getByText("Checked for new emails")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Check now" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/api/gmail/sync")).toBe(true));

  fireEvent.click(screen.getByRole("button", { name: "Disconnect" }));
  expect(calls.some((c) => c.path === "/api/gmail/disconnect")).toBe(false);
  expect(screen.getByText(/Imported emails stay/)).toBeInTheDocument();
  const buttons = screen.getAllByRole("button", { name: "Disconnect" });
  fireEvent.click(buttons[buttons.length - 1]);
  expect(await screen.findByText("Disconnected")).toBeInTheDocument();
});

test("broken: banner on every screen, sidebar badge, and reconnect fixes it", async () => {
  fakeCore([], broken());
  renderAt("/applications");
  const banner = await screen.findByText(/Gmail stopped syncing/);
  expect(banner).toBeInTheDocument();
  const nav = screen.getByRole("navigation", { name: "Main" });
  expect(within(nav).getByLabelText("1 need attention")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "Fix now" }));
  const dialog = await screen.findByRole("dialog", { name: "Reconnect Gmail" });
  expect(dialog).toHaveTextContent("Google stopped accepting OfferSeer's app password");
  expect(screen.getByText("Paused until you reconnect")).toBeInTheDocument();

  fireEvent.change(within(dialog).getByLabelText("New app password"), { target: { value: "nope" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Reconnect and catch up" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("didn't accept");

  fireEvent.change(within(dialog).getByLabelText("New app password"), { target: { value: "abcd efgh ijkl mnop" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Reconnect and catch up" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(screen.queryByText(/Gmail stopped syncing/)).not.toBeInTheDocument();
  expect(within(nav).queryByLabelText("1 need attention")).not.toBeInTheDocument();
});

test("help links open through the Go shell", async () => {
  fakeCore();
  const OpenURL = vi.fn(async () => {});
  const CoreConnection = vi.fn(async () => ({ baseUrl: "http://127.0.0.1:9", token: "x".repeat(43) }));
  (window as { go?: unknown }).go = { main: { App: { OpenURL, CoreConnection } } };
  renderAt("/connections/gmail/setup");
  fireEvent.click(await screen.findByRole("button", { name: "Open Google app passwords ↗" }));
  expect(OpenURL).toHaveBeenCalledWith("https://myaccount.google.com/apppasswords");
});
