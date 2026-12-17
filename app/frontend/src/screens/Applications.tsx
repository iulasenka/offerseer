import { useEffect, useMemo, useState } from "react";
import { ApplicationDetail } from "../components/ApplicationDetail";
import { ApplicationForm } from "../components/ApplicationForm";
import { Funnel } from "../components/Funnel";
import { MergeDialog, MergePicker } from "../components/MergeDialog";
import { StageChip } from "../components/StageChip";
import { useApplications } from "../lib/applications";
import { useConnections } from "../lib/connections";
import {
  applicationsApi,
  CHANNEL_LABEL,
  type ApplicationDetail as Detail,
  type ApplicationSummary,
  type Channel,
  type DuplicateGroup,
} from "../lib/core";
import { applyFilters, countNow, NO_FILTERS, shortDate, todayIso, type Filters } from "../lib/pipeline";
import { saveTextFile } from "../lib/save";

const DATE_RANGES: { label: string; days: number | null }[] = [
  { label: "Any time", days: null },
  { label: "Last 7 days", days: 7 },
  { label: "Last 30 days", days: 30 },
  { label: "Last 90 days", days: 90 },
];

function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

export function Applications() {
  const { apps, error, reload } = useApplications();
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [form, setForm] = useState<{ existing?: Detail } | null>(null);
  const [detailKey, setDetailKey] = useState(0);
  const [status, setStatus] = useState<string | null>(null);
  const [duplicates, setDuplicates] = useState<DuplicateGroup[]>([]);
  const [reviewing, setReviewing] = useState(-1); // index into duplicates while the review is open, else -1
  const [merging, setMerging] = useState<{ apps: ApplicationSummary[]; picking: boolean } | null>(null);

  const generation = useConnections().triage?.generation;
  useEffect(() => {
    // Pick up changes made elsewhere: opening the screen, make seed, or emails just processed.
    void reload();
  }, [reload, generation]);

  useEffect(() => {
    applicationsApi.duplicates().then(
      (r) => setDuplicates(r.groups),
      () => setDuplicates([]),
    );
  }, [apps]);

  function merged(keptId: string, hidden: number, count: number) {
    setStatus(`Merged ${count} applications into one.` + (hidden ? ` ${hidden} repeated or backward steps were hidden.` : ""));
    setSelectedId(keptId);
    setDetailKey((k) => k + 1);
    void reload();
  }

  const rows = useMemo(() => (apps ? applyFilters(apps, filters) : []), [apps, filters]);
  const now = useMemo(() => countNow(apps ?? []), [apps]);

  if (error && !apps) {
    return (
      <>
        <h1>Applications</h1>
        <section className="card" role="alert">
          <p>Can't load applications: {error}</p>
          <button className="btn" type="button" onClick={() => void reload()}>
            Try again
          </button>
        </section>
      </>
    );
  }
  if (!apps) return <h1>Applications</h1>;

  const total = apps.length;
  const applied = total - (now.Saved ?? 0) - (now.Approached ?? 0) - (now["Not pursued"] ?? 0);
  const set = (patch: Partial<Filters>) => setFilters((f) => ({ ...f, ...patch }));
  const toggleStage = (s: string) =>
    set({ stages: filters.stages.includes(s) ? filters.stages.filter((x) => x !== s) : [...filters.stages, s] });
  const filtered = filters !== NO_FILTERS && JSON.stringify(filters) !== JSON.stringify(NO_FILTERS);

  async function exportCsv() {
    try {
      const saved = await saveTextFile(`offerseer-applications-${todayIso()}.csv`, await applicationsApi.exportCsv());
      setStatus(saved ? `Exported ${plural(total, "application")}.` : null);
    } catch (e) {
      setStatus(`Export failed: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Applications</h1>
          <p className="muted">
            {total === 0
              ? "No applications yet."
              : `${total} in total: ${applied} applied, ${plural(now.Saved ?? 0, "saved", "saved")}, ` +
                `${plural(now.Approached ?? 0, "recruiter approach", "recruiter approaches")}, ` +
                `${now["Not pursued"] ?? 0} not pursued`}
          </p>
        </div>
        <div className="head-actions">
          <button type="button" className="btn" onClick={() => void exportCsv()} disabled={total === 0}>
            Export CSV
          </button>
          <button type="button" className="btn p" onClick={() => setForm({})}>
            + Add application
          </button>
        </div>
      </div>
      {status && (
        <p className="muted" role="status">
          {status}
        </p>
      )}
      {duplicates.length > 0 && (
        <div className="banner info">
          <span>
            <strong>{plural(duplicates.length, "possible duplicate", "possible duplicates")}</strong> found: the same
            application recorded more than once.
          </span>
          <button className="btn small-btn" type="button" onClick={() => setReviewing(0)}>
            Review
          </button>
        </div>
      )}

      {total === 0 ? (
        <section className="card empty">
          <h2>Start tracking</h2>
          <p className="muted">
            Add the jobs you've applied to. From Stage 3, OfferSeer will also build this list from your Gmail.
          </p>
          <button type="button" className="btn p" onClick={() => setForm({})}>
            + Add your first application
          </button>
        </section>
      ) : (
        <>
          <Funnel
            apps={apps}
            selected={filters.stages}
            mode={filters.mode}
            onToggle={toggleStage}
            onMode={(mode) => set({ mode })}
            onAll={() => set({ stages: [] })}
          />

          <section className="card filters" aria-label="Filters">
            <label>
              Search
              <input
                type="search"
                placeholder="Company, role, referrer…"
                value={filters.query}
                onChange={(e) => set({ query: e.target.value })}
              />
            </label>
            <label>
              Channel
              <select value={filters.channel} onChange={(e) => set({ channel: e.target.value as Channel | "" })}>
                <option value="">All channels</option>
                {(Object.keys(CHANNEL_LABEL) as Channel[]).map((c) => (
                  <option key={c} value={c}>
                    {CHANNEL_LABEL[c]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Applied
              <select
                value={filters.appliedWithinDays ?? ""}
                onChange={(e) => set({ appliedWithinDays: e.target.value ? Number(e.target.value) : null })}
              >
                {DATE_RANGES.map((r) => (
                  <option key={r.label} value={r.days ?? ""}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
            <p className="match-count" role="status">
              <strong>{rows.length}</strong> of {total} {total === 1 ? "matches" : "match"}
            </p>
            <button type="button" className="btn" onClick={() => setFilters(NO_FILTERS)} disabled={!filtered}>
              Clear filters
            </button>
          </section>

          <div className={selectedId ? "list-and-detail" : undefined}>
            <section className="card table-card">
              <table className="t">
                <caption className="visually-hidden">Applications</caption>
                <thead>
                  <tr>
                    <th scope="col">Company · role</th>
                    <th scope="col">Channel</th>
                    <th scope="col">Stage</th>
                    <th scope="col">Applied</th>
                    <th scope="col">Last activity</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((a) => (
                    <tr key={a.id} className={a.id === selectedId ? "selected" : undefined} onClick={() => setSelectedId(a.id)}>
                      <td>
                        <button type="button" className="row-link" onClick={() => setSelectedId(a.id)}
                          aria-current={a.id === selectedId ? "true" : undefined}>
                          <strong>{a.company}</strong>
                          <span>{a.role_title}</span>
                        </button>
                        {a.via && <span className="muted small block">{a.via}</span>}
                      </td>
                      <td>{CHANNEL_LABEL[a.channel]}</td>
                      <td>
                        <StageChip stage={a.current_stage} />
                        {a.closed_from_stage && a.current_stage !== "Not pursued" && (
                          <span className="muted small block">from {a.closed_from_stage}</span>
                        )}
                      </td>
                      <td>{shortDate(a.applied_on)}</td>
                      <td>{shortDate(a.last_activity_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {rows.length === 0 && <p className="muted empty-row">No applications match these filters.</p>}
            </section>

            {selectedId && (
              <ApplicationDetail
                key={`${selectedId}-${detailKey}`}
                appId={selectedId}
                onChanged={() => void reload()}
                onEdit={(existing) => setForm({ existing })}
                onMerge={(d) => setMerging({ apps: [apps.find((a) => a.id === d.id) ?? d], picking: true })}
                onDeleted={() => {
                  setSelectedId(null);
                  void reload();
                }}
                onClose={() => setSelectedId(null)}
              />
            )}
          </div>
        </>
      )}

      {reviewing >= 0 && duplicates[reviewing] && (
        <MergeDialog
          key={duplicates[reviewing].ids.join()}
          apps={duplicates[reviewing].applications}
          keep={duplicates[reviewing].keep}
          reasons={duplicates[reviewing].reasons}
          position={duplicates.length > 1 ? `${reviewing + 1} of ${duplicates.length}` : undefined}
          onMerged={(keptId, hidden) => {
            merged(keptId, hidden, duplicates[reviewing].ids.length);
            setReviewing(reviewing + 1 < duplicates.length ? reviewing : -1); // the list refreshes after reload
          }}
          onNotDuplicates={() => {
            setDuplicates((g) => g.filter((_, i) => i !== reviewing));
            if (reviewing + 1 >= duplicates.length) setReviewing(-1);
          }}
          onCancel={() => setReviewing(-1)}
        />
      )}
      {merging?.picking && (
        <MergePicker
          current={merging.apps[0]}
          all={apps}
          onPicked={(others) => setMerging({ apps: [merging.apps[0], ...others], picking: false })}
          onCancel={() => setMerging(null)}
        />
      )}
      {merging && !merging.picking && (
        <MergeDialog
          apps={merging.apps}
          keep={merging.apps[0].id}
          onMerged={(keptId, hidden) => {
            merged(keptId, hidden, merging.apps.length);
            setMerging(null);
          }}
          onCancel={() => setMerging(null)}
        />
      )}
      {form && (
        <ApplicationForm
          existing={form.existing}
          onCancel={() => setForm(null)}
          onDone={(saved) => {
            setForm(null);
            setSelectedId(saved.id);
            setDetailKey((k) => k + 1);
            void reload();
          }}
        />
      )}
    </>
  );
}
