import { useState } from "react";
import { coreApi, type KeyringTest, type Profile } from "../lib/core";
import { useSettings } from "../lib/settings";

const PROFILE_LABEL: Record<Profile, string> = { compute: "Compute", light: "Light" };

export function SettingsScreen() {
  const { settings, error, reload } = useSettings();
  const [saving, setSaving] = useState(false);
  const [keyring, setKeyring] = useState<KeyringTest | null>(null);
  const [testing, setTesting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  if (error) {
    return (
      <>
        <h1>Settings</h1>
        <section className="card" role="alert">
          <h2>Can't reach the OfferSeer core</h2>
          <p className="muted">{error}</p>
          <button className="btn" type="button" onClick={() => void reload()}>
            Try again
          </button>
        </section>
      </>
    );
  }
  if (!settings) return <h1>Settings</h1>;

  const { device, hardware } = settings;

  async function changeProfile(value: string) {
    setSaving(true);
    setActionError(null);
    try {
      await coreApi.setProfile(value === "auto" ? null : (value as Profile));
      await reload();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  async function testKeyring() {
    setTesting(true);
    setActionError(null);
    try {
      setKeyring(await coreApi.keyringTest());
    } catch (err) {
      setActionError(err instanceof Error ? err.message : String(err));
    } finally {
      setTesting(false);
    }
  }

  return (
    <>
      <h1>Settings</h1>
      {actionError && (
        <p className="error" role="alert">
          {actionError}
        </p>
      )}

      <section className="card" aria-labelledby="dev-h">
        <h2 id="dev-h">This device</h2>
        <dl className="facts">
          <dt>Name</dt>
          <dd>{device.name}</dd>
          <dt>Profile</dt>
          <dd>
            <strong data-testid="profile">{PROFILE_LABEL[device.profile]}</strong>{" "}
            <span className="muted">
              {device.profile === "compute"
                ? "runs transcription and local AI"
                : "skips heavy AI; the compute device processes it"}
            </span>
          </dd>
          <dt>
            <label htmlFor="profile-select">Profile setting</label>
          </dt>
          <dd>
            <select
              id="profile-select"
              value={device.profile_override ?? "auto"}
              disabled={saving}
              onChange={(e) => void changeProfile(e.target.value)}
            >
              <option value="auto">Automatic (detected: {PROFILE_LABEL[device.detected_profile]})</option>
              <option value="compute">Always compute</option>
              <option value="light">Always light</option>
            </select>
          </dd>
          <dt>Hardware</dt>
          <dd>
            {hardware.os} · {hardware.ram_gb} GB RAM · {hardware.gpu ?? "no NVIDIA GPU"}
          </dd>
        </dl>
      </section>

      <section className="card" aria-labelledby="data-h">
        <h2 id="data-h">Your data</h2>
        <p className="muted">Everything is stored only in this folder on this device.</p>
        <dl className="facts">
          <dt>Data folder</dt>
          <dd>
            <code data-testid="data-dir">{settings.data_dir}</code>
          </dd>
          <dt>Database</dt>
          <dd>
            <code>{settings.db_path}</code> · schema version {settings.schema_version}
          </dd>
        </dl>
      </section>

      <section className="card" aria-labelledby="sec-h">
        <h2 id="sec-h">Passwords and tokens</h2>
        <p className="muted">
          Passwords and sign-in tokens are kept in your operating system's keyring, never in the data folder.
        </p>
        <dl className="facts">
          <dt>Keyring</dt>
          <dd>
            {settings.keyring.available ? "Available" : "Not available"} · <code>{settings.keyring.backend}</code>
          </dd>
        </dl>
        <button className="btn" type="button" onClick={() => void testKeyring()} disabled={testing}>
          {testing ? "Testing…" : "Test keyring"}
        </button>
        {keyring && (
          <p className={keyring.ok ? "ok" : "error"} role="status">
            {keyring.ok
              ? "Keyring works: a test secret was saved, read back and deleted."
              : `Keyring test failed: ${keyring.error}`}
          </p>
        )}
      </section>

      <p className="muted small">OfferSeer {settings.version}</p>
    </>
  );
}
