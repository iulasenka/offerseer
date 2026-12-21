import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { ConfidenceTag, Range } from "../components/dashboard/Confidence";
import { SegmentTable } from "../components/dashboard/SegmentTable";
import { StageBars } from "../components/dashboard/StageBars";
import { WeeklyChart } from "../components/dashboard/WeeklyChart";
import {
  analyticsApi,
  days,
  percent,
  plural,
  range,
  referralVerdict,
  type Analytics,
  type Confidence,
  type Rate,
} from "../lib/analytics";
import { useConnections } from "../lib/connections";
import { localDay, shortDate, todayIso } from "../lib/pipeline";

/** Where to look first, by the stage that applications don't get to. */
const LOOK_AT: Record<string, string> = {
  Acknowledged: "Check the applications went through and that their receipts were picked up.",
  Screening: "Look at targeting and resume fit first.",
  Interviewing: "Look at how screening calls go first.",
  "Final round": "Look at your interview performance first.",
  Offer: "Look at your final rounds first.",
};

function syncedAt(sentAt: string): string {
  const day = localDay(sentAt);
  if (day !== todayIso()) return shortDate(day);
  return new Date(sentAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

type TileProps = { label: string; value: ReactNode; level?: Confidence; children?: ReactNode };

function Tile({ label, value, level = "ok", children }: TileProps) {
  return (
    <section className={level === "ok" ? "card tile" : "card tile few"} aria-label={label}>
      <h2 className="tile-label">{label}</h2>
      <p className="tile-value">{value}</p>
      <div className="muted small">{children}</div>
      <ConfidenceTag level={level} />
    </section>
  );
}

function RateTile({ label, rate, children }: { label: string; rate: Rate; children?: ReactNode }) {
  return (
    <Tile label={label} value={percent(rate)} level={rate.total ? rate.confidence : "ok"}>
      {rate.total > 0 && `${rate.count} of ${rate.total}`}
      <Range rate={rate} />
      {children}
    </Tile>
  );
}

export function Dashboard() {
  const [data, setData] = useState<Analytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const { gmail, triage } = useConnections();
  const generation = triage?.generation;

  useEffect(() => {
    // Again whenever emails have been processed. Only the newest answer is shown.
    let current = true;
    analyticsApi.get().then(
      (d) => {
        if (!current) return;
        setData(d);
        setError(null);
      },
      (e) => current && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      current = false;
    };
  }, [generation, attempt]);

  const problem = error && (
    <section className="card" role="alert">
      <p>Can't update the Dashboard: {error}</p>
      <button className="btn" type="button" onClick={() => setAttempt((n) => n + 1)}>
        Try again
      </button>
    </section>
  );

  if (!data)
    return (
      <>
        <h1>Dashboard</h1>
        {problem}
      </>
    );

  const { outbound: out, inbound, weeks } = data;
  const lastSync = gmail?.connection?.last_success_at;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <p className="muted">
            {data.first_applied_on && `First applied ${shortDate(data.first_applied_on)} · `}
            {plural(out.total, "application")} sent · {plural(inbound.total, "recruiter approach", "recruiter approaches")}
            {lastSync && ` · last Gmail sync ${syncedAt(lastSync)}`}
            {data.sample_count > 0 && (
              <span className="sample-tag">includes {plural(data.sample_count, "sample application")}</span>
            )}
          </p>
        </div>
      </div>
      {problem}

      {out.total + inbound.total === 0 ? (
        <section className="card empty">
          <h2>Nothing to measure yet</h2>
          <p className="muted">The numbers appear once you've applied somewhere or a recruiter has approached you.</p>
          <Link className="btn p" to="/applications">
            Go to Applications
          </Link>
        </section>
      ) : (
        <>
          <div className="tiles">
            <Tile label="Applications sent" value={out.total}>
              +{out.this_week} this week
            </Tile>
            <RateTile label="Response rate" rate={out.replied}>
              {out.waiting > 0 && <span className="block">{out.waiting} still waiting</span>}
            </RateTile>
            <RateTile label="Reached interview" rate={out.interviewed} />
            <Tile
              label="Median first reply"
              value={days(out.first_reply.median_days)}
              level={out.first_reply.count ? out.first_reply.confidence : "ok"}
            >
              {out.first_reply.count > 0 && `From ${plural(out.first_reply.count, "reply", "replies")} with known dates`}
              {out.rejection.count > 0 && (
                <span className="block">
                  Rejections: {days(out.rejection.median_days)} (from {out.rejection.count})
                </span>
              )}
            </Tile>
            <RateTile label="Ghosted" rate={out.ghosted} />
          </div>

          <div className="dash-grid">
            <section className="card" aria-labelledby="dash-funnel">
              <h2 id="dash-funnel">Funnel</h2>
              <p className="muted small">
                Applications you sent that reached each stage. The % is conversion from the stage before, with its 95%
                range.
              </p>
              <StageBars rows={out.funnel} label="Funnel of applications you sent" />
              {out.biggest_drop && (
                <p className="warn drop" data-testid="biggest-drop">
                  Biggest drop: {out.biggest_drop.from_stage} → {out.biggest_drop.to_stage} (
                  {percent(out.biggest_drop.conversion)}). {LOOK_AT[out.biggest_drop.to_stage]}{" "}
                  <ConfidenceTag level={out.biggest_drop.conversion.confidence} />
                  <span className="block muted small">
                    Judged on steps up to Offer that at least 5 applications got to.
                  </span>
                </p>
              )}
              {out.rejected.total > 0 && (
                <p className="muted small" data-testid="rejection-rate">
                  Rejected: {out.rejected.count} of {out.rejected.total} ({percent(out.rejected)}, 95% range{" "}
                  {range(out.rejected)}), not counting ones you withdrew or that closed.{" "}
                  <ConfidenceTag level={out.rejected.confidence} />
                </p>
              )}
            </section>

            <section className="card" aria-labelledby="dash-inbound">
              <h2 id="dash-inbound">Recruiter approaches</h2>
              <p className="muted small">Recruiters who came to you. They aren't in any other number on this screen.</p>
              {inbound.total === 0 ? (
                <p className="muted">No recruiter approaches yet.</p>
              ) : (
                <>
                  <p className="take-up" data-testid="taken-up">
                    You took up <strong>{inbound.taken_up.count}</strong> of {inbound.total} ({percent(inbound.taken_up)}
                    , 95% range {range(inbound.taken_up)}) <ConfidenceTag level={inbound.taken_up.confidence} />
                  </p>
                  <StageBars rows={inbound.funnel} label="Funnel of recruiter approaches" />
                </>
              )}
            </section>
          </div>

          {out.total > 0 && (
            <>
              <div className="dash-grid">
                <section className="card" aria-labelledby="dash-channels">
                  <h2 id="dash-channels">Conversion by channel</h2>
                  <SegmentTable caption="Conversion by channel" segments={data.channels} />
                </section>
                <section className="card" aria-labelledby="dash-referral">
                  <h2 id="dash-referral">Referral or cold</h2>
                  <p className="muted small">Cold means a job board or the company's website.</p>
                  <SegmentTable caption="Referral or cold" segments={data.referral.segments} />
                  <p className="muted small" data-testid="referral-verdict">
                    {referralVerdict(data.referral.probability_referral_better)}
                  </p>
                </section>
              </div>

              <section className="card" aria-labelledby="dash-weeks">
                <h2 id="dash-weeks">By week applied</h2>
                <p className="muted small">
                  Weeks start on Monday. Recent weeks look worse than they are until their replies arrive.
                </p>
                {weeks.items.length > 0 && <WeeklyChart weeks={weeks.items} />}
                {weeks.earlier > 0 && (
                  <p className="muted small">{plural(weeks.earlier, "older application")} from before these weeks.</p>
                )}
                {weeks.undated > 0 && (
                  <p className="muted small">{plural(weeks.undated, "application")} without a known date applied, so not in this chart. When a reply is
                    the first sign of an application, you can set the date with Edit details in Applications.</p>
                )}
              </section>
            </>
          )}

          <details className="card how-counted">
            <summary>How these numbers are counted</summary>
            <ul>
              <li>
                <strong>Reached</strong> a stage: the further of furthest_stage and closed_from_stage in the CSV export
                is that stage or beyond. Outside recruiter approaches, one that was ever paused or closed (other than
                Not pursued) also reached Applied.
              </li>
              <li>
                <strong>Recruiter approaches</strong>: the channel is recruiter or it started in Approached, and it
                reached Approached or beyond. <strong>Taken up</strong>: it reached Applied or beyond.
              </li>
              <li>
                <strong>Applications sent</strong>: all the others that reached Applied or beyond. Every rate below is a
                share of these.
              </li>
              <li>
                <strong>Response</strong>: reached Screening or beyond, or was ever Rejected, On hold or Position
                closed. A receipt (Acknowledged) is not a response.
              </li>
              <li>
                <strong>Reached interview</strong>: reached Interviewing or beyond. <strong>Ghosted</strong>: current
                stage is Ghosted.
              </li>
              <li>
                <strong>Rejected</strong>: was ever Rejected, out of those sent, leaving out Withdrawn and Position
                closed ones that never were.
              </li>
              <li>
                <strong>Date applied</strong>: treated as unknown when it was only copied from a reply (an email reply
                was the first sign of the application, or a saved job went straight to a reply). Those applications
                still count, but not in weeks, "this week" or days to reply.
              </li>
              <li>
                <strong>Days to first reply</strong>: from the date applied to the first response. Left out when the
                reply is also the only evidence of when you applied.
              </li>
              <li>
                <strong>95% range</strong>: where the true rate plausibly lies (Wilson interval). Under 5 applications
                is low confidence, 5–9 a small sample.
              </li>
            </ul>
          </details>
        </>
      )}
    </>
  );
}
