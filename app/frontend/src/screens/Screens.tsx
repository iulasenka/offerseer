import { Placeholder } from "../components/Placeholder";

export const Documents = () => (
  <Placeholder title="Documents" stage={5} what="base resumes, tailored copies and cover letters." />
);
export const Interviews = () => (
  <Placeholder title="Interviews" stage={9} what="transcripts, questions and answers, feedback." />
);
export const Gaps = () => <Placeholder title="Skill gaps" stage={11} what="ranked gaps and a coaching plan." />;
export const Privacy = () => (
  <Placeholder title="Privacy & AI" stage={10} what="what stays local, cloud AI requests and their log." />
);
