import { useCallback, useEffect, useId, useMemo, useState, type FormEvent } from "react";
import { StageChip } from "../components/StageChip";
import { useApplications } from "../lib/applications";
import { useConnections } from "../lib/connections";
import {
  applicationsApi,
  LABEL_TEXT,
  reviewApi,
  type EmailLabel,
  type ReviewCandidate,
  type ReviewDetail,
  type ReviewSummary,
} from "../lib/core";
import { openExternal } from "../lib/external";
import { localDay, todayIso } from "../lib/pipeline";
import { when } from "../lib/time";

const LABELS = Object.keys(LABEL_TEXT) as EmailLabel[];
const NEW = "__new__";
const NO_CHANGE = "";
/** Stages a new application can start in, by email type. */
const NEW_APP_STAGES = ["Approached", "Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer", "Rejected"];
const DEFAULT_NEW_STAGE: Partial<Record<EmailLabel, string>> = {
  application_received: "Acknowledged",
  recruiter_outreach: "Approached",
  interview_invite: "Screening",
  offer: "Offer",
  rejection: "Rejected",
};

function guess(item: ReviewSummary): string {
  const parts = [item.ats ?? (item.from_addr?.includes("@") ? "Direct email" : null)];
  if (item.label) parts.push(`guess: ${LABEL_TEXT[item.label]} · ${Math.round((item.confidence ?? 0) * 100)}%`);
  if (item.candidate_count > 1) parts.push(`${item.candidate_count} matching applications`);
  return parts.filter(Boolean).join(" · ");
}

export function Review() {
  const { triage, setTriage, reload: reloadStatus } = useConnections();
  const [items, setItems] = useState<ReviewSummary[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const { items } = await reviewApi.list();
      setItems(items);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const generation = triage?.generation;
  useEffect(() => {
    void load();
  }, [load, generation]);

  // Skipped items go to the end of the list.
  const ordered = useMemo(
    () => (items ? [...items.filter((i) => !skipped.includes(i.id)), ...items.filter((i) => skipped.includes(i.id))] : []),
    [items, skipped],
  );
  const current = ordered.find((i) => i.id === selected) ?? ordered[0];

  function next(after: string) {
    const rest = ordered.filter((i) => i.id !== after);
    setSelected(rest[0]?.id ?? null);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Review queue</h1>
          <p className="muted">
            {items === null
              ? "Loading…"
              : items.length === 0
                ? "Nothing to review."
                : `${items.length} email${items.length === 1 ? "" : "s"} the app wasn't confident about. Your fixes are remembered and applied to similar emails next time.`}
          </p>
        </div>
        <ProcessingStatus />
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {items && items.length === 0 && (
        <section className="card empty">
          <p className="muted">
            {triage && triage.counts.auto + triage.counts.confirmed + triage.counts.ignored > 0
              ? `All ${triage.counts.auto + triage.counts.confirmed + triage.counts.ignored} processed emails are sorted.`
              : "Emails appear here once Gmail is connected and the app has looked at them."}
          </p>
        </section>
      )}
      {current && (
        <div className="list-and-detail">
          <section className="card review-list" aria-label="Emails to review">
            <ul>
              {ordered.map((i) => (
                <li key={i.id}>
                  <button
                    type="button"
                    className={`review-row${i.id === current.id ? " selected" : ""}`}
                    aria-current={i.id === current.id}
                    onClick={() => setSelected(i.id)}
                  >
                    <strong>"{i.subject ?? "(no subject)"}"</strong>
                    <span className="muted small">
                      {i.from_addr} · {guess(i)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <ReviewForm
            key={current.id}
            id={current.id}
            onDone={(status) => {
              if (status) setTriage(status);
              next(current.id);
              void load();
              void reloadStatus();
            }}
            onSkip={() => {
              setSkipped((s) => [...s.filter((x) => x !== current.id), current.id]);
              next(current.id);
            }}
          />
        </div>
      )}
    </>
  );
}

function ProcessingStatus() {
  const { triage, setTriage } = useConnections();
  if (!triage) return null;
  const p = triage.progress;
  return (
    <div className="head-actions">
      {p.running ? (
        <span role="status" className="muted">
          Sorting emails… {p.done} of {p.total}
        </span>
      ) : triage.unprocessed > 0 ? (
        <button className="btn" type="button" onClick={() => void reviewApi.run().then(setTriage)}>
          Sort {triage.unprocessed} new email{triage.unprocessed === 1 ? "" : "s"}
        </button>
      ) : null}
    </div>
  );
}

function ReviewForm({ id, onDone, onSkip }: { id: string; onDone: (s?: Awaited<ReturnType<typeof reviewApi.confirm>>) => void; onSkip: () => void }) {
  const f = useId();
  const { apps } = useApplications();
  const [d, setD] = useState<ReviewDetail | null>(null);
  const [label, setLabel] = useState<EmailLabel>("other");
  const [appId, setAppId] = useState("");
  const [other, setOther] = useState<ReviewCandidate | null>(null);
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [stage, setStage] = useState(NO_CHANGE);
  const [on, setOn] = useState("");
  const [remember, setRemember] = useState(false);
  const [wholeSender, setWholeSender] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    reviewApi.get(id).then(
      (x) => {
        if (!live) return;
        setD(x);
        const l = x.label ?? "other";
        setLabel(l);
        const first = x.application_id ?? x.candidates[0]?.id ?? (l !== "other" ? NEW : "");
        setAppId(first);
        setCompany(x.company ?? "");
        setRole(x.role_title ?? "");
        // The same day the core would pick: the local day it was sent, and never after today.
        const sentOn = localDay(x.sent_at);
        const today = todayIso();
        setOn(sentOn > today ? today : sentOn);
        const cand = x.candidates.find((c) => c.id === first);
        const proposed = x.proposed_stage ?? "";
        if (first === NEW) setStage(proposed || DEFAULT_NEW_STAGE[l] || "Applied");
        else setStage(cand?.allowed_moves.some((m) => m.to === proposed) ? proposed : NO_CHANGE);
      },
      (e) => live && setError(String(e.message ?? e)),
    );
    return () => {
      live = false;
    };
  }, [id]);

  const chosen: ReviewCandidate | null = useMemo(
    () => d?.candidates.find((c) => c.id === appId) ?? (other?.id === appId ? other : null),
    [d, appId, other],
  );

  async function pickOther(value: string) {
    setAppId(value);
    setStage(NO_CHANGE);
    if (value === NEW || d?.candidates.some((c) => c.id === value)) return;
    const a = await applicationsApi.get(value);
    setOther({ id: a.id, company: a.company, role_title: a.role_title, current_stage: a.current_stage, allowed_moves: a.allowed_moves });
  }

  async function submit(e: FormEvent, asOther = false) {
    e.preventDefault();
    if (!d) return;
    const l = asOther ? "other" : label;
    setBusy(true);
    setError(null);
    try {
      const status = await reviewApi.confirm(d.id, {
        label: l,
        ...(l === "other"
          ? {}
          : appId === NEW
            ? {
                new_application: {
                  company: company.trim() || null,
                  role_title: role.trim() || "Unknown role",
                  channel: l === "recruiter_outreach" ? "recruiter" : "company_site",
                  ...(company.trim() ? {} : { client_disclosed: false, recruiter_type: "agency", recruiter_organisation: d.from_name ?? d.from_addr }),
                  ...(l === "recruiter_outreach" ? { recruiter_name: d.from_name } : {}),
                },
                to_stage: stage || "Applied",
              }
            : { application_id: appId, to_stage: stage || null }),
        occurred_on: on || null,
        remember,
        remember_whole_sender: wholeSender,
      });
      onDone(status);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  if (error && !d) return <section className="card detail" role="alert">{error}</section>;
  if (!d) return <section className="card detail">Loading…</section>;

  const stageOptions = appId === NEW ? NEW_APP_STAGES : (chosen?.allowed_moves.map((m) => m.to) ?? []);
  const others = (apps ?? []).filter((a) => !d.candidates.some((c) => c.id === a.id));

  return (
    <form className="card detail review-detail" onSubmit={(e) => void submit(e)} aria-labelledby={`${f}-s`}>
      <p className="muted small">
        From {d.from_name ? `${d.from_name} <${d.from_addr}>` : d.from_addr} · {when(d.sent_at)} · Gmail
        {d.gmail_url && (
          <>
            {" · "}
            <button type="button" className="link-btn small" onClick={() => void openExternal(d.gmail_url!)}>
              Open in Gmail ↗
            </button>
          </>
        )}
      </p>
      <h2 id={`${f}-s`}>{d.subject ?? "(no subject)"}</h2>
      <div className="email-body" tabIndex={0} aria-label="Email text">
        {d.body_text || <span className="muted">(no text)</span>}
      </div>
      {d.reason && (
        <p className="note-box">
          <strong>Why the app is unsure:</strong> {d.reason}
        </p>
      )}
      {label !== "other" && chosen && stage && (
        <p className="stage-preview">
          Stage if you confirm: <StageChip stage={chosen.current_stage} /> → <StageChip stage={stage} />
        </p>
      )}

      <div className="form-grid">
        <label>
          Type
          <select value={label} onChange={(e) => setLabel(e.target.value as EmailLabel)}>
            {LABELS.map((l) => (
              <option key={l} value={l}>
                {LABEL_TEXT[l]}
              </option>
            ))}
          </select>
        </label>
        {label !== "other" && (
          <>
            <label>
              Application
              <select value={appId} onChange={(e) => void pickOther(e.target.value)}>
                {appId === "" && <option value="">Choose…</option>}
                {d.candidates.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.company} — {c.role_title} ({c.current_stage})
                  </option>
                ))}
                <option value={NEW}>Create new application…</option>
                {others.length > 0 && (
                  <optgroup label="Other applications">
                    {others.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.company} — {a.role_title} ({a.current_stage})
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>
            </label>
            {appId === NEW && (
              <>
                <label>
                  Company
                  <input value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Leave empty if an agency hasn't named it" />
                </label>
                <label>
                  Role
                  <input value={role} onChange={(e) => setRole(e.target.value)} />
                </label>
              </>
            )}
            <label>
              New stage
              <select value={stage} onChange={(e) => setStage(e.target.value)}>
                {appId !== NEW && <option value={NO_CHANGE}>No stage change</option>}
                {stageOptions.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Date
              <input type="date" value={on} max={todayIso()} onChange={(e) => setOn(e.target.value)} />
            </label>
          </>
        )}
        <div className="wide">
          <label className="check">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Treat similar emails from this sender the same way
          </label>
          {remember && (
            <div className="radio-row indent">
              <label>
                <input type="radio" name={`${f}-scope`} checked={!wholeSender} onChange={() => setWholeSender(false)} />
                emails with a similar subject
              </label>
              <label>
                <input type="radio" name={`${f}-scope`} checked={wholeSender} onChange={() => setWholeSender(true)} />
                every email from {d.from_addr}
                {d.ats ? ` (careful: ${d.ats} sends every kind of email)` : ""}
              </label>
            </div>
          )}
        </div>
      </div>
      {error && (
        <p className="form-problems" role="alert">
          {error}
        </p>
      )}
      <div className="head-actions">
        <button className="btn p" type="submit" disabled={busy || (label !== "other" && !appId)}>
          Confirm
        </button>
        {label !== "other" && (
          <button className="btn" type="button" disabled={busy} onClick={(e) => void submit(e, true)}>
            Not job-related
          </button>
        )}
        <button className="btn" type="button" onClick={onSkip}>
          Skip for now
        </button>
      </div>
    </form>
  );
}
