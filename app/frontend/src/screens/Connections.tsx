import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { GmailRulesEditor } from "../components/GmailRules";
import { ReconnectGmail } from "../components/ReconnectGmail";
import { useConnections } from "../lib/connections";
import { gmailApi, type GmailConnection, type GmailRules, type GmailStatus } from "../lib/core";
import { dayOf, when } from "../lib/time";

const EVENT_TEXT: Record<string, string> = {
  connected: "Connected",
  import_started: "Import started",
  synced: "Checked for new emails",
  auth_failed: "Password not accepted",
  needs_reconnect: "Stopped: needs reconnecting",
  error: "Couldn't reach Gmail",
  reconnected: "Reconnected",
  rules_changed: "Import rules changed",
  disconnected: "Disconnected",
};

const STATUS_TEXT: Record<GmailConnection["status"], string> = {
  setup: "Setting up",
  connected: "Connected",
  needs_reconnect: "Needs reconnecting",
  disconnected: "Disconnected",
};

function Progress({ status }: { status: GmailStatus }) {
  const p = status.progress;
  if (!p.running) return null;
  const text = p.phase === "downloading" && p.total > 0 ? `Importing ${p.done} of ${p.total} emails…` : `Gmail: ${p.phase}…`;
  return (
    <div className="sync-progress" role="status">
      <span>{text}</span>
      {p.total > 0 && <progress max={p.total} value={p.done} aria-label="Import progress" />}
    </div>
  );
}

function GmailCard({ status, onReconnect }: { status: GmailStatus; onReconnect: () => void }) {
  const { set } = useConnections();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const c = status.connection;

  async function act(fn: () => Promise<GmailStatus>) {
    setBusy(true);
    setError(null);
    try {
      set(await fn());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  }

  if (!c || c.status === "setup") {
    return (
      <article className="source-card" aria-labelledby="gmail-h">
        <div className="source-head">
          <h3 id="gmail-h">Gmail</h3>
          <span className="pill pill-off">{c ? "Setup not finished" : "Not connected"}</span>
        </div>
        <p className="muted">
          Copies your job-related emails to this computer, read-only. You choose which emails; nothing is sent, deleted
          or marked as read.
        </p>
        {!status.keyring_available && (
          <p className="error">
            No secure keychain found on this device, so OfferSeer can't keep an app password. On Linux, install and
            unlock GNOME Keyring.
          </p>
        )}
        <div className="head-actions">
          <Link
            className="btn p"
            to={c ? "/connections/gmail/setup?step=rules" : "/connections/gmail/setup"}
            aria-disabled={!status.keyring_available}
            onClick={(e) => !status.keyring_available && e.preventDefault()}
          >
            {c ? "Finish setting up Gmail" : "Connect Gmail"}
          </Link>
        </div>
      </article>
    );
  }

  const broken = c.status === "needs_reconnect";
  return (
    <article className={`source-card${broken ? " broken" : ""}`} aria-labelledby="gmail-h">
      <div className="source-head">
        <h3 id="gmail-h">Gmail</h3>
        <span className={`pill pill-${c.status}`}>{STATUS_TEXT[c.status]}</span>
      </div>
      <p className="muted" data-testid="gmail-facts">
        {c.account} · read-only ·{" "}
        {broken ? (
          <>
            password not accepted since {when(c.broken_since)} · last email imported {when(c.last_message_at)}
          </>
        ) : (
          <>
            last checked {when(c.last_check_at)} · {c.email_count} email{c.email_count === 1 ? "" : "s"} imported since{" "}
            {dayOf(c.rules.since + "T12:00:00Z")}
          </>
        )}
      </p>
      {c.status === "connected" && c.last_error && (
        <p className="warn small">
          Last check didn't work: {c.last_error} OfferSeer tries again at the next check.
        </p>
      )}
      <Progress status={status} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="head-actions">
        {broken || c.status === "disconnected" ? (
          <button className="btn p" type="button" onClick={onReconnect}>
            Reconnect Gmail
          </button>
        ) : (
          <button
            className="btn"
            type="button"
            disabled={busy || status.progress.running}
            onClick={() => void act(gmailApi.syncNow)}
          >
            Check now
          </button>
        )}
        <button className="btn" type="button" onClick={() => navigate("/connections/gmail/rules")}>
          Edit import rules
        </button>
        {c.status !== "disconnected" &&
          (confirming ? (
            <span className="confirm">
              Forget the app password on this device? Imported emails stay.{" "}
              <button className="btn danger small-btn" type="button" disabled={busy} onClick={() => void act(gmailApi.disconnect)}>
                Disconnect
              </button>{" "}
              <button className="btn small-btn" type="button" onClick={() => setConfirming(false)}>
                Cancel
              </button>
            </span>
          ) : (
            <button className="btn danger" type="button" onClick={() => setConfirming(true)}>
              Disconnect
            </button>
          ))}
      </div>
    </article>
  );
}

function StillWorks() {
  return (
    <section className="card two-col" aria-label="What still works">
      <div>
        <h2>Still works</h2>
        <ul className="ticks">
          <li>Everything already on this computer: applications and imported emails</li>
          <li>Adding applications and notes by hand</li>
        </ul>
      </div>
      <div>
        <h2>Paused until you reconnect</h2>
        <ul className="pauses">
          <li>New emails (they'll all be imported afterwards)</li>
        </ul>
      </div>
    </section>
  );
}

export function Connections() {
  const { gmail, error, reload } = useConnections();
  const [params, setParams] = useSearchParams();
  const reconnecting = params.get("reconnect") === "gmail";
  const openReconnect = () => setParams({ reconnect: "gmail" });
  const closeReconnect = () => setParams({});

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Connections</h1>
          <p className="muted">
            Where OfferSeer gets your data. Each device keeps its own sign-ins, in its own keychain.
          </p>
        </div>
      </div>
      {error && (
        <section className="card" role="alert">
          <h2>Can't load connections</h2>
          <p className="muted">{error}</p>
          <button className="btn" type="button" onClick={() => void reload()}>
            Try again
          </button>
        </section>
      )}
      {gmail && (
        <>
          <section className="card" aria-labelledby="sources-h">
            <h2 id="sources-h">Sources</h2>
            <GmailCard status={gmail} onReconnect={openReconnect} />
            <article className="source-card future">
              <div className="source-head">
                <h3>Microsoft: OneDrive & OneNote</h3>
                <span className="pill pill-off">Coming in Stage 6</span>
              </div>
            </article>
          </section>
          {gmail.connection?.status === "needs_reconnect" && <StillWorks />}
          {gmail.history.length > 0 && (
            <section className="card" aria-labelledby="hist-h">
              <h2 id="hist-h">Connection history</h2>
              <table className="t">
                <thead>
                  <tr>
                    <th scope="col">When</th>
                    <th scope="col">Connection</th>
                    <th scope="col">What happened</th>
                  </tr>
                </thead>
                <tbody>
                  {gmail.history.map((h, i) => (
                    <tr key={i}>
                      <td>{when(h.at)}</td>
                      <td>Gmail</td>
                      <td>
                        {EVENT_TEXT[h.event] ?? h.event}
                        {h.detail && <span className="muted small block">{h.detail}</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </>
      )}
      {reconnecting && gmail?.connection && <ReconnectGmail onClose={closeReconnect} />}
    </>
  );
}

/** Edit import rules for an existing connection. */
export function GmailRulesScreen() {
  const { gmail, set } = useConnections();
  const navigate = useNavigate();
  const [rules, setRules] = useState<GmailRules | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const c = gmail?.connection;
  if (!gmail) return <h1>Gmail import rules</h1>;
  if (!c) {
    return (
      <>
        <h1>Gmail import rules</h1>
        <p className="muted">
          Gmail isn't connected. <Link to="/connections/gmail/setup">Connect Gmail</Link>
        </p>
      </>
    );
  }
  const current = rules ?? c.rules;

  async function save() {
    setSaving(true);
    setError(null);
    try {
      set(await gmailApi.setRules(current));
      if (c?.status === "connected") set(await gmailApi.syncNow());
      navigate("/connections");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Gmail import rules</h1>
          <p className="muted">
            Only emails that match these rules are copied. Emails already imported stay. New rules can match older
            emails: they're imported at the next check, without duplicates.
          </p>
        </div>
      </div>
      <section className="card">
        <GmailRulesEditor rules={current} onChange={setRules} savedQuery={c.query} />
        {error && (
          <p className="form-problems" role="alert">
            {error}
          </p>
        )}
        <div className="head-actions">
          <button className="btn p" type="button" disabled={saving} onClick={() => void save()}>
            {saving ? "Saving…" : "Save rules"}
          </button>
          <Link className="btn" to="/connections">
            Cancel
          </Link>
        </div>
      </section>
    </>
  );
}
