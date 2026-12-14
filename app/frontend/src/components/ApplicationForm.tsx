import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import {
  applicationsApi,
  CHANNEL_LABEL,
  type ApplicationCreate,
  type ApplicationDetail,
  type ApplicationFields,
  type Channel,
  type Suggestions,
} from "../lib/core";
import { BEFORE_APPLYING, CLOSED, FUNNEL, PAUSED, todayIso } from "../lib/pipeline";

type Props = {
  /** Edit this application; omit to add a new one. */
  existing?: ApplicationDetail;
  onDone: (saved: ApplicationDetail) => void;
  onCancel: () => void;
};

type FormState = {
  company: string;
  role_title: string;
  channel: Channel;
  job_board: string;
  referrer_name: string;
  recruiter_name: string;
  recruiter_organisation: string;
  recruiter_type: "in_house" | "agency";
  client_disclosed: boolean;
  location: string;
  work_mode: "" | "onsite" | "hybrid" | "remote";
  job_url: string;
  salary_min: string;
  salary_max: string;
  notes: string;
  applied_on: string;
  stage: string;
  stage_on: string;
};

const NO_APPLIED_DATE = ["Saved", "Approached", "Not pursued"];

function initial(existing?: ApplicationDetail): FormState {
  const f = existing?.fields;
  return {
    company: f?.company ?? "",
    role_title: f?.role_title ?? "",
    channel: f?.channel ?? "job_board",
    job_board: f?.job_board ?? "",
    referrer_name: f?.referrer_name ?? "",
    recruiter_name: f?.recruiter_name ?? "",
    recruiter_organisation: f?.recruiter_organisation ?? "",
    recruiter_type: f?.recruiter_type ?? "in_house",
    client_disclosed: f?.client_disclosed ?? true,
    location: f?.location ?? "",
    work_mode: f?.work_mode ?? "",
    job_url: f?.job_url ?? "",
    salary_min: f?.salary_min?.toString() ?? "",
    salary_max: f?.salary_max?.toString() ?? "",
    notes: f?.notes ?? "",
    applied_on: f?.applied_on ?? (existing ? "" : todayIso()),
    stage: "Applied",
    stage_on: "",
  };
}

const orNull = (v: string) => (v.trim() ? v.trim() : null);
const numOrNull = (v: string) => (v.trim() ? Number(v) : null);

export function toFields(s: FormState): ApplicationFields {
  const undisclosed = s.channel === "recruiter" && s.recruiter_type === "agency" && !s.client_disclosed;
  return {
    company: orNull(s.company),
    role_title: s.role_title.trim(),
    channel: s.channel,
    job_board: s.channel === "job_board" ? orNull(s.job_board) : null,
    referrer_name: s.channel === "referral" ? orNull(s.referrer_name) : null,
    recruiter_name: s.channel === "recruiter" ? orNull(s.recruiter_name) : null,
    recruiter_organisation: s.channel === "recruiter" ? orNull(s.recruiter_organisation) : null,
    recruiter_type: s.channel === "recruiter" ? s.recruiter_type : null,
    client_disclosed: !undisclosed,
    location: orNull(s.location),
    work_mode: s.work_mode || null,
    job_url: orNull(s.job_url),
    salary_min: numOrNull(s.salary_min),
    salary_max: numOrNull(s.salary_max),
    notes: orNull(s.notes),
    applied_on: orNull(s.applied_on),
  };
}

/** Problems to fix before saving; the core checks the same rules again. */
export function validate(s: FormState): string[] {
  const problems: string[] = [];
  const undisclosed = s.channel === "recruiter" && s.recruiter_type === "agency" && !s.client_disclosed;
  if (!s.role_title.trim()) problems.push("Role is required.");
  if (!undisclosed && !s.company.trim()) problems.push("Company is required.");
  if (undisclosed && !s.recruiter_organisation.trim()) problems.push("Agency name is required.");
  if (s.job_url.trim() && !/^https?:\/\//i.test(s.job_url.trim())) problems.push("Job link must start with https://.");
  const min = numOrNull(s.salary_min);
  const max = numOrNull(s.salary_max);
  if (min !== null && max !== null && min > max) problems.push("Salary minimum is above the maximum.");
  const today = todayIso();
  if (s.applied_on && s.applied_on > today) problems.push("Date applied can't be in the future.");
  if (s.stage_on && s.stage_on > today) problems.push("Stage date can't be in the future.");
  return problems;
}

export function ApplicationForm({ existing, onDone, onCancel }: Props) {
  const [s, setS] = useState<FormState>(() => initial(existing));
  const [problems, setProblems] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [sugg, setSugg] = useState<Suggestions | null>(null);
  const id = useId();
  const first = useRef<HTMLInputElement>(null);
  const editing = Boolean(existing);

  useEffect(() => {
    first.current?.focus();
    applicationsApi.suggestions().then(setSugg, () => setSugg(null));
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setS((prev) => ({ ...prev, [key]: value }));
  const undisclosed = s.channel === "recruiter" && s.recruiter_type === "agency" && !s.client_disclosed;
  const noAppliedDate = !editing && NO_APPLIED_DATE.includes(s.stage);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const found = validate(s);
    setProblems(found);
    if (found.length) return;
    setSaving(true);
    try {
      const fields = toFields(s);
      const saved = editing
        ? await applicationsApi.update(existing!.id, fields)
        : await applicationsApi.create({
            ...fields,
            applied_on: noAppliedDate ? null : fields.applied_on,
            stage: s.stage,
            stage_on: orNull(s.stage_on),
          } satisfies ApplicationCreate);
      onDone(saved);
    } catch (err) {
      setProblems([err instanceof Error ? err.message : String(err)]);
    } finally {
      setSaving(false);
    }
  }

  const f = (name: string) => `${id}-${name}`;

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onCancel()}>
      <form className="modal" role="dialog" aria-modal="true" aria-labelledby={f("title")} onSubmit={submit} noValidate>
        <h2 id={f("title")}>{editing ? "Edit application" : "Add application"}</h2>

        {problems.length > 0 && (
          <div className="form-problems" role="alert">
            {problems.map((p) => (
              <p key={p}>{p}</p>
            ))}
          </div>
        )}

        <div className="form-grid">
          <label htmlFor={f("company")}>
            Company{undisclosed ? " (optional)" : ""}
            <input
              ref={first}
              id={f("company")}
              list={f("companies")}
              value={s.company}
              onChange={(e) => set("company", e.target.value)}
              autoComplete="off"
            />
          </label>
          <label htmlFor={f("role")}>
            Role
            <input id={f("role")} value={s.role_title} onChange={(e) => set("role_title", e.target.value)} />
          </label>

          {!editing && (
            <label htmlFor={f("stage")}>
              Stage
              <select id={f("stage")} value={s.stage} onChange={(e) => set("stage", e.target.value)}>
                <optgroup label="Before applying">
                  {[...BEFORE_APPLYING, "Not pursued"].map((st) => (
                    <option key={st}>{st}</option>
                  ))}
                </optgroup>
                <optgroup label="Pipeline">
                  {FUNNEL.map((st) => (
                    <option key={st}>{st}</option>
                  ))}
                </optgroup>
                <optgroup label="Paused">
                  {PAUSED.map((st) => (
                    <option key={st}>{st}</option>
                  ))}
                </optgroup>
                <optgroup label="Closed">
                  {CLOSED.filter((st) => st !== "Not pursued").map((st) => (
                    <option key={st}>{st}</option>
                  ))}
                </optgroup>
              </select>
            </label>
          )}

          {noAppliedDate ? (
            <label htmlFor={f("stage-on")}>
              {s.stage === "Approached" ? "Date contacted" : "Date"}
              <input id={f("stage-on")} type="date" max={todayIso()} value={s.stage_on}
                onChange={(e) => set("stage_on", e.target.value)} />
            </label>
          ) : (
            <label htmlFor={f("applied")}>
              Date applied
              <input id={f("applied")} type="date" max={todayIso()} value={s.applied_on}
                onChange={(e) => set("applied_on", e.target.value)} />
            </label>
          )}
          {!editing && !noAppliedDate && s.stage !== "Applied" && (
            <label htmlFor={f("stage-on")}>
              Date it reached {s.stage} <span className="muted small">(optional)</span>
              <input id={f("stage-on")} type="date" max={todayIso()} value={s.stage_on}
                onChange={(e) => set("stage_on", e.target.value)} />
            </label>
          )}

          <label htmlFor={f("channel")}>
            How you found it
            <select id={f("channel")} value={s.channel} onChange={(e) => set("channel", e.target.value as Channel)}>
              {(Object.keys(CHANNEL_LABEL) as Channel[]).map((c) => (
                <option key={c} value={c}>
                  {CHANNEL_LABEL[c]}
                </option>
              ))}
            </select>
          </label>

          {s.channel === "job_board" && (
            <label htmlFor={f("board")}>
              Job board <span className="muted small">(optional)</span>
              <input id={f("board")} list={f("boards")} value={s.job_board} placeholder="e.g. LinkedIn"
                onChange={(e) => set("job_board", e.target.value)} />
            </label>
          )}
          {s.channel === "referral" && (
            <label htmlFor={f("referrer")}>
              Referred by <span className="muted small">(optional)</span>
              <input id={f("referrer")} list={f("referrers")} value={s.referrer_name}
                onChange={(e) => set("referrer_name", e.target.value)} />
            </label>
          )}
        </div>

        {s.channel === "recruiter" && (
          <fieldset className="form-grid recruiter">
            <legend>Recruiter</legend>
            <label htmlFor={f("rec-name")}>
              Name <span className="muted small">(optional)</span>
              <input id={f("rec-name")} list={f("recruiters")} value={s.recruiter_name}
                onChange={(e) => set("recruiter_name", e.target.value)} />
            </label>
            <div className="radio-row" role="radiogroup" aria-label="Recruiter works for">
              <label>
                <input type="radio" name={f("rec-type")} checked={s.recruiter_type === "in_house"}
                  onChange={() => set("recruiter_type", "in_house")} />
                The employer (in-house)
              </label>
              <label>
                <input type="radio" name={f("rec-type")} checked={s.recruiter_type === "agency"}
                  onChange={() => set("recruiter_type", "agency")} />
                An agency
              </label>
            </div>
            {s.recruiter_type === "agency" && (
              <>
                <label htmlFor={f("agency")}>
                  Agency name{undisclosed ? "" : " (optional)"}
                  <input id={f("agency")} value={s.recruiter_organisation}
                    onChange={(e) => set("recruiter_organisation", e.target.value)} />
                </label>
                <label className="check">
                  <input type="checkbox" checked={!s.client_disclosed}
                    onChange={(e) => set("client_disclosed", !e.target.checked)} />
                  They haven't named the employer yet
                </label>
              </>
            )}
          </fieldset>
        )}

        <details className="more" open={editing}>
          <summary>More details</summary>
          <div className="form-grid">
            <label htmlFor={f("location")}>
              Location
              <input id={f("location")} value={s.location} onChange={(e) => set("location", e.target.value)} />
            </label>
            <label htmlFor={f("mode")}>
              Work mode
              <select id={f("mode")} value={s.work_mode}
                onChange={(e) => set("work_mode", e.target.value as FormState["work_mode"])}>
                <option value="">Not set</option>
                <option value="onsite">On-site</option>
                <option value="hybrid">Hybrid</option>
                <option value="remote">Remote</option>
              </select>
            </label>
            <label htmlFor={f("url")} className="wide">
              Job link
              <input id={f("url")} type="url" value={s.job_url} placeholder="https://"
                onChange={(e) => set("job_url", e.target.value)} />
            </label>
            <label htmlFor={f("smin")}>
              Salary from
              <input id={f("smin")} type="number" min={0} inputMode="numeric" value={s.salary_min}
                onChange={(e) => set("salary_min", e.target.value)} />
            </label>
            <label htmlFor={f("smax")}>
              Salary to
              <input id={f("smax")} type="number" min={0} inputMode="numeric" value={s.salary_max}
                onChange={(e) => set("salary_max", e.target.value)} />
            </label>
            <label htmlFor={f("notes")} className="wide">
              Notes
              <textarea id={f("notes")} rows={3} value={s.notes} onChange={(e) => set("notes", e.target.value)} />
            </label>
          </div>
        </details>

        <datalist id={f("companies")}>{sugg?.companies.map((c) => <option key={c} value={c} />)}</datalist>
        <datalist id={f("referrers")}>{sugg?.referrers.map((c) => <option key={c} value={c} />)}</datalist>
        <datalist id={f("recruiters")}>{sugg?.recruiters.map((c) => <option key={c.name} value={c.name} />)}</datalist>
        <datalist id={f("boards")}>{sugg?.job_boards.map((c) => <option key={c} value={c} />)}</datalist>

        <div className="modal-actions">
          <button type="button" className="btn" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="btn p" disabled={saving}>
            {saving ? "Saving…" : editing ? "Save changes" : "Add application"}
          </button>
        </div>
      </form>
    </div>
  );
}
