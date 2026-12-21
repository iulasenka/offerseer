import { useEffect, useId, useState, type FormEvent } from "react";
import { applicationsApi, CHANNEL_LABEL, LABEL_TEXT, reviewApi, type ApplicationDetail as Detail, type MoveKind } from "../lib/core";
import { openExternal } from "../lib/external";
import { FUNNEL, localDay, RANK, shortDate, todayIso } from "../lib/pipeline";
import { ALL_STAGES } from "../theme/stages";
import { StageChip } from "./StageChip";

type Props = {
  appId: string;
  onChanged: () => void; // list needs refreshing
  onEdit: (detail: Detail) => void;
  onMerge: (detail: Detail) => void; // "Merge with…" another application

  onDeleted: () => void;
  onClose: () => void;
};

const MOVE_VERB: Record<MoveKind, string> = {
  forward: "Move to",
  accept: "Mark as",
  pause: "Mark as",
  close: "Mark as",
  resume: "Resume at",
  reopen: "Reopen as",
};

function moveLabel(to: string, kind: MoveKind): string {
  if (to === "Withdrawn") return "Withdraw (you said no or pulled out)";
  if (to === "Not pursued") return "Not pursued (decided not to apply)";
  return `${MOVE_VERB[kind]} ${to}`;
}

const SOURCE_LABEL = { you: "you", timer: "automatic", email: "from email", seed: "sample data" } as const;
const METHOD_LABEL = { rule: "sorted by rules", learned: "sorted by your rule", llm: "sorted by local AI", you: "you confirmed" };

export function ApplicationDetail({ appId, onChanged, onEdit, onMerge, onDeleted, onClose }: Props) {
  const [d, setD] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [correcting, setCorrecting] = useState(false);
  const [to, setTo] = useState("");
  const [on, setOn] = useState("");
  const [note, setNote] = useState("");
  const [noteText, setNoteText] = useState("");
  const id = useId();

  useEffect(() => {
    let live = true;
    setD(null);
    setError(null);
    applicationsApi.get(appId).then(
      (x) => live && setD(x),
      (e) => live && setError(String(e.message ?? e)),
    );
    return () => {
      live = false;
    };
  }, [appId]);

  useEffect(() => {
    setTo("");
    setOn("");
    setNote("");
    setCorrecting(false);
  }, [appId, d?.current_stage]);

  if (error) return <aside className="card detail" role="alert">{error}</aside>;
  if (!d) return <aside className="card detail" aria-busy="true">Loading…</aside>;

  const options = correcting
    ? ALL_STAGES.filter((s) => s !== d.current_stage).map((s) => ({ to: s, label: s }))
    : d.allowed_moves.map((m) => ({ to: m.to, label: moveLabel(m.to, m.kind) }));
  const furthestRank = RANK[d.furthest_stage] ?? -1;
  const offFunnel = !FUNNEL.includes(d.current_stage);

  async function run(action: () => Promise<Detail>) {
    setBusy(true);
    setError(null);
    try {
      setD(await action());
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  function submitMove(e: FormEvent) {
    e.preventDefault();
    if (!to) return;
    void run(() =>
      applicationsApi.move(d!.id, { to_stage: to, occurred_on: on || null, note: note || null, correction: correcting }),
    );
  }

  function submitNote(e: FormEvent) {
    e.preventDefault();
    if (!noteText.trim()) return;
    void run(async () => {
      const r = await applicationsApi.addNote(d!.id, noteText);
      setNoteText("");
      return r;
    });
  }

  async function remove() {
    if (!window.confirm(`Delete ${d!.company} — ${d!.role_title}? Its timeline and notes are deleted too.`)) return;
    setBusy(true);
    try {
      await applicationsApi.remove(d!.id);
      onDeleted();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  const sub = [
    d.via ?? CHANNEL_LABEL[d.channel],
    d.applied_on && `applied ${shortDate(d.applied_on)}`,
    [d.location, d.fields.work_mode].filter(Boolean).join(" · ") || null,
  ].filter(Boolean);

  return (
    <aside className="card detail" aria-labelledby={`${id}-h`}>
      <div className="detail-head">
        <div>
          <p className="muted small">{sub.join(" · ")}</p>
          <h2 id={`${id}-h`}>
            {d.company} — {d.role_title}
          </h2>
          {d.fields.job_url && (
            <a href={d.fields.job_url} target="_blank" rel="noreferrer noopener" className="small">
              Job posting
            </a>
          )}
        </div>
        <button type="button" className="icon-btn" aria-label="Close details" onClick={onClose}>
          ×
        </button>
      </div>

      <div className="chips progress" aria-label="Progress">
        {FUNNEL.slice(0, -1).map((s) =>
          RANK[s] <= furthestRank ? <StageChip key={s} stage={s} /> : <StageChip key={s} stage={s} upcoming />,
        )}
        {offFunnel && (
          <StageChip
            stage={d.current_stage}
            label={d.closed_from_stage && d.current_stage !== "Not pursued"
              ? `${d.current_stage} · from ${d.closed_from_stage}`
              : d.current_stage}
          />
        )}
        {d.current_stage === "Accepted" && <StageChip stage="Accepted" />}
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <form className="move-form" onSubmit={submitMove} aria-label="Change stage">
        <label htmlFor={`${id}-to`}>
          {correcting ? "Correct the stage to" : "Next step"}
          <select id={`${id}-to`} value={to} onChange={(e) => setTo(e.target.value)}>
            <option value="">Choose…</option>
            {options.map((o) => (
              <option key={o.to} value={o.to}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
        <label htmlFor={`${id}-on`}>
          When
          <input id={`${id}-on`} type="date" max={todayIso()} value={on} onChange={(e) => setOn(e.target.value)} />
        </label>
        <label htmlFor={`${id}-note`} className="wide">
          Note <span className="muted small">(optional)</span>
          <input id={`${id}-note`} value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="move-actions">
          <button type="submit" className="btn p" disabled={!to || busy}>
            {correcting ? "Save correction" : "Save"}
          </button>
          <button type="button" className="link-btn" onClick={() => setCorrecting((c) => !c)}>
            {correcting ? "Back to normal moves" : "Fix a mistake…"}
          </button>
        </div>
        {correcting && (
          <p className="muted small">
            A correction replaces the latest stage change. Use it to undo a wrong move; it can go backwards.
          </p>
        )}
      </form>

      <section aria-labelledby={`${id}-tl`}>
        <h3 id={`${id}-tl`}>Timeline</h3>
        <form className="note-form" onSubmit={submitNote}>
          <label htmlFor={`${id}-nt`} className="visually-hidden">
            Add a note
          </label>
          <input id={`${id}-nt`} placeholder="Add a note…" value={noteText} onChange={(e) => setNoteText(e.target.value)} />
          <button type="submit" className="btn" disabled={!noteText.trim() || busy}>
            Add note
          </button>
        </form>
        <ol className="timeline">
          {d.timeline.map((t) => (
            <li key={t.id}>
              <span className="tl-date">{shortDate(t.kind === "email" ? localDay(t.occurred_at) : t.occurred_at)}</span>
              <span className="tl-body">
                {t.kind === "stage" ? (
                  <>
                    <StageChip stage={t.to_stage} />{" "}
                    {t.from_stage === null ? "Created" : t.is_correction ? "Corrected" : t.source === "timer" ? "Automatic" : "Moved"}
                    <span className="muted small"> · {SOURCE_LABEL[t.source]}</span>
                    {t.note && <span className="tl-note">{t.note}</span>}
                  </>
                ) : t.kind === "email" ? (
                  <>
                    <span className="tl-email">✉ {t.subject ?? "(no subject)"}</span>
                    <span className="muted small block">
                      {t.from} · {LABEL_TEXT[t.label]} · {METHOD_LABEL[t.method]}
                    </span>
                    <span className="tl-actions">
                      {t.gmail_url && (
                        <button type="button" className="link-btn small" onClick={() => void openExternal(t.gmail_url!)}>
                          Open in Gmail ↗
                        </button>
                      )}
                      {t.method !== "you" && (
                        <button
                          type="button"
                          className="link-btn small"
                          onClick={() =>
                            void run(async () => {
                              await reviewApi.sendToReview(t.id);
                              return applicationsApi.get(d.id);
                            })
                          }
                        >
                          Wrong? Send to review
                        </button>
                      )}
                    </span>
                  </>
                ) : (
                  <>
                    <span className="tl-note-text">{t.text}</span>
                    <button
                      type="button"
                      className="link-btn small"
                      aria-label="Delete note"
                      onClick={() => void run(() => applicationsApi.deleteNote(d.id, t.id))}
                    >
                      Delete
                    </button>
                  </>
                )}
              </span>
            </li>
          ))}
        </ol>
      </section>

      {d.fields.notes && (
        <section>
          <h3>Notes</h3>
          <p className="pre">{d.fields.notes}</p>
        </section>
      )}

      <div className="detail-actions">
        <button type="button" className="btn" onClick={() => onEdit(d)}>
          Edit details
        </button>
        <button type="button" className="btn" onClick={() => onMerge(d)}>
          Merge with…
        </button>
        <button type="button" className="btn danger" onClick={() => void remove()} disabled={busy}>
          Delete
        </button>
      </div>
    </aside>
  );
}
