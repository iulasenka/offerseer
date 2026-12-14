import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { gmailApi, reviewApi, type GmailStatus, type TriageStatus } from "./core";

type ConnectionsState = {
  gmail: GmailStatus | null;
  /** Email processing and the review queue (Stage 3). */
  triage: TriageStatus | null;
  error: string | null;
  reload: () => Promise<void>;
  set: (s: GmailStatus) => void;
  setTriage: (s: TriageStatus) => void;
  /** Connections that need you to do something (shown as a badge and a banner). */
  problems: string[];
};

const ConnectionsContext = createContext<ConnectionsState | null>(null);

const POLL_IDLE_MS = 60_000;
const POLL_BUSY_MS = 2_000;

export function ConnectionsProvider({ children }: { children: ReactNode }) {
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [triage, setTriage] = useState<TriageStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const reload = useCallback(async () => {
    try {
      const [g, t] = await Promise.all([gmailApi.status(), reviewApi.status()]);
      setGmail(g);
      setTriage(t);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  // Poll: quickly while an import runs, slowly otherwise (to notice a broken connection).
  const busy = (gmail?.progress.running ?? false) || (triage?.progress.running ?? false);
  useEffect(() => {
    timer.current = setTimeout(() => void reload(), busy ? POLL_BUSY_MS : POLL_IDLE_MS);
    return () => clearTimeout(timer.current);
  }, [gmail, triage, busy, reload]);

  const problems = gmail?.connection?.status === "needs_reconnect" ? ["gmail"] : [];
  return (
    <ConnectionsContext.Provider value={{ gmail, triage, error, reload, set: setGmail, setTriage, problems }}>
      {children}
    </ConnectionsContext.Provider>
  );
}

export function useConnections(): ConnectionsState {
  const ctx = useContext(ConnectionsContext);
  if (!ctx) throw new Error("useConnections outside ConnectionsProvider");
  return ctx;
}
