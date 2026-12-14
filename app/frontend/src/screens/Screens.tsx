import { Placeholder } from "../components/Placeholder";

export const Dashboard = () => (
  <Placeholder title="Dashboard" stage={4} what="funnel, conversion rates with confidence ranges, channels." />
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
