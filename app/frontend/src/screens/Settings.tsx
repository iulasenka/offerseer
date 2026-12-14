import { useEffect, useState } from "react";
import {
  applicationsApi,
  coreApi,
  reviewApi,
  type Ghosting,
  type KeyringTest,
  type LocalAI,
  type LocalAICheck,
  type Profile,
} from "../lib/core";
import { useApplications } from "../lib/applications";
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

      <GhostingSettings />
      <LocalAISettings />

      <p className="muted small">OfferSeer {settings.version}</p>
    </>
  );
}

function GhostingSettings() {
  const { reload } = useApplications();
  const [g, setG] = useState<Ghosting | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    applicationsApi.getGhosting().then(setG, (e) => setMsg({ ok: false, text: String(e.message ?? e) }));
  }, []);

  if (!g) return null;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    try {
      setG(await applicationsApi.setGhosting(g!));
      setMsg({ ok: true, text: "Saved. Applications are checked again now." });
      await reload();
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : String(err) });
    }
  }

  const field = (key: keyof Ghosting, label: string) => (
    <label>
      {label}
      <span className="inline-input">
        <input
          type="number"
          min={1}
          max={365}
          value={g[key]}
          onChange={(e) => setG({ ...g, [key]: Number(e.target.value) })}
        />{" "}
        days
      </span>
    </label>
  );

  return (
    <section className="card" aria-labelledby="ghost-h">
      <h2 id="ghost-h">Ghosting</h2>
      <p className="muted">An application is marked Ghosted when nothing has happened for this long.</p>
      <form className="ghost-form" onSubmit={save}>
        {field("after_apply_days", "After applying or a recruiter approach")}
        {field("after_interview_days", "After a screening or interview")}
        <button type="submit" className="btn">
          Save
        </button>
      </form>
      {msg && (
        <p className={msg.ok ? "ok" : "error"} role="status">
          {msg.text}
        </p>
      )}
    </section>
  );
}

function LocalAISettings() {
  const { settings } = useSettings();
  const [ai, setAi] = useState<LocalAI | null>(null);
  const [check, setCheck] = useState<LocalAICheck | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    reviewApi.localAI().then(setAi, (e) => setMsg({ ok: false, text: String(e.message ?? e) }));
  }, []);

  if (!ai) return null;
  const light = settings?.device.profile === "light";

  async function save(e: React.FormEvent) {
    e.preventDefault();
    try {
      setAi(await reviewApi.setLocalAI(ai!));
      setMsg({ ok: true, text: "Saved." });
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : String(err) });
    }
  }

  async function test() {
    setTesting(true);
    setMsg(null);
    try {
      setCheck(await reviewApi.testLocalAI());
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : String(err) });
    } finally {
      setTesting(false);
    }
  }

  return (
    <section className="card" aria-labelledby="ai-h">
      <h2 id="ai-h">Local AI for sorting emails</h2>
      <p className="muted">
        Emails the rules don't recognise are read by a model running on this computer through{" "}
        <a href="https://ollama.com" target="_blank" rel="noreferrer">
          Ollama
        </a>
        . Email text never leaves the device. Anything it isn't sure about still goes to the review queue.
        {light && " This is a light device, so local AI doesn't run here: unrecognised emails go straight to review."}
      </p>
      <form className="ghost-form" onSubmit={(e) => void save(e)}>
        <label className="check">
          <input type="checkbox" checked={ai.enabled} onChange={(e) => setAi({ ...ai, enabled: e.target.checked })} />
          Use local AI
        </label>
        <label>
          Model
          <input value={ai.model} onChange={(e) => setAi({ ...ai, model: e.target.value })} disabled={!ai.enabled} />
        </label>
        <button className="btn" type="submit">
          Save AI settings
        </button>
        <button className="btn" type="button" onClick={() => void test()} disabled={testing}>
          {testing ? "Checking…" : "Check Ollama"}
        </button>
      </form>
      {check && (
        <p className={check.available ? "ok" : "error"} role="status">
          {check.available
            ? `Ready: ${ai.model} is installed.`
            : check.error ?? "Not available."}
          {!check.available && check.models.length === 0 && (
            <span className="muted small block">
              Install Ollama (https://ollama.com/download), then run <code>ollama pull {ai.model}</code>.
            </span>
          )}
        </p>
      )}
      {msg && (
        <p className={msg.ok ? "ok" : "error"} role="status">
          {msg.text}
        </p>
      )}
    </section>
  );
}
