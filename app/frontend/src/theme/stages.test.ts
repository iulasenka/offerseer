import { ALL_STAGES, GROUP_TINT, STAGE_FILL, STAGE_GROUPS, groupOf } from "./stages";

function contrastWithWhite(hex: string): number {
  const ch = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const lum = 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  return 1.05 / (lum + 0.05);
}

test("all 15 stages from the state machine have a colour", () => {
  expect(ALL_STAGES).toHaveLength(15);
  for (const s of ALL_STAGES) expect(STAGE_FILL[s]).toMatch(/^#[0-9A-F]{6}$/);
});

test("before applying, paused and closed use one colour per group", () => {
  for (const g of ["start", "paused", "closed"] as const) {
    expect(new Set(STAGE_GROUPS[g].map((s) => STAGE_FILL[s])).size).toBe(1);
  }
});

test("active stages get darker as the pipeline advances", () => {
  const contrasts = STAGE_GROUPS.active.map((s) => contrastWithWhite(STAGE_FILL[s]));
  expect([...contrasts].sort((a, b) => a - b)).toEqual(contrasts);
});

test("every stage colour has at least 3:1 contrast with white", () => {
  for (const s of ALL_STAGES) expect(contrastWithWhite(STAGE_FILL[s])).toBeGreaterThanOrEqual(3);
});

test("groupOf", () => {
  expect(groupOf("Ghosted")).toBe("paused");
  expect(GROUP_TINT[groupOf("Accepted")]).toBe("#E1F1E7");
  expect(() => groupOf("Declined")).toThrow();
});
