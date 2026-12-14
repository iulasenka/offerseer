import { useMemo } from "react";
import { STAGE_FILL, GROUP_TINT, groupOf } from "../theme/stages";
import type { ApplicationSummary } from "../lib/core";
import {
  BEFORE_APPLYING,
  CLOSED,
  countNow,
  countReached,
  FUNNEL,
  PAUSED,
  segmentHeights,
  type FunnelMode,
} from "../lib/pipeline";

const SHAPE_H = 112;

type Props = {
  apps: ApplicationSummary[];
  selected: string[];
  mode: FunnelMode;
  onToggle: (stage: string) => void;
  onMode: (mode: FunnelMode) => void;
  onAll: () => void;
};

function pct(part: number, whole: number): string {
  return whole ? `${Math.round((part / whole) * 100)}%` : "–";
}

/** Pipeline funnel (FR-2.7): segments narrow with the number that reached each stage; click to filter. */
export function Funnel({ apps, selected, mode, onToggle, onMode, onAll }: Props) {
  const now = useMemo(() => countNow(apps), [apps]);
  const reached = useMemo(() => countReached(apps), [apps]);
  const heights = segmentHeights(
    FUNNEL.map((s) => reached[s]),
    SHAPE_H,
  );
  const anySelected = selected.length > 0;
  const group = (stages: string[]) => stages.reduce((n, s) => n + (now[s] ?? 0), 0);

  const chip = (stage: string) => {
    const on = selected.includes(stage);
    const n = now[stage] ?? 0;
    return (
      <button
        key={stage}
        type="button"
        className="stage-toggle"
        aria-pressed={on}
        onClick={() => onToggle(stage)}
        style={{
          background: on ? GROUP_TINT[groupOf(stage)] : "#fff",
          border: on ? `2px solid ${STAGE_FILL[stage]}` : `1px ${n ? "solid" : "dashed"} #cdd2dc`,
          color: n || on ? undefined : "#5a6172",
        }}
      >
        <span
          aria-hidden="true"
          className="chip-dot"
          style={n ? { background: STAGE_FILL[stage] } : { border: `2px solid ${STAGE_FILL[stage]}` }}
        />
        {stage} <b>{n}</b>
      </button>
    );
  };

  return (
    <section className="card funnel-card" aria-labelledby="pipeline-h">
      <div className="funnel-head">
        <h2 id="pipeline-h">
          Pipeline <span className="muted small">Click a stage to filter the list</span>
        </h2>
        <div className="funnel-controls">
          <span className="muted small" id="mode-label">
            Filter by
          </span>
          <div className="segmented" role="group" aria-labelledby="mode-label">
            <button type="button" aria-pressed={mode === "now"} onClick={() => onMode("now")}>
              In this stage now
            </button>
            <button type="button" aria-pressed={mode === "reached"} onClick={() => onMode("reached")}>
              Reached this stage
            </button>
          </div>
          <button type="button" className="btn small-btn" aria-pressed={!anySelected} onClick={onAll}>
            All {apps.length}
          </button>
        </div>
      </div>

      <div className="funnel-row">
        <div className="funnel-side">
          <div className="group-label">Before applying</div>
          {BEFORE_APPLYING.map(chip)}
        </div>
        <div className="funnel-grid" role="group" aria-label="Pipeline stages">
          {FUNNEL.map((stage, i) => {
            const on = selected.includes(stage);
            const h1 = heights[i];
            const h2 = heights[i + 1] ?? heights[i] * 0.85;
            const top1 = (SHAPE_H - h1) / 2;
            const top2 = (SHAPE_H - h2) / 2;
            const label = `${stage}: ${now[stage] ?? 0} now, ${reached[stage]} reached (${pct(reached[stage], reached.Applied)} of applied)`;
            return (
              <button
                key={stage}
                type="button"
                className="funnel-seg"
                aria-pressed={on}
                aria-label={label}
                title={label}
                onClick={() => onToggle(stage)}
                style={{ borderColor: on ? STAGE_FILL[stage] : "transparent" }}
              >
                <span
                  aria-hidden="true"
                  className="funnel-shape"
                  style={{
                    background: STAGE_FILL[stage],
                    opacity: anySelected && !on ? 0.35 : 1,
                    clipPath: `polygon(0 ${top1}px, 100% ${top2}px, 100% ${SHAPE_H - top2}px, 0 ${SHAPE_H - top1}px)`,
                  }}
                />
                <span className="funnel-name">
                  <span aria-hidden="true" className="chip-dot" style={{ background: STAGE_FILL[stage] }} />
                  {stage}
                </span>
                <span className="funnel-now">{now[stage] ?? 0}</span>
                <span className="funnel-sub">
                  now · reached {reached[stage]} · {i === 0 ? "100%" : pct(reached[stage], reached[FUNNEL[i - 1]])}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="funnel-bottom">
        <div className="chip-group">
          <span className="group-label">Paused · {group(PAUSED)}</span>
          {PAUSED.map(chip)}
        </div>
        <div className="chip-group">
          <span className="group-label">Closed · {group(CLOSED)}</span>
          {CLOSED.map(chip)}
        </div>
      </div>
    </section>
  );
}
