import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { AppRoutes } from "./App";
import { StageChip } from "./components/StageChip";
import { NAV_ITEMS } from "./components/Sidebar";
import { resetConnectionForTests, type Settings } from "./lib/core";
import { SettingsProvider } from "./lib/settings";

const SETTINGS: Settings = {
  version: "0.1.0",
  schema_version: 1,
  data_dir: "/home/me/.local/share/OfferSeer",
  db_path: "/home/me/.local/share/OfferSeer/offerseer.sqlite3",
  device: { id: "01J0", name: "workstation", profile: "compute", detected_profile: "compute", profile_override: null },
  hardware: { os: "Linux 6.8", ram_gb: 31.2, gpu: "NVIDIA GeForce RTX 3080" },
  keyring: { backend: "keyring.backends.SecretService.Keyring", available: true },
};

function mockCore() {
  vi.stubEnv("VITE_CORE_URL", "http://127.0.0.1:9");
  vi.stubEnv("VITE_CORE_TOKEN", "x".repeat(43));
  const calls: { url: string; init?: RequestInit }[] = [];
  let current = structuredClone(SETTINGS);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      if (url.endsWith("/api/settings/device-profile")) {
        const { profile_override } = JSON.parse(String(init?.body));
        current.device.profile_override = profile_override;
        current.device.profile = profile_override ?? current.device.detected_profile;
        return Response.json({ profile: current.device.profile, profile_override });
      }
      if (url.endsWith("/api/settings/keyring-test"))
        return Response.json({ backend: "x", available: true, ok: true, error: null });
      if (url.endsWith("/api/settings")) return Response.json(current);
      return new Response("{}", { status: 404 });
    }),
  );
  return calls;
}

function renderAt(path: string) {
  return render(
    <SettingsProvider>
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AppRoutes />
      </MemoryRouter>
    </SettingsProvider>,
  );
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  resetConnectionForTests();
  delete (window as { go?: unknown }).go;
});

test("inside the app window, the connection comes from the Go shell", async () => {
  mockCore(); // env points elsewhere; the shell must win
  vi.unstubAllEnvs();
  const shellToken = "s".repeat(43);
  const CoreConnection = vi.fn(async () => ({ baseUrl: "http://127.0.0.1:5555", token: shellToken }));
  (window as { go?: unknown }).go = { main: { App: { CoreConnection } } };
  renderAt("/settings");
  await screen.findByTestId("profile");
  expect(CoreConnection).toHaveBeenCalledTimes(1);
  const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
  expect(url).toBe("http://127.0.0.1:5555/api/settings");
  expect(new Headers(init.headers).get("Authorization")).toBe(`Bearer ${shellToken}`);
});

test("sidebar has the 8 screens from the mockups plus Settings", async () => {
  mockCore();
  renderAt("/");
  const nav = screen.getByRole("navigation", { name: "Main" });
  const labels = within(nav).getAllByRole("link").map((a) => a.textContent);
  expect(labels).toEqual([...NAV_ITEMS.map((i) => i.label), "Settings"]);
  expect(await within(nav).findByText("Compute device · runs local AI")).toBeInTheDocument();
});

test("every request carries the per-launch token", async () => {
  const calls = mockCore();
  renderAt("/settings");
  await screen.findByTestId("profile");
  expect(calls.length).toBeGreaterThan(0);
  for (const c of calls) expect(new Headers(c.init?.headers).get("Authorization")).toBe(`Bearer ${"x".repeat(43)}`);
});

test("settings shows profile and data folder, and the profile can be overridden", async () => {
  mockCore();
  renderAt("/settings");
  expect(await screen.findByTestId("profile")).toHaveTextContent("Compute");
  expect(screen.getByTestId("data-dir")).toHaveTextContent(SETTINGS.data_dir);
  fireEvent.change(screen.getByLabelText("Profile setting"), { target: { value: "light" } });
  await waitFor(() => expect(screen.getByTestId("profile")).toHaveTextContent("Light"));
});

test("keyring test reports success", async () => {
  mockCore();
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
