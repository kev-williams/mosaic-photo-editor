"use client";

import { ArrowLeft, ChevronLeft, ChevronRight, FolderSearch, FolderX, ImageOff, Loader, TriangleAlert, X } from "lucide-react";
import { useEffect, useEffectEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import type { Draft, Schemas, Tile } from "@/lib/api";
import { useApp, type Work } from "@/lib/app-context";
import { fileSize } from "@/lib/format";
import { useConvert, useFolders, useGrid, useScan, type GridView } from "@/lib/use-batch";
import { useCropChange, usePhoto } from "@/lib/use-photos";
import { useWide } from "@/lib/use-wide";
import { BatchResults } from "./batch-results";
import { CropTools } from "./crop-view";
import { Duplicates } from "./duplicates";
import { FolderBar } from "./folder-bar";
import { IconButton } from "./icon-button";
import { Inspector } from "./inspector";
import { Notice } from "./notice";
import { allowed, GridTools, PhotoGrid, useReturnFocus, useSettled } from "./photo-grid";
import { PhotoView } from "./photo-view";

const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-GB")} ${n === 1 ? one : many}`;

/** The crop editor for one photo of the batch. The same as on Upload, at preview quality. */
function BatchEditor({ photos, first, work, onDone }: { photos: Tile[]; first: string; work: Work; onDone: (last: string) => void }) {
  const [id, setId] = useState(first);
  const index = photos.findIndex((p) => p.id === id);
  const wide = useWide();
  const [view, setView] = useState<"crop" | "split" | "result">("split");
  const shown = wide || view !== "split" ? view : "crop";
  const { editor, rendered } = usePhoto(id, work);
  const { change, busy } = useCropChange();
  const go = (by: number) => {
    const next = photos[index + by];
    if (next) setId(next.id);
  };
  const onKey = useEffectEvent((e: KeyboardEvent) => {
    if (e.defaultPrevented || (e.target as HTMLElement).closest?.("aside, [role=dialog], [role=menu]")) return;
    if (e.key === "Escape") onDone(id);
    else if (e.key === "PageUp") go(-1);
    else if (e.key === "PageDown") go(1);
    else return;
    e.preventDefault();
  });
  useEffect(() => {
    const key = (e: KeyboardEvent) => onKey(e);
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const problem = editor.error?.message ?? rendered.error?.message ?? (rendered.data?.status === "error" ? rendered.data.note : "");
  const result = rendered.data;
  return (
    <>
      <div className="bg-card flex h-11 shrink-0 items-center gap-1 border-b px-3">
        <Button autoFocus variant="ghost" onClick={() => onDone(id)}>
          <ArrowLeft /> Previews
        </Button>
        <IconButton label="Previous photo" disabled={index <= 0} onClick={() => go(-1)}>
          <ChevronLeft />
        </IconButton>
        <span className="text-muted-foreground tabular-nums">
          {index + 1} of {photos.length}
        </span>
        <IconButton label="Next photo" disabled={index === photos.length - 1} onClick={() => go(1)}>
          <ChevronRight />
        </IconButton>
        <h2 className="ml-2 min-w-0 flex-1 truncate font-semibold">{photos[index]?.name}</h2>
        <ToggleGroup
          type="single"
          aria-label="View"
          variant="outline"
          size="sm"
          spacing={0}
          value={shown}
          onValueChange={(v) => v && setView(v as typeof view)}
        >
          <ToggleGroupItem value="crop" className="px-3!">Crop</ToggleGroupItem>
          {wide && <ToggleGroupItem value="split" className="px-3!">Split</ToggleGroupItem>}
          <ToggleGroupItem value="result" className="px-3!">Result</ToggleGroupItem>
        </ToggleGroup>
      </div>
      {problem ? (
        <div className="grid min-h-0 flex-1 place-items-center">
          <Notice alert icon={<ImageOff />} title="This photo can't be shown">
            {problem}
          </Notice>
        </div>
      ) : (
        <PhotoView
          key={id}
          {...{ id, work, rendered }}
          editor={editor.data}
          showCrop={shown !== "result"}
          showResult={shown !== "crop"}
        />
      )}
      <div className="bg-card flex h-13 shrink-0 items-center gap-4 border-t px-3">
        {editor.data && <CropTools editor={editor.data} busy={busy} onStep={(step) => change.mutate({ id, work, step })} />}
        <p className="text-muted-foreground ml-auto min-w-0 truncate">
          {result?.attention ? (
            <span className="text-warning font-medium">{result.label}</span>
          ) : (
            "Preview quality. Your crop is saved and used by Convert."
          )}
        </p>
      </div>
    </>
  );
}

function Counts({ counts, busy }: { counts: Schemas["ScanView"]; busy: boolean }) {
  const parts = [
    `${count(counts.images, "photo")}, ${fileSize(counts.bytes)}`,
    `${count(counts.to_create, "file")} to create`,
    counts.existing && `${counts.existing} already there, skipped`,
    counts.adjusted && `${counts.adjusted} adjusted`,
    counts.seen && `${counts.seen} processed in the last 7 days`,
  ].filter(Boolean);
  return (
    <div className="bg-card shrink-0 space-y-1 border-b px-4 py-2" aria-busy={busy}>
      <p role="status" className="tabular-nums">
        <span className="font-semibold">{parts[0]}</span>
        {parts.slice(1).map((p) => ` · ${p}`)}
      </p>
      <p className="text-muted-foreground truncate text-xs" title={counts.output_folder}>
        Converted files go to {counts.output_folder}
      </p>
      {counts.unreadable.length > 0 && (
        <p className="text-warning flex items-start gap-2" title={counts.unreadable.map((u) => u.name).join("\n")}>
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
          {count(counts.unreadable.length, "file")} could not be read. {counts.read_errors.join(" ")}
        </p>
      )}
    </div>
  );
}

function Progress({ job, onCancel, cancelling }: { job: Schemas["JobView"] | null; onCancel: () => void; cancelling: boolean }) {
  const done = job?.done ?? 0;
  const total = job?.total ?? 0;
  const stopping = cancelling || job?.state === "cancelling";
  return (
    <div className="bg-card flex h-16 shrink-0 items-center gap-4 border-t px-4">
      <div className="min-w-0 flex-1 space-y-1.5">
        <p className="flex justify-between gap-4 tabular-nums">
          <span className="truncate">
            <span className="font-semibold">
              {stopping ? "Stopping after the photos in progress" : (job?.message || "Converting").replace(/[. ]+$/, "")}
            </span>
            {!stopping && job?.current && <span className="text-muted-foreground"> {job.current}</span>}
          </span>
          {total > 0 && `${done} of ${total}`}
        </p>
        <div
          role="progressbar"
          aria-label="Converting"
          aria-valuemin={0}
          aria-valuemax={total || 1}
          aria-valuenow={done}
          className="bg-muted h-1.5 overflow-hidden rounded-full"
        >
          <div className="bg-primary h-full rounded-full transition-[width] duration-200" style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
        </div>
      </div>
      <Button variant="outline" disabled={stopping} onClick={onCancel}>
        <X /> Cancel
      </Button>
    </div>
  );
}

const START: GridView = { filter: "all", sort: "name", search: "", page: 1 };

export function BatchWorkspace() {
  const { boot, works, setWork, batch, setBatch } = useApp();
  const work = works!.batch;
  const { folders, set, pick } = useFolders();
  const { scan, counts, refresh, progress } = useScan(folders, work, batch.recursive);
  const cropped = work.settings.shape !== "full";
  const [view, setView] = useState(START);
  const [open, setOpen] = useState<{ photos: Tile[]; id: string } | null>(null);
  const [last, setLast] = useState<string>();
  const asked = allowed(view, cropped);
  const state = useGrid(scan.data?.id, work, useSettled(asked));
  useReturnFocus(last, !!open);

  // a different folder starts from the beginning
  const place = `${folders?.origin.path}|${batch.recursive}`;
  const [seenPlace, setSeenPlace] = useState(place);
  if (place !== seenPlace) {
    setSeenPlace(place);
    setView(START);
    setOpen(null);
  }

  const { convert, result, error, running, live, cancel } = useConvert((settings) => {
    const next = { ...work, settings };
    setWork(next);
    return refresh(next);
  });
  const busy = running || convert.isPending;
  const start = (settings: Draft) => {
    setOpen(null);
    cancel.reset();
    convert.mutate({ settings, work });
  };
  const failure = error?.message ?? (result && !result.batch ? result.job.error : null);
  const showResults = batch.results && !!result?.batch && !busy;
  const editing = open && cropped ? open : null;
  const missing = folders && !folders.origin.exists;

  return (
    <div className="flex min-h-0 flex-1">
      <main className="bg-canvas flex min-w-0 flex-1 flex-col">
        <h1 className="sr-only">Batch</h1>
        {folders && <FolderBar {...{ folders, set, pick, busy }} onRefresh={() => void scan.refetch()} />}
        {missing || scan.error || !folders || (!scan.data && !scan.error) ? (
          <div className="grid min-h-0 flex-1 place-items-center">
            {missing ? (
              <Notice alert icon={<FolderX />} title="Can't find the origin folder">
                {folders.origin.path}
                <br />
                {boot?.in_docker
                  ? "Only folders shared with Docker can be used (see docker/env.example)."
                  : "Choose another folder."}
              </Notice>
            ) : scan.error ? (
              <Notice alert icon={<FolderX />} title="The folder can't be read">
                {scan.error.message}
              </Notice>
            ) : (
              <div role="status">
                <Notice icon={<Loader className="animate-spin" />} title="Reading the folder">
                  {!!progress?.total && `${progress.done} of ${progress.total} photos`}
                </Notice>
              </div>
            )}
          </div>
        ) : scan.data!.images === 0 ? (
          <div className="grid min-h-0 flex-1 place-items-center">
            <Notice icon={<FolderSearch />} title="No photos in this folder">
              {!batch.recursive && "Turn on Include subfolders if they are in folders inside it."}
            </Notice>
          </div>
        ) : editing ? (
          <BatchEditor
            key={editing.id}
            photos={editing.photos}
            first={editing.id}
            work={work}
            onDone={(id) => {
              setLast(id);
              setOpen(null);
            }}
          />
        ) : (
          <>
            {counts && <Counts counts={counts} busy={scan.isFetching} />}
            {counts && (
              <Duplicates
                process={counts}
                choices={work.choices}
                onChoose={(name, choice) => setWork({ ...work, choices: { ...work.choices, [name]: choice } })}
              />
            )}
            <div className="flex h-12 shrink-0 items-center gap-3 px-4">
              {result?.batch && !busy && (
                <ToggleGroup
                  type="single"
                  aria-label="Show previews or results"
                  variant="outline"
                  spacing={0}
                  value={showResults ? "results" : "previews"}
                  onValueChange={(v) => v && setBatch({ results: v === "results" })}
                >
                  <ToggleGroupItem value="previews" className="px-3!">Previews</ToggleGroupItem>
                  <ToggleGroupItem value="results" className="px-3!">Results</ToggleGroupItem>
                </ToggleGroup>
              )}
              {!showResults && <GridTools view={asked} cropped={cropped} onChange={setView} />}
            </div>
            <div className={`flex min-h-0 flex-1 justify-center px-4 pb-4 ${showResults ? "" : "items-center overflow-y-auto"}`}>
              {showResults ? (
                <BatchResults detail={result} work={work} />
              ) : (
                <PhotoGrid
                  state={state}
                  filtered={asked.filter !== "all" || !!asked.search}
                  onOpen={cropped ? (tile) => setOpen({ photos: state.tiles, id: tile.id }) : undefined}
                  onPage={(page) => setView({ ...asked, page })}
                />
              )}
            </div>
          </>
        )}
        {failure && !busy && (
          <p role="alert" className="bg-card text-destructive shrink-0 border-t px-4 py-3 font-medium">
            {failure}
          </p>
        )}
        {busy && <Progress job={live ?? null} cancelling={cancel.isPending || cancel.isSuccess} onCancel={() => cancel.mutate()} />}
      </main>
      <Inspector
        boot={boot!}
        applied={work.settings}
        photoId={editing?.id ?? state.tiles[0]?.id}
        onApply={(settings) => setWork({ ...work, settings })}
        convert={{
          label: busy ? "Converting" : counts?.to_create ? `Convert ${count(counts.to_create, "photo")}` : "Convert",
          disabled: busy || !scan.data?.images,
          start,
        }}
      />
    </div>
  );
}
