/**
 * Stage colour code: the same everywhere in the app (DESIGN.md §3.4a "Stage colour code").
 * Active stages: one blue ramp, darker = further along. Before applying, Paused and Closed: one colour
 * per group. Accepted: green. Text is never drawn in a stage colour; a stage always shows its name.
 */

export type StageGroup = "start" | "active" | "success" | "paused" | "closed";

export const STAGE_GROUPS: Record<StageGroup, readonly string[]> = {
  start: ["Saved", "Approached"],
  active: ["Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer"],
  success: ["Accepted"],
  paused: ["On hold", "Ghosted"],
  closed: ["Rejected", "Withdrawn", "Position closed", "Not pursued"],
} as const;

export const GROUP_LABEL: Record<StageGroup, string> = {
  start: "Before applying",
  active: "Active",
  success: "Success",
  paused: "Paused",
  closed: "Closed",
};

export const STAGE_FILL: Record<string, string> = {
  Saved: "#6A4BB8",
  Approached: "#6A4BB8",
  Applied: "#6990DC",
  Acknowledged: "#4F7FDA",
  Screening: "#3268CF",
  Interviewing: "#2457C5",
  "Final round": "#1B459E",
  Offer: "#123172",
  Accepted: "#17803D",
  "On hold": "#B5600D",
  Ghosted: "#B5600D",
  Rejected: "#5F6779",
  Withdrawn: "#5F6779",
  "Position closed": "#5F6779",
  "Not pursued": "#5F6779",
};

export const GROUP_TINT: Record<StageGroup, string> = {
  start: "#F1EDFA",
  active: "#EAF0FC",
  success: "#E1F1E7",
  paused: "#FBEFE3",
  closed: "#EEF0F4",
};

export const GROUP_BORDER: Record<StageGroup, string> = {
  start: "1px solid #F1EDFA",
  active: "1px solid #EAF0FC",
  success: "1px solid #E1F1E7",
  paused: "1px dashed #B5600D",
  closed: "1px solid #EEF0F4",
};

export const ALL_STAGES: readonly string[] = Object.values(STAGE_GROUPS).flat();

export function groupOf(stage: string): StageGroup {
  for (const [group, stages] of Object.entries(STAGE_GROUPS) as [StageGroup, readonly string[]][]) {
    if (stages.includes(stage)) return group;
  }
  throw new Error(`Unknown stage: ${stage}`);
}
