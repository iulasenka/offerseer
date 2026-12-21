import { percent, range, type FunnelRow } from "../../lib/analytics";
import { STAGE_FILL } from "../../theme/stages";
import { ConfidenceTag } from "./Confidence";

/** A funnel: the bar is the share of the first stage, the percentage is conversion from the stage before. */
export function StageBars({ rows, label }: { rows: FunnelRow[]; label: string }) {
  const top = rows[0]?.count ?? 0;
  return (
    <ol className="stage-bars" aria-label={label}>
      {rows.map(({ stage, count, conversion }) => {
        const share = top ? (100 * count) / top : 0;
        return (
          <li key={stage} className={conversion?.total && conversion.confidence !== "ok" ? "few" : undefined}>
            <span className="stage-bar-name">
              <span className="chip-dot" style={{ background: STAGE_FILL[stage] }} aria-hidden="true" />
              {stage}
            </span>
            <span className="stage-bar-track" aria-hidden="true" title={`${count} of ${top} reached ${stage}`}>
              <span className="stage-bar-fill" style={{ width: `${share}%`, background: STAGE_FILL[stage] }} />
            </span>
            <span className="stage-bar-value">
              <strong>{count}</strong>
              {conversion && conversion.total > 0 && (
                <>
                  {" · "}
                  {percent(conversion)}
                  <span className="block muted small">range {range(conversion)}</span>
                  <ConfidenceTag level={conversion.confidence} />
                </>
              )}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
