"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api, ApiError, ok, type Draft, type Schemas, type Tile } from "./api";
import { errorsKey, jobKey, previewsKey, useApp, type Work } from "./app-context";
import { download, finished, FOLDER } from "./use-photos";

type Folders = Schemas["Folders"];
type Scan = Schemas["ScanView"];
type Which = Schemas["FolderChoice"]["which"];
export type GridView = Pick<Required<Schemas["GridQuery"]>, "filter" | "sort" | "search" | "page">;

const FOLDERS = ["folders"] as const;
const setFolder = (which: Which, path: string | null) =>
  ok<Folders>(api.POST("/api/folders/set", { body: { which, path } }));

/** A link such as /batch?folder=/Users/me/Shoot opens that folder once (the Finder Quick Action uses it). */
function linkedFolder(): string | null {
  const folder = new URLSearchParams(location.search).get("folder");
  if (folder) history.replaceState(history.state, "", location.pathname + location.hash);
  return folder;
}

export function useFolders() {
  const client = useQueryClient();
  const show = async (f: Folders) => {
    await client.cancelQueries({ queryKey: FOLDERS }); // an answer from before the change must not win
    client.setQueryData(FOLDERS, f);
  };
  const set = useMutation({
    mutationFn: ({ which, path }: { which: Which; path: string | null }) => setFolder(which, path),
    onSuccess: show,
  });
  const pick = useMutation({
    mutationFn: (which: Which) => ok<Folders>(api.POST("/api/folders/pick", { body: { which } })),
    onSuccess: show,
  });
  const { mutate } = set;
  useEffect(() => {
    const path = linkedFolder();
    if (path) mutate({ which: "origin", path });
  }, [mutate]);
  const folders = useQuery({
    queryKey: FOLDERS,
    enabled: !set.isPending,
    queryFn: () => ok<Folders>(api.GET("/api/folders")),
  });
  return { folders: folders.data, set, pick };
}

const context = ({ settings, choices }: Work) => ({ settings, choices });

/** Reads the origin folder: which photos there are, and what would be made of them. */
export function useScan(folders: Folders | undefined, work: Work, recursive: boolean) {
  const client = useQueryClient();
  const key = ["scan", folders?.origin.path, folders?.destination.path, recursive] as const;
  const read = async (w: Work): Promise<Scan> => {
    const job = await ok<Schemas["JobView"]>(api.POST("/api/batch/scan", { body: { ...context(w), recursive } }));
    client.setQueryData(["scanning"], job.id);
    const { job: end, scan } = await finished(client, job.id);
    if (!scan) throw new Error(end.error ?? "The folder was not read to the end.");
    client.setQueryData([...FOLDER, scan.id, "counts", w], scan);
    return scan;
  };
  const scan = useQuery({
    queryKey: key,
    enabled: !!folders?.origin.exists,
    queryFn: () => read(work),
  });
  const counts = useQuery({
    queryKey: [...FOLDER, scan.data?.id, "counts", work],
    enabled: !!scan.data,
    queryFn: () =>
      ok<Scan>(api.POST("/api/batch/{scan_id}/summary", { params: { path: { scan_id: scan.data!.id } }, body: context(work) })),
    placeholderData: (old) => (old?.id === scan.data?.id ? old : undefined),
  });
  const gone = counts.error instanceof ApiError && counts.error.code === "gone";
  const { refetch } = scan;
  useEffect(() => {
    if (gone) void refetch(); // the server keeps the last few folders only
  }, [gone, refetch]);
  const running = useQuery({ queryKey: ["scanning"], enabled: false, queryFn: () => "" });
  const job = useQuery<Schemas["JobView"] | null>({ queryKey: jobKey(running.data), enabled: false, queryFn: () => null });
  /** Reads the folder again now, for these settings, and shows what was found. */
  const refresh = async (w: Work) => {
    const now = await read(w);
    client.setQueryData(key, now);
    return now;
  };
  return { scan, counts: counts.data, refresh, progress: scan.isFetching ? job.data : null };
}

/** One page of previews. Missing pictures are made in the background and arrive one by one. */
export function useGrid(scanId: string | undefined, work: Work, view: GridView) {
  const grid = useQuery({
    queryKey: [...FOLDER, scanId, "grid", work, view],
    enabled: !!scanId,
    staleTime: 0, // another page may have stopped the job that made these previews
    queryFn: () =>
      ok<Schemas["Grid"]>(
        api.POST("/api/batch/{scan_id}/query", { params: { path: { scan_id: scanId! } }, body: { ...context(work), ...view } }),
      ),
    placeholderData: (old, query) => (query?.queryKey[1] === scanId ? old : undefined),
  });
  const id = grid.data?.job?.id;
  const job = useQuery<Schemas["JobView"] | null>({ queryKey: jobKey(id), enabled: false, queryFn: () => null }).data;
  const made = useQuery<Record<string, Tile>>({ queryKey: previewsKey(id), enabled: false, queryFn: () => ({}) }).data;
  const errors = useQuery<Record<string, string>>({ queryKey: errorsKey(id), enabled: false, queryFn: () => ({}) }).data;

  // The filter needed every crop first: now that they are there, ask again.
  const again = !!grid.data && !grid.isPlaceholderData && (job?.state === "cancelled" || (!grid.data.ready && job?.state === "done"));
  const { refetch } = grid;
  useEffect(() => {
    if (again) void refetch();
  }, [again, id, refetch]);

  const tiles = (grid.data?.tiles ?? []).map((t) => (t.thumb_url ? t : (made?.[t.id] ?? t)));
  return { grid, tiles, job: job ?? grid.data?.job ?? null, errors: errors ?? {} };
}

/** Converting: start, progress, cancel, and what came of it. Goes on when another page is opened. */
export function useConvert(start: (draft: Draft) => Promise<Scan>) {
  const { batch, setBatch } = useApp();
  const client = useQueryClient();
  const id = batch.job ?? undefined;
  const convert = useMutation({
    mutationFn: async ({ settings, work }: { settings: Draft; work: Work }) => {
      const scan = await start(settings); // the folder may have changed since it was read
      const job = await ok<Schemas["JobView"]>(
        api.POST("/api/batch/{scan_id}/convert", {
          params: { path: { scan_id: scan.id } },
          body: { settings, choices: work.choices, save_report: batch.report },
        }),
      );
      setBatch({ job: job.id, results: true });
    },
  });
  const result = useQuery({
    queryKey: ["batch-result", id],
    enabled: !!id,
    queryFn: async () => {
      const end = await finished(client, id!);
      void client.invalidateQueries({ queryKey: FOLDER }); // more files exist now, more photos were processed before
      return end;
    },
  });
  const live = useQuery<Schemas["JobView"] | null>({ queryKey: jobKey(id), enabled: false, queryFn: () => null }).data;
  const cancel = useMutation({
    mutationFn: () => ok<Schemas["JobView"]>(api.DELETE("/api/jobs/{job_id}", { params: { path: { job_id: id! } } })),
  });
  const running = !!id && result.isPending;
  return { convert, result: result.data, error: convert.error ?? result.error, running, live: running ? live : null, cancel };
}

/** The CSV of a finished batch. */
export function useBatchReport(work: Work, jobId: string | null) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const started = await ok<Schemas["JobView"]>(api.POST("/api/exports/report", { body: { ...context(work), job_id: jobId } }));
      const { job, file_url } = await finished(client, started.id);
      if (!file_url) throw new Error(job.error ?? "The report could not be made.");
      download(file_url);
    },
  });
}
