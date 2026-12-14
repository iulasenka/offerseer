/**
 * Talking to the local core (Python, on 127.0.0.1).
 * In the app window, the Go shell (Wails) tells us the core's port and per-launch token.
 * In browser-only development (make dev-web), they come from Vite env variables.
 */

export type CoreConnection = { baseUrl: string; token: string };

let connection: Promise<CoreConnection> | null = null;

type WailsApp = { CoreConnection: () => Promise<CoreConnection> };

/** Methods the Go shell exposes (see app/app.go), present only inside the app window. */
function wailsApp(): WailsApp | undefined {
  return (window as unknown as { go?: { main?: { App?: WailsApp } } }).go?.main?.App;
}

async function resolveConnection(): Promise<CoreConnection> {
  const shell = wailsApp();
  if (shell) return shell.CoreConnection();
  const baseUrl = import.meta.env.VITE_CORE_URL as string | undefined;
  const token = import.meta.env.VITE_CORE_TOKEN as string | undefined;
  if (!baseUrl || !token) {
    throw new Error("Core connection not configured. Start the UI with `make dev` or `make dev-web`.");
  }
  return { baseUrl, token };
}

export function getConnection(): Promise<CoreConnection> {
  connection ??= resolveConnection().catch((err) => {
    connection = null; // allow a retry
    throw err;
  });
  return connection;
}

/** Tests only: forget the cached connection. */
export function resetConnectionForTests(): void {
  connection = null;
}

export class CoreError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { baseUrl, token } = await getConnection();
  const res = await fetch(baseUrl + path, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new CoreError(typeof detail === "string" ? detail : JSON.stringify(detail), res.status);
  }
  return res.json() as Promise<T>;
}

export type Profile = "compute" | "light";

export type Settings = {
  version: string;
  schema_version: number;
  data_dir: string;
  db_path: string;
  device: {
    id: string;
    name: string;
    profile: Profile;
    detected_profile: Profile;
    profile_override: Profile | null;
  };
  hardware: { os: string; ram_gb: number; gpu: string | null };
  keyring: { backend: string; available: boolean };
};

export type KeyringTest = { backend: string; available: boolean; ok: boolean; error: string | null };

export const coreApi = {
  settings: () => api<Settings>("/api/settings"),
  setProfile: (profile_override: Profile | null) =>
    api<{ profile: Profile; profile_override: Profile | null }>("/api/settings/device-profile", {
      method: "PUT",
      body: JSON.stringify({ profile_override }),
    }),
  keyringTest: () => api<KeyringTest>("/api/settings/keyring-test", { method: "POST" }),
};
