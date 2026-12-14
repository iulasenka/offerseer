import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import { StageChip } from "./components/StageChip";
import { NAV_ITEMS } from "./components/Sidebar";
import { resetConnectionForTests } from "./lib/core";
import { fakeCore, renderAt, SETTINGS, TOKEN } from "./test-utils";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
  delete (window as { go?: unknown }).go;
});

test("inside the app window, the connection comes from the Go shell", async () => {
  fakeCore(); // env points elsewhere; the shell must win
  vi.unstubAllEnvs();
  const shellToken = "s".repeat(43);
  const CoreConnection = vi.fn(async () => ({ baseUrl: "http://127.0.0.1:5555", token: shellToken }));
  (window as { go?: unknown }).go = { main: { App: { CoreConnection } } };
  renderAt("/settings");
  await screen.findByTestId("profile");
  expect(CoreConnection).toHaveBeenCalledTimes(1);
  const urls = vi.mocked(fetch).mock.calls.map((c) => c[0]);
  expect(urls).toContain("http://127.0.0.1:5555/api/settings");
  for (const [, init] of vi.mocked(fetch).mock.calls as [string, RequestInit][]) {
    expect(new Headers(init.headers).get("Authorization")).toBe(`Bearer ${shellToken}`);
  }
});

test("sidebar has the 8 screens from the mockups plus Settings", async () => {
  fakeCore();
  renderAt("/");
  const nav = screen.getByRole("navigation", { name: "Main" });
  const labels = within(nav).getAllByRole("link").map((a) => a.textContent);
  expect(labels).toEqual([...NAV_ITEMS.map((i) => i.label), "Settings"]);
  expect(await within(nav).findByText("Compute device · runs local AI")).toBeInTheDocument();
});

test("every request carries the per-launch token", async () => {
  const { calls } = fakeCore();
  renderAt("/settings");
  await screen.findByTestId("profile");
  expect(calls.length).toBeGreaterThan(0);
  for (const c of calls) expect(c.headers.get("Authorization")).toBe(`Bearer ${TOKEN}`);
});

test("settings shows profile and data folder, and the profile can be overridden", async () => {
  fakeCore();
  renderAt("/settings");
  expect(await screen.findByTestId("profile")).toHaveTextContent("Compute");
  expect(screen.getByTestId("data-dir")).toHaveTextContent(SETTINGS.data_dir);
  fireEvent.change(screen.getByLabelText("Profile setting"), { target: { value: "light" } });
  await waitFor(() => expect(screen.getByTestId("profile")).toHaveTextContent("Light"));
});

test("keyring test reports success", async () => {
  fakeCore();
  renderAt("/settings");
  fireEvent.click(await screen.findByRole("button", { name: "Test keyring" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Keyring works");
});

test("a clear message when the core is not reachable", async () => {
  vi.stubEnv("VITE_CORE_URL", "http://127.0.0.1:9");
  vi.stubEnv("VITE_CORE_TOKEN", "x".repeat(43));
  vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
  renderAt("/settings");
  expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the OfferSeer core");
});

test("stage chip: dot in stage colour, text stays dark", () => {
  render(<StageChip stage="Ghosted" />);
  const chip = screen.getByText("Ghosted");
  expect(chip).toHaveStyle({ background: "#FBEFE3" });
  expect(chip.querySelector(".chip-dot")).toHaveStyle({ background: "#B5600D" });
});

test("ghosting thresholds can be changed in Settings", async () => {
  const { calls } = fakeCore();
  renderAt("/settings");
  const field = await screen.findByLabelText(/After applying or a recruiter approach/);
  fireEvent.change(field, { target: { value: "21" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText(/Saved\. Applications are checked again now\./)).toBeInTheDocument();
  expect(calls.find((c) => c.method === "PUT" && c.path === "/api/settings/ghosting")?.body).toEqual({
    after_apply_days: 21,
    after_interview_days: 14,
  });
});
