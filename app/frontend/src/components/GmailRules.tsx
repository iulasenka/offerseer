import { useId, useState } from "react";
import { gmailApi, type GmailPreview, type GmailRules } from "../lib/core";
import { todayIso } from "../lib/pipeline";
import { when } from "../lib/time";

type Props = {
  rules: GmailRules;
  onChange: (rules: GmailRules) => void;
  /** The Gmail search the server built for the saved rules, shown when you switch to "Advanced". */
  savedQuery?: string | null;
};

/** The import rules form (SetupGmailDone mockup), with a preview of what they match. */
export function GmailRulesEditor({ rules, onChange, savedQuery }: Props) {
  const id = useId();
  const [preview, setPreview] = useState<GmailPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const advanced = rules.custom_query !== null;
  const set = (patch: Partial<GmailRules>) => {
    setPreview(null);
    onChange({ ...rules, ...patch });
  };

  async function runPreview() {
    setPreviewing(true);
    setError(null);
    try {
      setPreview(await gmailApi.preview(rules));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPreviewing(false);
    }
  }

  function toggleAdvanced(on: boolean) {
    set({ custom_query: on ? (preview?.query ?? savedQuery ?? "") : null });
  }

  return (
    <div className="rules">
      <fieldset className="rule-list" disabled={advanced}>
        <legend>Import emails</legend>
        <label className="check">
          <input
            type="checkbox"
            checked={rules.from_hiring_systems}
            onChange={(e) => set({ from_hiring_systems: e.target.checked })}
          />
          From hiring systems (Greenhouse, Lever, Workday, Ashby and 14 more)
        </label>
        <label className="check">
          <input type="checkbox" checked={rules.keywords} onChange={(e) => set({ keywords: e.target.checked })} />
          Subject mentions application, interview, offer, "unfortunately", "next steps"…
        </label>
        <div className="check-with-input">
          <label className="check">
            <input
              type="checkbox"
              checked={rules.label !== null}
              onChange={(e) => set({ label: e.target.checked ? "JobSearch" : null })}
            />
            Everything with my Gmail label
          </label>
          {rules.label !== null && (
            <input
              aria-label="Gmail label"
              value={rules.label}
              maxLength={100}
              onChange={(e) => set({ label: e.target.value })}
            />
          )}
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={rules.skip_promotions}
            onChange={(e) => set({ skip_promotions: e.target.checked })}
          />
          Skip job alerts and newsletters (Gmail's Promotions and Social tabs)
        </label>
        <label className="inline-field">
          From
          <input type="date" value={rules.since} max={todayIso()}
            onChange={(e) => e.target.value && set({ since: e.target.value })} />
        </label>
      </fieldset>

      <label className="check">
        <input type="checkbox" checked={advanced} onChange={(e) => toggleAdvanced(e.target.checked)} />
        Advanced: edit as a Gmail search
      </label>
      {advanced && (
        <div className="block-field">
          <label htmlFor={`${id}-q`}>Gmail search</label>
          <textarea
            id={`${id}-q`}
            rows={3}
            maxLength={2000}
            value={rules.custom_query ?? ""}
            onChange={(e) => set({ custom_query: e.target.value })}
          />
          <span className="muted small">Same syntax as the Gmail search box. Only matching emails are copied.</span>
        </div>
      )}

      <div className="preview-row">
        <button className="btn" type="button" onClick={() => void runPreview()} disabled={previewing}>
          {previewing ? "Checking Gmail…" : "Preview"}
        </button>
        {preview && (
          <strong role="status">
            {preview.count} email{preview.count === 1 ? "" : "s"} match
          </strong>
        )}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {preview && preview.newest.length > 0 && (
        <table className="t preview-table">
          <caption className="muted small">The newest {preview.newest.length}, a sample of what will be imported</caption>
          <thead>
            <tr>
              <th scope="col">Subject</th>
              <th scope="col">From</th>
              <th scope="col">Date</th>
            </tr>
          </thead>
          <tbody>
            {preview.newest.map((m, i) => (
              <tr key={i}>
                <td>{m.subject ?? "(no subject)"}</td>
                <td>{m.from_name || m.from_addr}</td>
                <td>{when(m.sent_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
