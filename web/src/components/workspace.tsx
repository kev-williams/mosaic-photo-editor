"use client";

import { ChevronLeft, ChevronRight, Download, FolderOpen, History, ImageOff, Loader, Save, Trash2, TriangleAlert } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { api, ok, type Rendered, type Schemas } from "@/lib/api";
import { useApp } from "@/lib/app-context";
import { droppedFiles } from "@/lib/dropped";
import { fileSize, pixels } from "@/lib/format";
import { useCropChange, useItems, usePhoto, useResults } from "@/lib/use-photos";
import { useWide } from "@/lib/use-wide";
import { CropTools } from "./crop-view";
import { EmptyWorkspace, useBrowse } from "./drop-zone";
import { Duplicates } from "./duplicates";
import { Exports } from "./exports";
import { Filmstrip } from "./filmstrip";
import { IconButton } from "./icon-button";
import { Inspector } from "./inspector";
import { Notice } from "./notice";
import { PhotoView } from "./photo-view";

type View = "crop" | "split" | "result";
const VIEWS: { id: View; name: string }[] = [
  { id: "crop", name: "Crop" },
  { id: "split", name: "Split" },
  { id: "result", name: "Result" },
];

function ResultFacts({ result }: { result: Rendered }) {
  const from = `from ${pixels(result.source_size)}, ${fileSize(result.bytes_in)}`;
  return (
    <p className="text-muted-foreground min-w-0 truncate tabular-nums" title={[from, result.note].filter(Boolean).join(". ")}>
      <span className="text-foreground font-semibold">{result.filename}</span>
      {"   "}
      {pixels(result.size)} · {fileSize(result.bytes_out)}
      {result.quality ? ` · quality ${result.quality}` : ""}
      {result.note && !result.warning && <span className="ml-2">{result.note}</span>}
    </p>
  );
}

function SavedNote({ saved, canReveal }: { saved: Schemas["Saved"]; canReveal: boolean }) {
  const reveal = useMutation({
    mutationFn: () => ok<Schemas["Ok"]>(api.POST("/api/system/reveal", { body: { target: "saved", id: saved.id } })),
  });
  return (
    <div className="flex min-w-0 items-center gap-1">
      <p role="status" className="text-success min-w-0 truncate font-medium" title={saved.path}>
        Saved to {saved.path}
      </p>
      {canReveal && (
        <Button variant="ghost" size="sm" onClick={() => reveal.mutate()}>
          <FolderOpen /> Show in Finder
        </Button>
      )}
    </div>
  );
}

export function Workspace() {
  const app = useApp();
  const boot = app.boot!;
  const work = app.works!.upload;
  const { settings } = work;
  const [picked, setPicked] = useState<string>();
  const [wanted, setView] = useState<View>("split");
  const [over, setOver] = useState(false);
  const wide = useWide();
  const view = wide || wanted !== "split" ? wanted : "crop";

  const { items: all, loading, upload, browse, remove } = useItems();
  const { process, results, errors, job } = useResults(all, work);
  const items = process ? all.filter((i) => !process.left_out.includes(i.id)) : all;
  const index = Math.max(0, items.findIndex((i) => i.id === picked));
  const item = items[index];
  // which photos are left out as duplicates is known a moment after they are added
  const { editor, rendered, save } = usePhoto(!process || item?.error ? undefined : item?.id, work);
  const { change, busy } = useCropChange();
  const { field, open } = useBrowse(boot, upload.mutate, browse.mutate);

  const adding = upload.isPending || browse.isPending;
  const addError = (upload.error ?? browse.error ?? remove.error)?.message ?? upload.data?.message ?? "";
  const result = rendered.data;
  const making = busy || rendered.isFetching; // the file does not match the crop on screen yet
  const choose = (id: string | undefined) => {
    if (!id) return;
    setPicked(id);
    save.reset();
  };
  const onKey = useEffectEvent((e: KeyboardEvent) => {
    if (e.key !== "PageUp" && e.key !== "PageDown") return;
    if ((e.target as HTMLElement).closest?.("aside, [role=dialog], [role=menu]")) return; // sliders use these keys too
    e.preventDefault();
    choose(items[index + (e.key === "PageUp" ? -1 : 1)]?.id);
  });
  useEffect(() => {
    const key = (e: KeyboardEvent) => onKey(e);
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const drop = async (data: DataTransfer) => {
    const files = await droppedFiles(data, boot.input_extensions);
    if (files.length) upload.mutate(files);
  };
  const removeThis = () => {
    const next = items[index + 1] ?? items[index - 1];
    if (item) remove.mutate({ id: item.id });
    setPicked(next?.id);
    save.reset();
  };

  // why the strip says Check: something about the crop, lost colour or detail, or both
  const advice = [result?.attention && result.label, result?.warning].filter(Boolean).join(". ");
  const problem = item?.error || editor.error?.message || rendered.error?.message;

  return (
    <div className="flex min-h-0 flex-1">
      <main
        className="bg-canvas relative flex min-w-0 flex-1 flex-col"
        onDragOver={(e) => {
          if (!e.dataTransfer.types.includes("Files")) return;
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          void drop(e.dataTransfer);
        }}
      >
        {field}
        {over && (
          <div className="border-primary bg-background/80 pointer-events-none absolute inset-2 z-20 grid place-items-center rounded-xl border-2 text-base font-semibold">
            Drop to add
          </div>
        )}
        {!item ? (
          <EmptyWorkspace busy={adding || loading} onBrowse={open} error={addError} />
        ) : (
          <>
            <div className="bg-card flex h-11 shrink-0 items-center gap-1 border-b px-3">
              <IconButton label="Previous photo" disabled={index === 0} onClick={() => choose(items[index - 1]?.id)}>
                <ChevronLeft />
              </IconButton>
              <span className="text-muted-foreground tabular-nums">
                {index + 1} of {items.length}
              </span>
              <IconButton
                label="Next photo"
                disabled={index === items.length - 1}
                onClick={() => choose(items[index + 1]?.id)}
              >
                <ChevronRight />
              </IconButton>
              <h1 className="ml-2 min-w-0 truncate font-semibold">{item.name}</h1>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" size="icon" aria-label="Remove photos" title="Remove photos">
                    <Trash2 />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start" className="w-64">
                  <DropdownMenuItem onSelect={removeThis}>Remove this photo</DropdownMenuItem>
                  {all.some((i) => i.browsed) && all.some((i) => !i.browsed) && (
                    <DropdownMenuItem onSelect={() => remove.mutate("browsed")}>Remove browsed photos</DropdownMenuItem>
                  )}
                  <DropdownMenuItem onSelect={() => remove.mutate("all")}>Remove all {all.length} photos</DropdownMenuItem>
                  <p className="text-muted-foreground px-2 py-1.5 text-xs">Only from this page. Your files are not deleted.</p>
                </DropdownMenuContent>
              </DropdownMenu>
              {result?.seen && (
                <p className="text-muted-foreground flex min-w-0 items-center gap-1.5" title={result.seen}>
                  <History aria-hidden className="size-4 shrink-0" /> <span className="truncate">{result.seen}</span>
                </p>
              )}
              <span className="flex-1" />
              {adding && <Loader aria-label="Adding photos" className="text-muted-foreground size-4 animate-spin" />}
              {addError && (
                <p role="alert" className="text-destructive truncate" title={addError}>
                  {addError}
                </p>
              )}
              <ToggleGroup
                type="single"
                aria-label="View"
                variant="outline"
                size="sm"
                spacing={0}
                value={view}
                onValueChange={(v) => v && setView(v as View)}
              >
                {VIEWS.filter((v) => wide || v.id !== "split").map((v) => (
                  <ToggleGroupItem key={v.id} value={v.id} className="px-3!">
                    {v.name}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            </div>
            {process && (
              <Duplicates
                process={process}
                choices={work.choices}
                onChoose={(name, choice) => app.setWork({ ...work, choices: { ...work.choices, [name]: choice } })}
              />
            )}

            {problem ? (
              <div className="grid min-h-0 flex-1 place-items-center">
                <Notice alert icon={<ImageOff />} title="This photo can't be shown">
                  {problem}
                </Notice>
              </div>
            ) : (
              <PhotoView
                key={item.id}
                id={item.id}
                work={work}
                editor={editor.data}
                rendered={rendered}
                showCrop={view !== "result"}
                showResult={view !== "crop"}
              />
            )}

            {!problem && advice && (
              <p
                role="status"
                className="bg-card text-warning flex shrink-0 items-start gap-2 border-t px-4 py-2 leading-relaxed"
              >
                <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
                <span className="first-letter:uppercase">{advice}.</span>
              </p>
            )}
            {!problem && (
              <div className="bg-card flex h-13 shrink-0 items-center gap-4 border-t px-3">
                {editor.data && (
                  <CropTools
                    editor={editor.data}
                    busy={busy}
                    onStep={(step) => {
                      save.reset();
                      change.mutate({ id: item.id, work, step });
                    }}
                  />
                )}
                <div className="ml-auto flex min-w-0 items-center gap-2">
                  {result && !save.data && !save.error && <ResultFacts result={result} />}
                  {save.data && <SavedNote saved={save.data} canReveal={boot.can_reveal} />}
                  {save.error && (
                    <p role="alert" className="text-destructive truncate">
                      {save.error.message}
                    </p>
                  )}
                  <Button variant="outline" disabled={!result || making || save.isPending} onClick={() => save.mutate()}>
                    <Save /> Save
                  </Button>
                  {making || !result?.download_url ? (
                    <Button disabled>
                      <Download /> Download
                    </Button>
                  ) : (
                    <Button asChild>
                      <a href={result.download_url} download={result.filename}>
                        <Download /> Download
                      </a>
                    </Button>
                  )}
                </div>
              </div>
            )}
            <div className="bg-card flex h-29 shrink-0 border-t">
              <Filmstrip items={items} results={results} errors={errors} selected={item.id} onSelect={choose} onAdd={open} />
              <Exports items={items} results={results} work={work} job={job} />
            </div>
          </>
        )}
      </main>
      <Inspector
        boot={boot}
        applied={settings}
        photoId={item?.error ? undefined : item?.id}
        onApply={(next) => {
          app.setWork({ ...work, settings: next });
          save.reset();
        }}
      />
    </div>
  );
}
