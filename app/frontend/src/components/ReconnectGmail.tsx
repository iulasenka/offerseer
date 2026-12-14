import { useEffect, useId, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { useConnections } from "../lib/connections";
import { gmailApi } from "../lib/core";
import { GOOGLE_LINKS, openExternal } from "../lib/external";
import { when } from "../lib/time";

/** ReconnectGmailDialog mockup. */
export function ReconnectGmail({ onClose }: { onClose: () => void }) {
  const id = useId();
  const navigate = useNavigate();
  const { gmail, set } = useConnections();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const c = gmail?.connection;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!c) return null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      set(await gmailApi.reconnect(password));
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop">
      <form className="modal narrow" role="dialog" aria-modal="true" aria-labelledby={`${id}-t`} onSubmit={submit}>
        <h2 id={`${id}-t`}>Reconnect Gmail</h2>
        {c.status === "needs_reconnect" ? (
          <p>
            <strong>
              Google stopped accepting OfferSeer's app password
              {c.broken_since ? ` on ${when(c.broken_since)}` : ""}.
            </strong>{" "}
            This usually means you changed your Google password (which removes all app passwords) or deleted the
            OfferSeer app password.
          </p>
        ) : (
          <p>Give OfferSeer a new app password to start checking Gmail again.</p>
        )}
        <dl className="facts">
          <dt>Account</dt>
          <dd>
            {c.account}{" "}
            <button type="button" className="link-btn" onClick={() => navigate("/connections/gmail/setup")}>
              Use a different account
            </button>
          </dd>
        </dl>
        <ol className="steps">
          <li>
            Create a new app password named "OfferSeer".{" "}
            <button type="button" className="link-btn" onClick={() => void openExternal(GOOGLE_LINKS.appPasswords)}>
              Open Google app passwords ↗
            </button>
          </li>
          <li>
            <label className="block-field">
              New app password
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
          </li>
        </ol>
        <p className="note-box">
          <strong>Nothing is lost.</strong> Once reconnected, OfferSeer picks up from the last email it saw
          {c.last_message_at ? ` (${when(c.last_message_at)})` : ""} and imports everything since, without
          duplicates. This fixes Gmail on this device only; other devices keep their own app password.
        </p>
        {error && (
          <p className="form-problems" role="alert">
            {error}
          </p>
        )}
        <div className="modal-actions">
          <button className="btn" type="button" onClick={onClose}>
            Later
          </button>
          <button className="btn p" type="submit" disabled={busy || !password.trim()}>
            {busy ? "Checking…" : "Reconnect and catch up"}
          </button>
        </div>
      </form>
    </div>
  );
}
