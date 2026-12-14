import { NavLink } from "react-router";
import { useApplications } from "../lib/applications";
import { useConnections } from "../lib/connections";
import { useSettings } from "../lib/settings";

export const NAV_ITEMS = [
  { to: "/", label: "Dashboard" },
  { to: "/applications", label: "Applications" },
  { to: "/review", label: "Review queue" },
  { to: "/documents", label: "Documents" },
  { to: "/interviews", label: "Interviews" },
  { to: "/gaps", label: "Skill gaps" },
  { to: "/connections", label: "Connections" },
  { to: "/privacy", label: "Privacy & AI" },
] as const;

const PROFILE_TEXT = { compute: "Compute device · runs local AI", light: "Light device · AI waits for compute" };

export function Sidebar() {
  const { settings, error } = useSettings();
  const { apps } = useApplications();
  const { problems, triage } = useConnections();
  const toReview = triage?.counts.review ?? 0;
  return (
    <nav className="nav" aria-label="Main">
      <div className="brand">
        <div className="brand-name">OfferSeer</div>
        <div className="brand-sub">Private · stored on this device</div>
      </div>
      {NAV_ITEMS.map((item) => (
        <NavLink key={item.to} to={item.to} end={item.to === "/"} className={({ isActive }) => (isActive ? "on" : "")}>
          {item.label}
          {item.to === "/applications" && apps && apps.length > 0 && (
            <span className="nav-count" aria-label={`${apps.length} applications`}>
              {apps.length}
            </span>
          )}
          {item.to === "/review" && toReview > 0 && (
            <span className="nav-count" aria-label={`${toReview} to review`}>
              {toReview}
            </span>
          )}
          {item.to === "/connections" && problems.length > 0 && (
            <span className="nav-alert" aria-label={`${problems.length} need attention`}>
              {problems.length}
            </span>
          )}
        </NavLink>
      ))}
      <div className="nav-bottom">
        <NavLink to="/settings" className={({ isActive }) => (isActive ? "on" : "")}>
          Settings
        </NavLink>
        <div className="device-card" aria-live="polite">
          {settings ? (
            <>
              <div className="device-name">{settings.device.name}</div>
              <div>{PROFILE_TEXT[settings.device.profile]}</div>
            </>
          ) : error ? (
            <div className="device-error">Core not reachable</div>
          ) : (
            <div>Starting…</div>
          )}
        </div>
      </div>
    </nav>
  );
}
