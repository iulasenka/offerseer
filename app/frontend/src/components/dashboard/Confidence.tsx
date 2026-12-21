import { range, type Confidence, type Rate } from "../../lib/analytics";

const LABEL = { low: "low confidence", small: "small sample" };

/** Marks a number worked out from too few applications. Nothing when there are enough. */
export function ConfidenceTag({ level }: { level: Confidence }) {
  return level === "ok" ? null : <span className={`sample-tag sample-${level}`}>{LABEL[level]}</span>;
}

export function Range({ rate }: { rate: Rate }) {
  return rate.total ? <span className="block muted small">95% range <span className="nowrap">{range(rate)}</span></span> : null;
}
