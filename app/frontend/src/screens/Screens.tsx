import { Placeholder } from "../components/Placeholder";
import { StageChip } from "../components/StageChip";
import { GROUP_LABEL, STAGE_GROUPS, type StageGroup } from "../theme/stages";

export const Dashboard = () => (
  <Placeholder title="Dashboard" stage={4} what="funnel, conversion rates with confidence ranges, channels." />
);

export const Applications = () => (
  <Placeholder title="Applications" stage={1} what="add and edit applications, the pipeline funnel, filters and the table.">
    <h2>Stage colour code</h2>
    <div className="legend">
      {(Object.keys(STAGE_GROUPS) as StageGroup[]).map((g) => (
        <div key={g} className="legend-row">
          <span className="legend-label">{GROUP_LABEL[g]}</span>
          <span className="chips">
            {STAGE_GROUPS[g].map((s) => (
              <StageChip key={s} stage={s} />
            ))}
          </span>
        </div>
      ))}
    </div>
  </Placeholder>
);

export const Review = () => (
  <Placeholder title="Review queue" stage={3} what="emails the app wasn't sure about, for you to confirm." />
);
export const Documents = () => (
  <Placeholder title="Documents" stage={5} what="base resumes, tailored copies and cover letters." />
);
export const Interviews = () => (
  <Placeholder title="Interviews" stage={9} what="transcripts, questions and answers, feedback." />
);
export const Gaps = () => <Placeholder title="Skill gaps" stage={11} what="ranked gaps and a coaching plan." />;
export const Connections = () => (
  <Placeholder title="Connections" stage={2} what="Gmail (Stage 2), then OneDrive and OneNote (Stage 6)." />
);
export const Privacy = () => (
  <Placeholder title="Privacy & AI" stage={10} what="what stays local, cloud AI requests and their log." />
);
