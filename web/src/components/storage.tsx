"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, FolderOpen, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { api, ok, type Schemas } from "@/lib/api";
import { useApp } from "@/lib/app-context";
import { cn } from "@/lib/utils";

const HOLD_MS = 1500;

/** Works only when held down, with the mouse, a finger, Space or Return, so one slip can't empty a folder. */
function HoldButton({ disabled, onHeld, children }: { disabled: boolean; onHeld: () => void; children: React.ReactNode }) {
  const [holding, setHolding] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const stop = () => {
    clearTimeout(timer.current);
    setHolding(false);
  };
  const start = () => {
    clearTimeout(timer.current);
    setHolding(true);
    timer.current = setTimeout(() => {
      setHolding(false);
      onHeld();
    }, HOLD_MS);
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  const key = (e: React.KeyboardEvent) => e.key === " " || e.key === "Enter";
  return (
    <Button
      type="button"
      variant="outline"
      disabled={disabled}
      className="border-destructive text-destructive relative w-full touch-none overflow-hidden select-none"
      onPointerDown={(e) => e.button === 0 && start()}
      onPointerUp={stop}
      onPointerLeave={stop}
      onPointerCancel={stop}
      onBlur={stop}
      onContextMenu={(e) => e.preventDefault()}
      onKeyDown={(e) => {
        if (!key(e)) return;
        e.preventDefault();
        if (!e.repeat) start();
      }}
      onKeyUp={(e) => key(e) && stop()}
    >
      <span
        aria-hidden
        className="bg-destructive/20 absolute inset-0 origin-left"
        style={{ transform: `scaleX(${holding ? 1 : 0})`, transition: holding ? `transform ${HOLD_MS}ms linear` : "none" }}
      />
      {children}
    </Button>
  );
}

const Part = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <section aria-label={title} className="space-y-2 border-t pt-4">
    <h3 className="font-semibold">{title}</h3>
    {children}
  </section>
);

/** Empties the Input and Output folders, and shows or clears the history and the timing log. */
export function StorageDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { boot } = useApp();
  const client = useQueryClient();
  const status = useQuery({
    queryKey: ["status"],
    enabled: open,
    staleTime: 0,
    queryFn: () => ok<Schemas["Status"]>(api.GET("/api/system/status")),
  });
  const again = () => client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "bootstrap" });
  const empty = useMutation({
    mutationFn: () =>
      ok<Schemas["Emptied"]>(api.POST("/api/system/empty-folders", { body: { confirm: "empty input and output" } })),
    onSettled: again,
  });
  const clearHistory = useMutation({ mutationFn: () => ok<Schemas["Ok"]>(api.DELETE("/api/history")), onSuccess: again });
  const clearTimings = useMutation({ mutationFn: () => ok<Schemas["Ok"]>(api.DELETE("/api/timings")), onSuccess: again });
  const reveal = useMutation({
    mutationFn: () => ok<Schemas["Ok"]>(api.POST("/api/system/reveal", { body: { target: "timings" } })),
  });
  const s = status.data;
  const files = s ? s.input_files + s.output_files : 0;
  const problem = status.error ?? empty.error ?? clearHistory.error ?? clearTimings.error ?? reveal.error;
  const docker = !!boot?.in_docker; // no Trash in there
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) empty.reset();
        onOpenChange(o);
      }}
    >
      <DialogContent className="max-w-lg">
        <DialogTitle>Storage and history</DialogTitle>
        <DialogDescription>What Mosaic Photo-Editor keeps on this computer.</DialogDescription>
        {problem && (
          <p role="alert" className="text-destructive font-medium">
            {problem.message}
          </p>
        )}
        <Part title="Input and Output folders">
          <p className="text-muted-foreground tabular-nums">
            {s ? `Input has ${s.input_files.toLocaleString("en-GB")} files, Output has ${s.output_files.toLocaleString("en-GB")}.` : "\u00a0"}{" "}
            {docker ? "Emptying deletes them for good." : "Emptying moves everything in both to the Trash."}
          </p>
          <HoldButton disabled={!files || empty.isPending} onHeld={() => empty.mutate()}>
            <Trash2 /> {empty.isPending ? "Emptying" : "Hold to empty Input and Output"}
          </HoldButton>
          <div role="status">
            {empty.data && (
              <p className={cn(empty.data.errors.length > 0 && "text-warning font-medium")}>
                {`${docker ? "Deleted" : "Moved"} ${empty.data.removed} ${empty.data.removed === 1 ? "item" : "items"}${docker ? "" : " to the Trash"}.`}
                {empty.data.errors.length > 0 && ` Not removed: ${empty.data.errors.slice(0, 3).join("; ")}`}
              </p>
            )}
          </div>
        </Part>
        <Part title="History">
          <div className="flex items-start gap-4">
            <p className="text-muted-foreground flex-1">
              {s && `${s.history_count.toLocaleString("en-GB")} processed files. `}
              Photos processed in the last {s?.history_days ?? 7} days are marked. Only names, sizes and dates are kept.
            </p>
            <Button variant="outline" disabled={!s?.history_count || clearHistory.isPending} onClick={() => clearHistory.mutate()}>
              Clear history
            </Button>
          </div>
        </Part>
        <Part title="Timing log">
          {s?.timings.length ? (
            <div tabIndex={0} role="region" aria-label="Timings" className="max-h-44 overflow-auto rounded-md border">
              <table className="w-full text-xs">
                <thead className="bg-popover sticky top-0">
                  <tr className="text-left [&>th]:border-b [&>th]:px-2.5 [&>th]:py-1.5">
                    <th scope="col">Step</th>
                    <th scope="col">Runs on</th>
                    <th scope="col" className="text-right">Times</th>
                    <th scope="col" className="text-right">Typical</th>
                    <th scope="col" className="text-right">Average</th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {s.timings.map((t) => (
                    <tr key={`${t.step} ${t.runtime}`} className="[&>td]:px-2.5 [&>td]:py-1">
                      <td>{t.step}</td>
                      <td>{t.runtime}</td>
                      <td className="text-right">{t.times}</td>
                      <td className="text-right">{t.median_s} s</td>
                      <td className="text-right">{t.average_s} s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-muted-foreground">Nothing yet. It notes how long each step takes on this computer.</p>
          )}
          <div className="flex gap-2">
            {s && s.timings.length > 0 && (
              <Button asChild variant="outline">
                <a href={s.timings_url} download>
                  <FileSpreadsheet /> CSV
                </a>
              </Button>
            )}
            {boot?.can_reveal && (
              <Button variant="outline" disabled={!s?.timings.length} onClick={() => reveal.mutate()}>
                <FolderOpen /> Show in Finder
              </Button>
            )}
            <Button variant="outline" disabled={!s?.timings.length || clearTimings.isPending} onClick={() => clearTimings.mutate()}>
              Clear log
            </Button>
          </div>
        </Part>
      </DialogContent>
    </Dialog>
  );
}
