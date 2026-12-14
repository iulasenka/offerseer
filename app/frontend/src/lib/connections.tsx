import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { gmailApi, type GmailStatus } from "./core";

type ConnectionsState = {
  gmail: GmailStatus | null;
  error: string | null;
  reload: () => Promise<void>;
  set: (s: GmailStatus) => void;
  /** Connections that need you to do something (shown as a badge and a banner). */
  problems: string[];
};

const ConnectionsContext = createContext<ConnectionsState | null>(null);

const POLL_IDLE_MS = 60_000;
const POLL_BUSY_MS = 2_000;

export function ConnectionsProvider({ children }: { children: ReactNode }) {
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const reload = useCallback(async () => {
    try {
      setGmail(await gmailApi.status());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  // Poll: quickly while an import runs, slowly otherwise (to notice a broken connection).
  const busy = gmail?.progress.running ?? false;
  useEffect(() => {
    timer.current = setTimeout(() => void reload(), busy ? POLL_BUSY_MS : POLL_IDLE_MS);
    return () => clearTimeout(timer.current);
  }, [gmail, busy, reload]);

  const problems = gmail?.connection?.status === "needs_reconnect" ? ["gmail"] : [];
  return (
    <ConnectionsContext.Provider value={{ gmail, error, reload, set: setGmail, problems }}>
      {children}
    </ConnectionsContext.Provider>
  );
}

export function useConnections(): ConnectionsState {
  const ctx = useContext(ConnectionsContext);
  if (!ctx) throw new Error("useConnections outside ConnectionsProvider");
  return ctx;
}
