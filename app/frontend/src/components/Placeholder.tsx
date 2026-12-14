import type { ReactNode } from "react";

type Props = { title: string; stage: number; what: string; children?: ReactNode };

/** An empty screen that says which implementation stage fills it in. */
export function Placeholder({ title, stage, what, children }: Props) {
  return (
    <>
      <h1>{title}</h1>
      <section className="card placeholder">
        <p className="muted">
          Arrives in <strong>Stage {stage}</strong>: {what}
        </p>
        {children}
      </section>
    </>
  );
}
