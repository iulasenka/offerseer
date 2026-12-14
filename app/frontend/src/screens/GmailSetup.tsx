import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { GmailRulesEditor } from "../components/GmailRules";
import { useConnections } from "../lib/connections";
import { gmailApi, type GmailRules } from "../lib/core";
import { GOOGLE_LINKS, openExternal } from "../lib/external";

/** SetupGmail (step 1: sign in) and SetupGmailDone (step 2: choose emails) mockups. */
export function GmailSetup() {
  const { gmail } = useConnections();
  const [params, setParams] = useSearchParams();
  const c = gmail?.connection;
  const onRules = params.get("step") === "rules" && c != null;
  return (
    <>
      <div className="page-head">
        <div>
          <p className="muted small">Connections · Gmail · step {onRules ? 2 : 1} of 2</p>
          <h1>{onRules ? "Choose which emails to import" : "Connect Gmail"}</h1>
        </div>
      </div>
      {onRules ? <RulesStep /> : <SignInStep onDone={() => setParams({ step: "rules" })} />}
    </>
  );
}

function SignInStep({ onDone }: { onDone: () => void }) {
  const { gmail, set } = useConnections();
  const [address, setAddress] = useState(gmail?.connection?.account ?? "");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      set(await gmailApi.connect(address, password));
      setPassword("");
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="setup-grid">
      <form className="card" onSubmit={submit} aria-label="Connect Gmail">
        <p>
          OfferSeer copies your job-related emails from Gmail to this computer. To do that it uses an{" "}
          <strong>app password</strong>: a separate 16-character password just for OfferSeer. You never type your
          Google password here, and you can revoke the app password at any time.
        </p>
        <ol className="steps">
          <li>
            <strong>Turn on 2-Step Verification</strong> in your Google account, if it isn't on already. Google only
            offers app passwords when it is.{" "}
            <button type="button" className="link-btn" onClick={() => void openExternal(GOOGLE_LINKS.twoStep)}>
              Open Google security settings ↗
            </button>
          </li>
          <li>
            <strong>Create an app password</strong> and name it "OfferSeer". Google shows it once, so copy it.{" "}
            <button type="button" className="link-btn" onClick={() => void openExternal(GOOGLE_LINKS.appPasswords)}>
              Open Google app passwords ↗
            </button>
          </li>
          <li>
            <strong>Paste it below.</strong>
          </li>
        </ol>
        <div className="form-grid">
          <label>
            Gmail address
            <input
              type="email"
              autoComplete="email"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              placeholder="your.name@gmail.com"
              required
            />
          </label>
          <label>
            App password
            <input
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="xxxx xxxx xxxx xxxx"
              required
            />
          </label>
          <p className="muted small wide">
            Stored in this computer's keychain (Windows Credential Manager or GNOME Keyring), never in OfferSeer's files
            or backups.
          </p>
        </div>
        {gmail && !gmail.keyring_available && (
          <p className="form-problems">
            No secure keychain found on this device, so OfferSeer won't store an app password. On Linux, install and
            unlock GNOME Keyring, then try again.
          </p>
        )}
        {error && (
          <p className="form-problems" role="alert">
            {error}
          </p>
        )}
        <div className="head-actions">
          <button className="btn p" type="submit" disabled={busy || !address.trim() || !password.trim()}>
            {busy ? "Connecting to Gmail…" : "Connect and test"}
          </button>
          <Link className="btn" to="/connections">
            Skip for now
          </Link>
        </div>
      </form>
      <aside className="card side-notes">
        <h2>What OfferSeer will do</h2>
        <ul className="ticks">
          <li>Read only the emails that match your job-search rules (you'll see and edit them next)</li>
          <li>Copy them to this computer and check for new ones every 15 minutes while the app is open</li>
        </ul>
        <h2>What it will never do</h2>
        <ul className="nevers">
          <li>Send, delete, move or label emails</li>
          <li>Mark emails as read (it opens your mailbox read-only)</li>
          <li>Upload your emails anywhere</li>
        </ul>
        <h2>Can't create an app password?</h2>
        <p className="muted small">
          Some accounts (Advanced Protection, work or school) don't allow them.{" "}
          <button type="button" className="link-btn" onClick={() => void openExternal(GOOGLE_LINKS.help)}>
            Google's help on app passwords ↗
          </button>
        </p>
      </aside>
    </div>
  );
}

function RulesStep() {
  const { gmail, set } = useConnections();
  const navigate = useNavigate();
  const c = gmail!.connection!;
  const [rules, setRules] = useState<GmailRules>(c.rules);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      set(await gmailApi.startImport(rules));
      navigate("/connections");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <div className="setup-grid">
      <section className="card">
        <p className="ok">Connected to {c.account} · read-only. Password saved in the system keychain.</p>
        <p className="muted">
          Only emails that match these rules are copied. Everything else in your mailbox is never downloaded.
        </p>
        <GmailRulesEditor rules={rules} onChange={setRules} savedQuery={c.query} />
        {error && (
          <p className="form-problems" role="alert">
            {error}
          </p>
        )}
        <div className="head-actions">
          <button className="btn p" type="button" disabled={busy} onClick={() => void start()}>
            {busy ? "Starting…" : "Start importing"}
          </button>
          <Link className="btn" to="/connections/gmail/setup">
            Back
          </Link>
        </div>
      </section>
      <aside className="card side-notes">
        <h2>What happens next</h2>
        <ul className="ticks">
          <li>Matching emails download in the background. You can carry on using the app.</li>
          <li>After that, only new matching emails are fetched, every 15 minutes while the app is open.</li>
          <li>You can change these rules later in Connections. Emails already imported stay.</li>
        </ul>
        <p className="muted small">
          Grouping emails into applications comes in the next stage; for now they're stored on this computer.
        </p>
      </aside>
    </div>
  );
}
