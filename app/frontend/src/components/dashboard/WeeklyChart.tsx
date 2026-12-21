import { percent, plural, range, type Week } from "../../lib/analytics";
import { shortDate } from "../../lib/pipeline";

/** Volume and reply rate by the week applied: two plots on the same weeks, never two scales on one. */
export function WeeklyChart({ weeks }: { weeks: Week[] }) {
  const most = Math.max(1, ...weeks.map((w) => w.replied.total));
  const levels = new Set(weeks.filter((w) => w.replied.total).map((w) => w.replied.confidence));
  return (
    <>
      <div className="scroll-x newest-first">
        <div className="weeks" aria-hidden="true" style={{ minWidth: weeks.length * 42 }}>
          <p className="weeks-title">Applications sent</p>
          <div className="weeks-plot volume">
            {weeks.map(({ start, replied }) => (
              <div className="week" key={start} title={`Week of ${shortDate(start)}: ${replied.total} sent`}>
                <span className="week-value">{replied.total}</span>
                <span className="week-bar sent" style={{ height: `${(100 * replied.total) / most}%` }} />
              </div>
            ))}
          </div>
          <p className="weeks-title">Reply rate so far</p>
          <div className="weeks-plot rates">
            {weeks.map(({ start, replied }) => (
              <div
                className="week"
                key={start}
                title={
                  `Week of ${shortDate(start)}: ${replied.count} of ${replied.total} replied` +
                  (replied.total ? ` (95% range ${range(replied)})` : "")
                }
              >
                {replied.total > 0 && (
                  <>
                    <span className="week-value">{percent(replied)}</span>
                    <span
                      className={`week-bar rate-${replied.confidence}`}
                      style={{ height: `${(100 * replied.count) / replied.total}%` }}
                    />
                  </>
                )}
              </div>
            ))}
          </div>
          <div className="weeks-axis">
            {weeks.map((w) => (
              <span key={w.start}>{shortDate(w.start)}</span>
            ))}
          </div>
        </div>
      </div>
      <p className="weeks-key muted small" aria-hidden="true">
        {levels.has("ok") && (
          <span>
            <i className="key rate-ok" /> 10 or more sent that week
          </span>
        )}
        {levels.has("small") && (
          <span>
            <i className="key rate-small" /> 5–9: small sample
          </span>
        )}
        {levels.has("low") && (
          <span>
            <i className="key rate-low" /> under 5: low confidence
          </span>
        )}
      </p>
      <div className="visually-hidden">
        <table>
          <caption>Applications and reply rate by week applied</caption>
          <thead>
            <tr>
              <th scope="col">Week of</th>
              <th scope="col">Sent</th>
              <th scope="col">Replied</th>
            </tr>
          </thead>
          <tbody>
            {weeks.map(({ start, replied }) => (
              <tr key={start}>
                <th scope="row">{shortDate(start)}</th>
                <td>{plural(replied.total, "application")}</td>
                <td>
                  {replied.total
                    ? `${percent(replied)}, 95% range ${range(replied)}` +
                      (replied.confidence === "low" ? ", low confidence" : "") +
                      (replied.confidence === "small" ? ", small sample" : "")
                    : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
