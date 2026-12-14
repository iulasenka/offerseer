import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { applicationsApi, type ApplicationSummary } from "./core";

type ApplicationsState = {
  apps: ApplicationSummary[] | null;
  error: string | null;
  reload: () => Promise<void>;
};

const ApplicationsContext = createContext<ApplicationsState | null>(null);

/** The application list, shared by the sidebar count and the Applications screen. */
export function ApplicationsProvider({ children }: { children: ReactNode }) {
  const [apps, setApps] = useState<ApplicationSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      setApps((await applicationsApi.list()).applications);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  return <ApplicationsContext.Provider value={{ apps, error, reload }}>{children}</ApplicationsContext.Provider>;
}

export function useApplications(): ApplicationsState {
  const ctx = useContext(ApplicationsContext);
  if (!ctx) throw new Error("useApplications outside ApplicationsProvider");
  return ctx;
}
