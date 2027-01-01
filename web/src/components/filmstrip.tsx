"use client";

import { Crop, History, Plus, TriangleAlert } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Item, Rendered } from "@/lib/api";
import { cn } from "@/lib/utils";
import { IconButton } from "./icon-button";

const problemOf = (item: Item, result?: Rendered, error?: string) =>
  item.error || error || (result?.attention && result.label) || result?.warning || "";

function Mark({ problem, result }: { problem: string; result?: Rendered }) {
  if (problem)
    return (
      <span className="bg-card text-warning block rounded-sm p-0.5">
        <TriangleAlert aria-hidden className="size-3.5" />
        <span className="sr-only">Check</span>
      </span>
    );
  if (result?.manual)
    return (
      <span className="bg-card text-foreground block rounded-sm p-0.5" title="Adjusted">
        <Crop aria-hidden className="size-3.5" />
        <span className="sr-only">Adjusted</span>
      </span>
    );
  return null;
}

export function Filmstrip({
  items,
  results,
  errors,
  selected,
  onSelect,
  onAdd,
}: {
  items: Item[];
  results: Record<string, Rendered>;
  errors: Record<string, string>; // photos that could not be converted, with the reason
  selected: string | undefined;
  onSelect: (id: string) => void;
  onAdd: () => void;
}) {
  const current = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    void current.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [selected]);

  return (
    <section aria-label="Photos" className="flex min-w-0 flex-1 items-center gap-2 pl-3">
      <IconButton label="Add photos" variant="outline" className="h-20 w-11 shrink-0" onClick={onAdd}>
        <Plus />
      </IconButton>
      <ul className="flex h-full min-w-0 flex-1 items-center gap-2 overflow-x-auto px-1.5">
        {items.map((item) => {
          const result = results[item.id];
          const problem = problemOf(item, result, errors[item.id]);
          const here = item.id === selected;
          return (
            <li key={item.id} className="shrink-0">
              <button
                ref={here ? current : undefined}
                type="button"
                aria-current={here || undefined}
                title={[item.name, problem, result?.seen].filter(Boolean).join("\n")}
                onClick={() => onSelect(item.id)}
                className={cn(
                  "bg-canvas relative block h-20 min-w-14 cursor-pointer overflow-hidden rounded-md",
                  here ? "ring-primary ring-2" : "ring-border ring-1 hover:ring-input",
                )}
              >
                {result?.thumb_url ? (
                  <img src={result.thumb_url} alt="" className="mx-auto h-20 w-auto max-w-40 object-contain" />
                ) : (
                  <span className={cn("bg-muted block h-20 w-16", !problem && "animate-pulse")} />
                )}
                <span className="sr-only">{item.name}</span>
                <span className="absolute bottom-1 left-1">
                  <Mark problem={problem} result={result} />
                </span>
                {result?.seen && (
                  <span className="bg-card text-foreground absolute top-1 right-1 rounded-sm p-0.5">
                    <History aria-hidden className="size-3.5" />
                    <span className="sr-only">Processed before</span>
                  </span>
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
