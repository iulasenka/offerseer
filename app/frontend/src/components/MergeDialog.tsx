import { useEffect, useId, useMemo, useState } from "react";
import { applicationsApi, CHANNEL_LABEL, type ApplicationSummary } from "../lib/core";
import { shortDate } from "../lib/pipeline";
import { StageChip } from "./StageChip";

type Props = {
  apps: ApplicationSummary[]; // two or more applications that are the same one
  keep?: string; // suggested application to keep
  reasons?: string[]; // why they look like duplicates
  onMerged: (keptId: string, hiddenEvents: number) => void;
  onNotDuplicates?: () => void; // only for suggestions
  onCancel: () => void;
  position?: string; // e.g. "1 of 3"
};

const distinct = (values: string[]) => [...new Set(values)];

/** Fold several applications into one: choose which to keep, and which company and role name to use. */
export function MergeDialog({ apps, keep, reasons, onMerged, onNotDuplicates, onCancel, position }: Props) {
  const f = useId();
  const [keepId, setKeepId] = useState(keep ?? apps[0].id);
  const kept = apps.find((a) => a.id === keepId) ?? apps[0];
  const companies = useMemo(() => distinct(apps.filter((a) => a.company_disclosed).map((a) => a.company)), [apps]);
  const roles = useMemo(() => distinct(apps.map((a) => a.role_title).filter((r) => r !== "Unknown role")), [apps]);
  const [company, setCompany] = useState<string | null>(null);
  const [role, setRole] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  // Defaults follow the kept application, unless it has no name/role and another one does.
  const companyChoice = company ?? (kept.company_disclosed ? kept.company : companies[0]) ?? null;
  const roleChoice = role ?? (kept.role_title !== "Unknown role" ? kept.role_title : roles[0]) ?? null;

  async function merge() {
    setBusy(true);
    setError(null);
    try {
      const r = await applicationsApi.merge(keepId, {
        merge_ids: apps.filter((a) => a.id !== keepId).map((a) => a.id),
        company: companies.length > 1 || !kept.company_disclosed ? companyChoice : null,
        role_title: roles.length > 1 || kept.role_title === "Unknown role" ? roleChoice : null,
      });
      onMerged(keepId, r.hidden_events);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  async function notSame() {
    setBusy(true);
    try {
      await applicationsApi.notDuplicates(apps.map((a) => a.id));
      onNotDuplicates?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop">
      <div className="modal merge" role="dialog" aria-modal="true" aria-labelledby={`${f}-t`}>
        <h2 id={`${f}-t`}>
          Merge {apps.length} applications{position && <span className="muted small"> · {position}</span>}
        </h2>
        {reasons && reasons.length > 0 && <p className="muted">They look like the same one: {reasons.join(", ")}.</p>}

        <fieldset className="merge-options">
          <legend>Keep</legend>
          {apps.map((a) => (
            <label key={a.id} className={`merge-card${a.id === keepId ? " on" : ""}`}>
              <input type="radio" name={`${f}-keep`} checked={a.id === keepId} onChange={() => setKeepId(a.id)} />
              <span>
                <strong>{a.company}</strong> — {a.role_title}
                <span className="muted small block">
                  {CHANNEL_LABEL[a.channel]}
                  {a.via ? ` · ${a.via}` : ""} · applied {shortDate(a.applied_on)} · last activity{" "}
                  {shortDate(a.last_activity_at)}
                </span>
              </span>
              <StageChip stage={a.current_stage} />
            </label>
          ))}
        </fieldset>

        {(companies.length > 1 || roles.length > 1) && (
          <div className="form-grid">
            {companies.length > 1 && (
              <label>
                Company name
                <select value={companyChoice ?? ""} onChange={(e) => setCompany(e.target.value)}>
                  {companies.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
            )}
            {roles.length > 1 && (
              <label>
                Role
                <select value={roleChoice ?? ""} onChange={(e) => setRole(e.target.value)}>
                  {roles.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </label>
            )}
          </div>
        )}

        <p className="note-box">
          Their stage history, notes and emails are combined into one timeline, in date order; repeated or
          backward steps are hidden. Details the kept one is missing are filled in from the others.
          {companies.length > 1 && " The other company name is remembered, so new emails under it find this application."}
        </p>
        {error && (
          <p className="form-problems" role="alert">
            {error}
          </p>
        )}
        <div className="modal-actions">
          {onNotDuplicates && (
            <button className="btn" type="button" disabled={busy} onClick={() => void notSame()}>
              Not the same
            </button>
          )}
          <button className="btn" type="button" onClick={onCancel}>
            Cancel
          </button>
          <button className="btn p" type="button" disabled={busy} onClick={() => void merge()}>
            {busy ? "Merging…" : "Merge"}
          </button>
        </div>
      </div>
    </div>
  );
}

/** "Merge with…": pick the other application(s) that are the same as this one. */
export function MergePicker({ current, all, onPicked, onCancel }: {
  current: ApplicationSummary;
  all: ApplicationSummary[];
  onPicked: (others: ApplicationSummary[]) => void;
  onCancel: () => void;
}) {
  const f = useId();
  const [query, setQuery] = useState(current.company_disclosed ? current.company.split(" ")[0] : "");
  const [picked, setPicked] = useState<string[]>([]);
  const q = query.trim().toLowerCase();
  const options = all.filter(
    (a) => a.id !== current.id && (!q || `${a.company} ${a.role_title} ${a.via ?? ""}`.toLowerCase().includes(q)),
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  return (
    <div className="modal-backdrop">
      <div className="modal merge" role="dialog" aria-modal="true" aria-labelledby={`${f}-t`}>
        <h2 id={`${f}-t`}>Merge with…</h2>
        <p className="muted">
          Choose the applications that are the same as <strong>{current.company} — {current.role_title}</strong>.
        </p>
        <label className="block-field">
          Search
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Company or role" />
        </label>
        <div className="merge-options">
          {options.length === 0 && <p className="muted">No other applications match.</p>}
          {options.map((a) => (
            <label key={a.id} className={`merge-card${picked.includes(a.id) ? " on" : ""}`}>
              <input
                type="checkbox"
                checked={picked.includes(a.id)}
                onChange={(e) => setPicked((p) => (e.target.checked ? [...p, a.id] : p.filter((x) => x !== a.id)))}
              />
              <span>
                <strong>{a.company}</strong> — {a.role_title}
                <span className="muted small block">applied {shortDate(a.applied_on)}</span>
              </span>
              <StageChip stage={a.current_stage} />
            </label>
          ))}
        </div>
        <div className="modal-actions">
          <button className="btn" type="button" onClick={onCancel}>
            Cancel
          </button>
          <button
            className="btn p"
            type="button"
            disabled={picked.length === 0}
            onClick={() => onPicked(all.filter((a) => picked.includes(a.id)))}
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
