import { HashRouter, Navigate, Route, Routes } from "react-router";
import { Sidebar } from "./components/Sidebar";
import { ApplicationsProvider } from "./lib/applications";
import { SettingsProvider } from "./lib/settings";
import { Connections, Dashboard, Documents, Gaps, Interviews, Privacy, Review } from "./screens/Screens";
import { Applications } from "./screens/Applications";
import { SettingsScreen } from "./screens/Settings";

export function AppRoutes() {
  return (
    <div className="shell">
      <Sidebar />
      <main className="main">
        <div className="content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/applications" element={<Applications />} />
            <Route path="/review" element={<Review />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/interviews" element={<Interviews />} />
            <Route path="/gaps" element={<Gaps />} />
            <Route path="/connections" element={<Connections />} />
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
        <HashRouter>
          <AppRoutes />
        </HashRouter>
      </ApplicationsProvider>
    </SettingsProvider>
  );
}
