"use client";

import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, use, useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, ok, type Bootstrap, type Draft, type Rendered, type Tile } from "./api";
import { listen, type AiState } from "./events";

export type Connection = "starting" | "open" | "lost" | "closed" | "no-token";
/** What a page works with: the applied settings, and the answers to "same name, different files". */
export type Work = { page: "upload" | "batch"; settings: Draft; choices: Record<string, string> };
export type Works = Record<Work["page"], Work>;
export type BatchState = { recursive: boolean; report: boolean; job: string | null; results: boolean };
type App = {
  boot: Bootstrap | undefined;
  connection: Connection;
  ai: AiState;
  close: () => void;
  works: Works | undefined; // kept here, so each page is as it was after a visit to the other
  setWork: (work: Work) => void;
  batch: BatchState;
  setBatch: (change: Partial<BatchState>) => void;
};

const AppContext = createContext<App | null>(null);

export function useApp(): App {
  const app = use(AppContext);
  if (!app) throw new Error("useApp needs AppProvider");
  return app;
}

/** Results of a background job, by photo id. Filled by events, which can arrive before the job's own reply. */
export const resultsKey = (jobId: string | undefined) => ["results", jobId ?? ""] as const;
export const previewsKey = (jobId: string | undefined) => ["previews", jobId ?? ""] as const;
export const errorsKey = (jobId: string | undefined) => ["errors", jobId ?? ""] as const;
export const updateKey = ["update"] as const;
export const jobKey = (jobId: string | undefined) => ["job", jobId ?? ""] as const;

function Connected({ children }: { children: React.ReactNode }) {
  const client = useQueryClient();
  const [ai, setAi] = useState<AiState>("idle");
  const [lost, setLost] = useState(false);
  const [closed, setClosed] = useState(false);
  const [changed, setChanged] = useState<Partial<Works>>({});
  const [batchChange, setBatchChange] = useState<Partial<BatchState>>({});
  const boot = useQuery({ queryKey: ["bootstrap"], queryFn: () => ok<Bootstrap>(api.GET("/api/bootstrap")) });
  const url = boot.data?.events_url;

  useEffect(() => {
    if (!url || closed) return;
    return listen(
      url,
      {
        hello: () => setLost(false),
        resync: () => void client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "bootstrap" }),
        ai: (e) => setAi(e.state),
        update: (e) => client.setQueryData(updateKey, e),
        job: (e) => client.setQueryData(jobKey(e.id), e),
        preview: (e) =>
          client.setQueryData<Record<string, Tile>>(previewsKey(e.job_id), (old) => ({ ...old, [e.item.id]: e.item })),
        photo_error: (e) =>
          client.setQueryData<Record<string, string>>(errorsKey(e.job_id), (old) => ({ ...old, [e.id]: e.message })),
        result: (e) =>
          client.setQueryData<Record<string, Rendered>>(resultsKey(e.job_id), (old) => ({ ...old, [e.item.id]: e.item })),
      },
      () => setLost(true),
    );
  }, [url, closed, client]);

  const close = useCallback(() => setClosed(true), []);
  const refused = boot.error instanceof ApiError && boot.error.status === 401;
  const connection: Connection = closed ? "closed" : refused ? "no-token" : lost || boot.error ? "lost" : boot.data ? "open" : "starting";
  const setWork = useCallback((work: Work) => setChanged((old) => ({ ...old, [work.page]: work })), []);
  const setBatch = useCallback((change: Partial<BatchState>) => setBatchChange((old) => ({ ...old, ...change })), []);
  const works = useMemo<Works | undefined>(() => {
    if (!boot.data) return undefined;
    const { upload, batch } = boot.data.defaults;
    return {
      upload: { page: "upload", settings: upload!, choices: {} },
      batch: { page: "batch", settings: batch!, choices: {} },
      ...changed,
    };
  }, [boot.data, changed]);
  const running = boot.data?.batch_job ?? null;
  const batch = useMemo(
    () => ({ recursive: false, report: false, job: running, results: false, ...batchChange }),
    [running, batchChange],
  );
  const app = useMemo(
    () => ({ boot: boot.data, connection, ai, close, works, setWork, batch, setBatch }),
    [boot.data, connection, ai, close, works, setWork, batch, setBatch],
  );
  return <AppContext value={app}>{children}</AppContext>;
}

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: Infinity, gcTime: Infinity, retry: false, refetchOnWindowFocus: false, networkMode: "always" },
          mutations: { networkMode: "always" }, // this computer is always reachable, with or without the internet
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <Connected>{children}</Connected>
    </QueryClientProvider>
  );
}
