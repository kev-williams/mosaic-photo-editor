"use client";

import { FileSpreadsheet, FolderArchive, Loader } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Item, Rendered, Schemas } from "@/lib/api";
import type { Work } from "@/lib/app-context";
import { fileSize } from "@/lib/format";
import { useExport } from "@/lib/use-photos";

/** Totals for every photo on the page, and all of them as one zip or a CSV report. */
export function Exports({
  items,
  results,
  work,
  job,
}: {
  items: Item[];
  results: Record<string, Rendered>;
  work: Work;
  job: Schemas["JobView"] | undefined;
}) {
  const make = useExport(work);
  const made = items.map((i) => results[i.id]).filter((r): r is Rendered => !!r?.bytes_out);
  const busy = job && ["queued", "running"].includes(job.state) && made.length < items.length;
  const from = items.reduce((n, i) => n + i.bytes, 0);
  const to = made.reduce((n, r) => n + r.bytes_out, 0);
  const icon = (kind: "zip" | "report", still: React.ReactNode) =>
    make.isPending && make.variables === kind ? <Loader className="animate-spin" /> : still;
  return (
    <section aria-label="All photos" className="flex h-full w-60 shrink-0 flex-col justify-center gap-2 border-l px-3">
      {make.error ? (
        <p role="alert" className="text-destructive text-xs font-medium">
          {make.error.message}
        </p>
      ) : (
        <p className="text-muted-foreground text-xs leading-relaxed tabular-nums" title={busy ? job.message : undefined}>
          <span className="text-foreground font-semibold">
            {busy ? `Converting ${made.length} of ${items.length}` : `${made.length} of ${items.length} ready`}
          </span>
          <br />
          {items.length > 40 ? "Batch is faster for this many" : `${fileSize(from)} in, ${fileSize(to)} out`}
        </p>
      )}
      <div className="flex gap-2">
        <Button size="sm" variant="outline" className="flex-1" disabled={!made.length || make.isPending} onClick={() => make.mutate("zip")}>
          {icon("zip", <FolderArchive />)} All (.zip)
        </Button>
        <Button size="sm" variant="outline" className="flex-1" disabled={!made.length || make.isPending} onClick={() => make.mutate("report")}>
          {icon("report", <FileSpreadsheet />)} Report
        </Button>
      </div>
    </section>
  );
}
