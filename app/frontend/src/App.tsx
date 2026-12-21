import { HashRouter, Navigate, Route, Routes } from "react-router";
import { ConnectionBanner } from "./components/ConnectionBanner";
import { Sidebar } from "./components/Sidebar";
import { ApplicationsProvider } from "./lib/applications";
import { ConnectionsProvider } from "./lib/connections";
import { SettingsProvider } from "./lib/settings";
import { Documents, Gaps, Interviews, Privacy } from "./screens/Screens";
import { Review } from "./screens/Review";
import { Applications } from "./screens/Applications";
import { Connections, GmailRulesScreen } from "./screens/Connections";
import { Dashboard } from "./screens/Dashboard";
import { GmailSetup } from "./screens/GmailSetup";
import { SettingsScreen } from "./screens/Settings";

export function AppRoutes() {
  return (
    <div className="shell">
      <Sidebar />
      <main className="main">
        <div className="content">
          <ConnectionBanner />
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/applications" element={<Applications />} />
            <Route path="/review" element={<Review />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/interviews" element={<Interviews />} />
            <Route path="/gaps" element={<Gaps />} />
            <Route path="/connections" element={<Connections />} />
            <Route path="/connections/gmail/setup" element={<GmailSetup />} />
            <Route path="/connections/gmail/rules" element={<GmailRulesScreen />} />
            <Route path="/privacy" element={<Privacy />} />
            <Route path="/settings" element={<SettingsScreen />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export function App() {
  return (
    <SettingsProvider>
      <ApplicationsProvider>
        <ConnectionsProvider>
          <HashRouter>
            <AppRoutes />
          </HashRouter>
        </ConnectionsProvider>
      </ApplicationsProvider>
    </SettingsProvider>
  );
}
