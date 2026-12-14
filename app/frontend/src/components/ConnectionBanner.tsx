import { Link, useLocation } from "react-router";
import { useConnections } from "../lib/connections";
import { when } from "../lib/time";

/** Shown on every screen while a connection needs you (Sync mockup). */
export function ConnectionBanner() {
  const { gmail, problems } = useConnections();
  const { search, pathname } = useLocation();
  if (problems.length === 0 || !gmail?.connection) return null;
  if (pathname === "/connections" && search.includes("reconnect=")) return null; // the dialog is open
  return (
    <div className="banner" role="alert">
      <div>
        <strong>Gmail stopped syncing{gmail.connection.broken_since ? ` on ${when(gmail.connection.broken_since)}` : ""}.</strong>{" "}
        Google no longer accepts OfferSeer's app password, so new emails aren't imported. Everything already here still
        works.
      </div>
      <Link className="btn p small-btn" to="/connections?reconnect=gmail">
        Fix now
      </Link>
    </div>
  );
}
