import { percent, type Rate, type Segment } from "../../lib/analytics";
import { CHANNEL_LABEL } from "../../lib/core";
import { ConfidenceTag, Range } from "./Confidence";

function RateCell({ rate }: { rate: Rate }) {
  return (
    <td>
      {percent(rate)}
      {rate.total > 0 && <span className="muted small"> ({rate.count})</span>}
      <Range rate={rate} />
    </td>
  );
}

export function SegmentTable({ caption, segments }: { caption: string; segments: Segment[] }) {
  return (
    <div className="scroll-x">
      <table className="t segments">
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Channel</th>
            <th scope="col">Sent</th>
            <th scope="col">Replied</th>
            <th scope="col">Reached interview</th>
          </tr>
        </thead>
        <tbody>
          {segments.map((s) => (
            <tr key={s.key} className={s.confidence === "ok" ? undefined : "few"}>
              <th scope="row">
                {s.key === "cold" ? "Cold apply" : CHANNEL_LABEL[s.key]}
                <ConfidenceTag level={s.confidence} />
              </th>
              <td>{s.total}</td>
              <RateCell rate={s.replied} />
              <RateCell rate={s.interviewed} />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
