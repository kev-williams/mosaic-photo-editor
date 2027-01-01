"use client";

import { ChevronLeft, ChevronRight, Crop, History, ImageOff, Loader, Search, SearchX, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { Tile } from "@/lib/api";
import type { GridView, useGrid } from "@/lib/use-batch";
import { IconButton } from "./icon-button";
import { Notice } from "./notice";

const FILTERS: { id: GridView["filter"]; name: string; crop?: boolean }[] = [
  { id: "all", name: "All photos" },
  { id: "attention", name: "Needs attention", crop: true },
  { id: "no_face", name: "No face found", crop: true },
  { id: "adjusted", name: "Adjusted", crop: true },
  { id: "not_adjusted", name: "Not adjusted", crop: true },
  { id: "seen", name: "Processed before" },
  { id: "new", name: "New" },
];
const SORTS: { id: GridView["sort"]; name: string; crop?: boolean }[] = [
  { id: "name", name: "Name (A-Z)" },
  { id: "name_desc", name: "Name (Z-A)" },
  { id: "newest", name: "Newest first" },
  { id: "oldest", name: "Oldest first" },
  { id: "largest", name: "Largest first" },
  { id: "attention", name: "Needs attention first", crop: true },
];

/** What was asked for, without the filters that need a crop when nothing is cropped. */
export function allowed(view: GridView, cropped: boolean): GridView {
  const fits = (list: { id: string; crop?: boolean }[], id: string) => cropped || !list.find((x) => x.id === id)?.crop;
  return {
    ...view,
    filter: fits(FILTERS, view.filter) ? view.filter : "all",
    sort: fits(SORTS, view.sort) ? view.sort : "name",
  };
}

function Pick<T extends string>({ label, value, options, onChange }: {
  label: string;
  value: T;
  options: { id: T; name: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <Select value={value} onValueChange={(v) => onChange(v as T)}>
      <SelectTrigger aria-label={label} className="w-44">
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper">
        {options.map((o) => (
          <SelectItem key={o.id} value={o.id}>
            {o.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export function GridTools({ view, cropped, onChange }: { view: GridView; cropped: boolean; onChange: (v: GridView) => void }) {
  const set = (change: Partial<GridView>) => onChange({ ...view, page: 1, ...change });
  return (
    <div className="flex min-w-0 flex-1 items-center gap-2">
      <Pick label="Show" value={view.filter} options={FILTERS.filter((f) => cropped || !f.crop)} onChange={(filter) => set({ filter })} />
      <div className="relative min-w-24 flex-1">
        <Search aria-hidden className="text-muted-foreground pointer-events-none absolute top-2 left-2.5 size-4" />
        <Input
          type="search"
          aria-label="Search file names"
          placeholder="Search file names"
          maxLength={200}
          className="pl-8"
          value={view.search}
          onChange={(e) => set({ search: e.target.value })}
        />
      </div>
      <Pick label="Sort" value={view.sort} options={SORTS.filter((s) => cropped || !s.crop)} onChange={(sort) => set({ sort })} />
    </div>
  );
}

function Picture({ tile, error }: { tile: Tile; error?: string }) {
  return (
    <>
      <span className="bg-canvas relative grid aspect-square place-items-center overflow-hidden rounded-md">
        {tile.thumb_url ? (
          <img src={tile.thumb_url} alt="" className="size-full object-contain" />
        ) : error ? (
          <ImageOff aria-hidden className="text-canvas-foreground size-6" />
        ) : (
          <span className="bg-muted size-full animate-pulse" />
        )}
        <span className="absolute bottom-1 left-1 flex gap-1 [&>span]:rounded-sm [&>span]:p-0.5 [&_svg]:size-3.5">
          {(tile.attention || error) && (
            <span className="bg-card text-warning">
              <TriangleAlert aria-hidden />
              <span className="sr-only">Check</span>
            </span>
          )}
          {tile.manual && (
            <span className="bg-card text-foreground">
              <Crop aria-hidden />
              <span className="sr-only">Adjusted</span>
            </span>
          )}
          {tile.seen && (
            <span className="bg-card text-foreground">
              <History aria-hidden />
              <span className="sr-only">Processed before</span>
            </span>
          )}
        </span>
      </span>
      <span className="mt-1.5 block truncate text-xs font-medium">{tile.name}</span>
      <span className={`block truncate text-xs ${tile.attention || error ? "text-warning" : "text-canvas-foreground"}`}>
        {error ?? tile.label ?? "\u00a0"}
      </span>
    </>
  );
}

const TILE = "block w-full rounded-lg p-1.5 text-left";

export function PhotoGrid({
  state: { grid, tiles, job, errors },
  filtered,
  onOpen,
  onPage,
}: {
  state: ReturnType<typeof useGrid>;
  filtered: boolean;
  onOpen?: (tile: Tile) => void; // absent when whole photos are kept: there is no crop to adjust
  onPage: (page: number) => void;
}) {
  const data = grid.data;
  if (grid.error)
    return (
      <Notice alert icon={<ImageOff />} title="The previews can't be shown">
        {grid.error.message}
      </Notice>
    );
  if (!data?.ready)
    return (
      <div role="status">
        <Notice icon={<Loader className="animate-spin" />} title={data ? "Checking crops" : "Loading previews"}>
          {job && job.total > 0 && `${job.done} of ${job.total}`}
        </Notice>
      </div>
    );
  if (!tiles.length)
    return (
      <Notice icon={<SearchX />} title={filtered ? "No photos match" : "No photos to preview"}>
        {filtered && "Choose All photos, or clear the search."}
      </Notice>
    );
  const first = (data.page - 1) * 30 + 1;
  return (
    <section aria-label="Previews" className="w-full self-start">
      <div className="text-canvas-foreground flex h-8 items-center gap-2 px-1.5 text-xs">
        <p role="status" className="flex-1 tabular-nums">
          {first}-{first + tiles.length - 1} of {data.total}
          {data.total !== data.unfiltered && ` (${data.unfiltered} in the folder)`}
          {onOpen && ". Click a photo to adjust its crop."}
        </p>
        {data.pages > 1 && (
          <nav aria-label="Pages of previews" className="flex items-center gap-1 tabular-nums">
            <IconButton label="Previous page" disabled={data.page === 1} onClick={() => onPage(data.page - 1)}>
              <ChevronLeft />
            </IconButton>
            Page {data.page} of {data.pages}
            <IconButton label="Next page" disabled={data.page === data.pages} onClick={() => onPage(data.page + 1)}>
              <ChevronRight />
            </IconButton>
          </nav>
        )}
      </div>
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(148px,1fr))] gap-2" aria-busy={grid.isFetching}>
        {tiles.map((tile) => {
          const error = errors[tile.id];
          const title = [tile.name, error ?? tile.label, tile.seen].filter(Boolean).join("\n");
          return (
            <li key={tile.id}>
              {onOpen ? (
                <button type="button" data-photo={tile.id} title={title} onClick={() => onOpen(tile)} className={`${TILE} hover:bg-card cursor-pointer`}>
                  <Picture tile={tile} error={error} />
                </button>
              ) : (
                <div title={title} className={TILE}>
                  <Picture tile={tile} error={error} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** The search as typed, a moment later: every letter must not ask the server again. */
export function useSettled(view: GridView): GridView {
  const [search, setSearch] = useState(view.search);
  useEffect(() => {
    const wait = setTimeout(() => setSearch(view.search), 200);
    return () => clearTimeout(wait);
  }, [view.search]);
  return { ...view, search };
}

/** Puts the focus back on the photo that was open. */
export function useReturnFocus(id: string | undefined, open: boolean) {
  useEffect(() => {
    if (!open && id) document.querySelector<HTMLElement>(`[data-photo="${id}"]`)?.focus();
  }, [open, id]);
}
