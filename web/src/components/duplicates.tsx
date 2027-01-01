"use client";

import { Copy } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import type { Schemas } from "@/lib/api";
import { fileSize, pixels } from "@/lib/format";

/** Photos that would get the same file name, or are the same file twice. */
export function Duplicates({
  process,
  choices,
  onChoose,
}: {
  process: Pick<Schemas["Processing"], "conflicts" | "skipped">;
  choices: Record<string, string>; // what was just picked, before the server has answered
  onChoose: (name: string, choice: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const { conflicts, skipped } = process;
  const same = skipped.filter((s) => !s.note.startsWith("name clash")).map((s) => s.source);
  if (!conflicts.length && !same.length) return null;
  const names = conflicts.length === 1 ? `Several photos are named "${conflicts[0]?.name}".` : `${conflicts.length} names are used by several photos.`;
  return (
    <div role="status" className="bg-accent text-accent-foreground flex shrink-0 items-center gap-2 border-b px-4 py-1.5">
      <Copy aria-hidden className="size-4 shrink-0" />
      <p className="min-w-0 flex-1 truncate" title={same.join(", ")}>
        {conflicts.length > 0 && `${names} `}
        {same.length > 0 && `Left out ${same.length} exact duplicate${same.length > 1 ? "s" : ""}: ${same.join(", ")}`}
      </p>
      {conflicts.length > 0 && (
        <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
          Choose which to keep
        </Button>
      )}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogTitle>Same name, different files</DialogTitle>
          <DialogDescription>Choose which photo to keep for each name, or keep them all.</DialogDescription>
          {conflicts.map((c) => (
            <fieldset key={c.name} className="space-y-1">
              <legend className="mb-1 font-semibold">{c.name}</legend>
              {[
                ...c.options.map((o) => ({ id: o.id, text: `${o.name}, ${pixels(o.size)}, ${fileSize(o.bytes)}` })),
                { id: "all", text: "Keep all, numbered -2, -3..." },
              ].map((o) => (
                <label key={o.id} className="hover:bg-muted flex cursor-pointer items-center gap-2.5 rounded-md px-2 py-1.5">
                  <input
                    type="radio"
                    name={`keep-${c.name}`}
                    className="accent-primary size-4"
                    checked={(choices[c.name] ?? c.choice) === o.id}
                    onChange={() => onChoose(c.name, o.id)}
                  />
                  {o.text}
                </label>
              ))}
            </fieldset>
          ))}
          <DialogFooter>
            <DialogClose asChild>
              <Button>Done</Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
