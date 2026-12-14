import { GROUP_BORDER, GROUP_TINT, STAGE_FILL, groupOf } from "../theme/stages";

type Props = {
  stage: string;
  /** Text to show instead of the stage name, e.g. "Interviewing · round 2". */
  label?: string;
  /** A stage not reached yet: dashed outline, hollow dot. */
  upcoming?: boolean;
};

export function StageChip({ stage, label, upcoming = false }: Props) {
  const group = groupOf(stage);
  const fill = STAGE_FILL[stage];
  return (
    <span
      className={upcoming ? "chip chip-upcoming" : "chip"}
      data-stage={stage}
      style={upcoming ? undefined : { background: GROUP_TINT[group], border: GROUP_BORDER[group] }}
    >
      <span
        aria-hidden="true"
        className="chip-dot"
        style={upcoming ? { border: `2px solid ${fill}` } : { background: fill }}
      />
      {label ?? stage}
    </span>
  );
}
