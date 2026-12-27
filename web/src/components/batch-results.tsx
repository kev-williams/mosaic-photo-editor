"use client";

import { FileSpreadsheet, FolderOpen } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { api, ok, type Schemas } from "@/lib/api";
import { useApp, type Work } from "@/lib/app-context";
import { fileSize } from "@/lib/format";
import { useBatchReport } from "@/lib/use-batch";

const ORDER = ["error", "over cap", "ok", "skipped"];
const STATUS: Record<string, { name: string; look: string }> = {
  error: { name: "Failed", look: "text-destructive font-semibold" },
  "over cap": { name: "Over size cap", look: "text-warning font-semibold" },
  ok: { name: "Converted", look: "" },
  skipped: { name: "Skipped", look: "text-muted-foreground" },
};
const kb = (v: number | null) => (v === null ? "" : fileSize(v * 1024));
const COLUMNS = ["Photo", "File", "Status", "From", "To", "Size before", "Size after", "Quality", "Note"];
const NUMBERS = new Set(["Size before", "Size after", "Quality"]);

/** What the last batch made. */
export function BatchResults({ detail, work }: { detail: Schemas["JobDetail"]; work: Work }) {
  const { boot } = useApp();
  const id = detail.job.id;
  const batch = detail.batch!;
  const report = useBatchReport(work, id);
  const reveal = useMutation({
    mutationFn: () => ok<Schemas["Ok"]>(api.POST("/api/system/reveal", { body: { target: "batch", id } })),
  });
  const rows = [...batch.rows].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
  const failed = rows.filter((r) => r.status === "error").length;
  const stopped = detail.job.state === "cancelled";
  const files = (n: number) => `${n} ${n === 1 ? "file" : "files"}`;
  const problem = report.error ?? reveal.error;
  return (
    <section aria-label="Results" className="flex min-h-0 w-full flex-1 flex-col self-stretch">
      <div className="flex shrink-0 items-start gap-3 pb-3">
        <div className="min-w-0 flex-1 space-y-0.5">
          <h2 className="text-base font-semibold">
            {stopped ? `Stopped after ${files(batch.converted)}` : `${files(batch.converted)} created`}
          </h2>
          <p className="text-canvas-foreground tabular-nums">
            {batch.seconds} s, {fileSize(batch.bytes_out)} in total.
            {stopped && batch.not_started > 0 && ` ${batch.not_started} not started; press Convert to do the rest.`}
            {failed > 0 && ` ${failed} could not be converted.`}
          </p>
          <p className="text-canvas-foreground truncate" title={batch.folder}>
            Saved in {batch.folder}
            {batch.report && `. Report: ${batch.report}`}
          </p>
          {problem && (
            <p role="alert" className="text-destructive font-medium">
              {problem.message}
            </p>
          )}
        </div>
        {boot?.can_reveal && batch.converted > 0 && (
          <Button variant="outline" onClick={() => reveal.mutate()}>
            <FolderOpen /> Show in Finder
          </Button>
        )}
        <Button variant="outline" disabled={report.isPending} onClick={() => report.mutate()}>
          <FileSpreadsheet /> CSV report
        </Button>
      </div>
      <div tabIndex={0} role="region" aria-label="Files" className="bg-card min-h-0 flex-1 overflow-auto rounded-lg border">
        <table className="w-full border-collapse text-xs whitespace-nowrap">
          <thead className="bg-card sticky top-0">
            <tr>
              {COLUMNS.map((c) => (
                <th key={c} scope="col" className={`border-b px-3 py-2 font-semibold ${NUMBERS.has(c) ? "text-right" : "text-left"}`}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => {
              const status = STATUS[r.status];
              const cells = [
                r.source,
                r.output,
                <span key="s" className={status?.look}>{status?.name ?? r.status}</span>,
                r.source_dimensions,
                r.output_dimensions,
                kb(r.source_kb),
                kb(r.output_kb),
                r.quality ?? "",
                r.note,
              ];
              return (
                <tr key={i} className="border-b last:border-0">
                  {cells.map((cell, n) => (
                    <td key={n} className={`px-3 py-1.5 ${NUMBERS.has(COLUMNS[n]!) ? "text-right tabular-nums" : ""}`}>
                      {cell}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
