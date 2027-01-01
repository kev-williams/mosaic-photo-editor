"use client";

import { useIsMutating, useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useMemo } from "react";
import { api, ok, uploadFiles, type Editor, type Item, type Rendered, type Schemas, type Step } from "./api";
import { errorsKey, jobKey, resultsKey, type Work } from "./app-context";
import type { Box } from "./crop";

const ITEMS = ["items"] as const;
/** Everything read from a scanned folder: counts and previews. */
export const FOLDER = ["folder"] as const;
const NO_ITEMS: Item[] = [];

export function useItems() {
  const client = useQueryClient();
  const items = useQuery({ queryKey: ITEMS, queryFn: () => ok<Item[]>(api.GET("/api/items")) });
  const show = (added: { items: Item[] }) => client.setQueryData(ITEMS, added.items);
  const upload = useMutation({ mutationFn: uploadFiles, onSuccess: show });
  const browse = useMutation({ mutationFn: () => ok<Schemas["Added"]>(api.POST("/api/items/browse")), onSuccess: show });
  /** Takes photos off the page. The files themselves are never deleted. */
  const remove = useMutation({
    mutationFn: (what: { id: string } | "all" | "browsed") =>
      ok<Schemas["Ok"]>(
        typeof what === "object"
          ? api.DELETE("/api/items/{item_id}", { params: { path: { item_id: what.id } } })
          : api.DELETE("/api/items", { params: { query: { browsed_only: what === "browsed" } } }),
      ),
    onSuccess: (_, what) =>
      client.setQueryData<Item[]>(ITEMS, (old = []) =>
        old.filter((i) => (typeof what === "object" ? i.id !== what.id : what === "browsed" && !i.browsed)),
      ),
  });
  return { items: items.data ?? NO_ITEMS, loading: items.isPending, upload, browse, remove };
}

const renderKey = (id: string | undefined, work: Work) => ["render", id, work] as const;
const editorKey = (id: string | undefined, work: Work) => ["editor", id, work] as const;
const latestKey = (work: Work) => ["latest", work] as const;

type Change = { id: string; work: Work } & ({ step: Step } | { box: Box });
const CROPPING = ["crop"] as const;

/** Sends a crop to Python, which fits and saves it, then fetches the real result. One at a time, in order. */
export function useCropChange() {
  const client = useQueryClient();
  const change = useMutation({
    mutationKey: CROPPING,
    scope: { id: "crop" },
    mutationFn: ({ id, work, ...what }: Change) => {
      const params = { path: { item_id: id } };
      return ok<Editor>(
        "step" in what
          ? api.POST("/api/items/{item_id}/crop/step", { params, body: { ...work, action: what.step } })
          : api.PUT("/api/items/{item_id}/crop", { params, body: { ...work, box: what.box } }),
      );
    },
    onSuccess: async (editor, { id, work }) => {
      client.setQueryData(editorKey(id, work), editor);
      if (work.page === "batch") void client.invalidateQueries({ queryKey: FOLDER }); // its tile and the counts
      if (client.isMutating({ mutationKey: CROPPING }) > 1) return; // the next change makes the result
      // A first result still being made shows the old crop, and a refetch alone would wait for it and keep it.
      await client.cancelQueries({ queryKey: renderKey(id, work) });
      void client.invalidateQueries({ queryKey: renderKey(id, work), refetchType: "all" });
    },
  });
  return { change, busy: useIsMutating({ mutationKey: CROPPING }) > 0 };
}

/** The photo that is open: its crop and its real result, both made by Python. */
export function usePhoto(id: string | undefined, work: Work) {
  const client = useQueryClient();
  const params = { path: { item_id: id ?? "" } };
  const editor = useQuery({
    queryKey: editorKey(id, work),
    enabled: !!id,
    queryFn: () => ok<Editor>(api.POST("/api/items/{item_id}/editor", { params, body: work })),
  });
  const rendered = useQuery({
    queryKey: renderKey(id, work),
    enabled: !!id,
    queryFn: async ({ signal }) => {
      const made = await ok<Rendered>(api.POST("/api/items/{item_id}/render", { params, body: work, signal }));
      client.setQueryData<Record<string, Rendered>>(latestKey(work), (old) => ({ ...old, [made.id]: made }));
      return made;
    },
  });
  const save = useMutation({
    mutationFn: () => ok<Schemas["Saved"]>(api.POST("/api/items/{item_id}/save", { params, body: { settings: work.settings, choices: work.choices } })),
  });
  return { editor, rendered, save };
}

const nothing = { enabled: false, queryFn: () => ({}) } as const;

/** Results for every photo, made in the background. They arrive one by one. */
export function useResults(items: Item[], work: Work) {
  const ids = items.map((i) => i.id);
  const process = useQuery({
    queryKey: ["process", ids, work],
    enabled: ids.length > 0,
    queryFn: () => ok<Schemas["Processing"]>(api.POST("/api/upload/process", { body: { settings: work.settings, choices: work.choices } })),
    placeholderData: (old) => old,
  });
  const id = process.data?.job.id;
  const made = useQuery<Record<string, Rendered>>({ queryKey: resultsKey(id), ...nothing });
  const latest = useQuery<Record<string, Rendered>>({ queryKey: latestKey(work), ...nothing });
  const errors = useQuery<Record<string, string>>({ queryKey: errorsKey(id), ...nothing });
  const job = useQuery<Schemas["JobView"] | null>({ queryKey: jobKey(id), enabled: false, queryFn: () => null });
  // a photo that was opened has the newest result: its crop may have changed since the job ran
  const results = useMemo(() => ({ ...made.data, ...latest.data }), [made.data, latest.data]);
  return { process: process.data, results, errors: errors.data ?? {}, job: job.data ?? process.data?.job };
}

/** Waits for a job to end. The end arrives as an event; one check covers a job that was quicker than us. */
export async function finished(client: QueryClient, id: string): Promise<Schemas["JobDetail"]> {
  const over = (j?: Schemas["JobView"] | null) => !!j && ["done", "failed", "cancelled"].includes(j.state);
  const detail = () => ok<Schemas["JobDetail"]>(api.GET("/api/jobs/{job_id}", { params: { path: { job_id: id } } }));
  const first = await detail();
  if (over(first.job)) return first;
  client.setQueryData<Schemas["JobView"] | null>(jobKey(id), (known) => known ?? first.job);
  await new Promise<void>((done) => {
    const look = () => over(client.getQueryData<Schemas["JobView"]>(jobKey(id))) && (stop(), done());
    const stop = client.getQueryCache().subscribe(look);
    look();
  });
  return detail();
}

export function download(url: string) {
  const link = document.createElement("a");
  link.href = url;
  link.download = "";
  document.body.append(link);
  link.click();
  link.remove();
}

/** Prepares a zip or CSV of every photo, then downloads it. */
export function useExport(work: Work) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (kind: "zip" | "report") => {
      const body = { settings: work.settings, choices: work.choices };
      const started = await ok<Schemas["JobView"]>(
        kind === "zip" ? api.POST("/api/exports/zip", { body }) : api.POST("/api/exports/report", { body }),
      );
      const { job, file_url } = await finished(client, started.id);
      if (!file_url) throw new Error(job.error ?? "The file could not be made.");
      download(file_url);
    },
  });
}
