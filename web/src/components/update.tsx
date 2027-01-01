"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { api, ok, type Schemas } from "@/lib/api";
import { jobKey, updateKey, useApp } from "@/lib/app-context";

type Update = Schemas["UpdateView"];
type Job = Schemas["JobView"];
const megabytes = (bytes: number) => `${(bytes / 1e6).toFixed(1)} MB`;

/** What is known about new versions, and the installation that is running or was the last one. */
export function useUpdate() {
  const { connection } = useApp();
  const { data: update } = useQuery({
    queryKey: updateKey,
    enabled: connection === "open",
    queryFn: () => ok<Update>(api.GET("/api/update")),
  });
  const id = update?.job ?? undefined;
  const { data: job } = useQuery({
    queryKey: jobKey(id),
    enabled: !!id,
    queryFn: async () => (await ok<Schemas["JobDetail"]>(api.GET("/api/jobs/{job_id}", { params: { path: { job_id: id! } } }))).job,
  });
  const active = job && ["queued", "running", "cancelling"].includes(job.state) ? job : undefined;
  return { update, job: active, ended: active ? undefined : job };
}

function Progress({ job }: { job: Job }) {
  const share = job.total ? job.done / job.total : undefined;
  return (
    <div className="space-y-2">
      <p role="status" className="font-medium">
        {job.message || "Starting"}
      </p>
      <div
        role="progressbar"
        aria-label="Updating"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={share === undefined ? undefined : Math.round(share * 100)}
        className="bg-muted h-1.5 overflow-hidden rounded-full"
      >
        <div
          className={share === undefined ? "bg-primary h-full w-full animate-pulse rounded-full" : "bg-primary h-full rounded-full"}
          style={share === undefined ? undefined : { width: `${share * 100}%` }}
        />
      </div>
      <p className="text-muted-foreground">You can close this and keep working.</p>
    </div>
  );
}

const Notes = ({ notes }: { notes: Schemas["Notes"][] }) => (
  <div tabIndex={0} role="region" aria-label="What's new" className="max-h-64 space-y-3 overflow-auto rounded-md border p-3">
    {notes.map((n) => (
      <section key={n.title}>
        <h3 className="font-semibold">{n.title}</h3>
        <ul className="list-disc space-y-1 pl-5">
          {n.items.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      </section>
    ))}
  </div>
);

type DialogProps = { open: boolean; look: boolean; onOpenChange: (open: boolean) => void };

/** look: ask GitHub again when it opens (from the menu), not only when nothing is known yet. */
export function UpdateDialog({ open, look: again, onOpenChange }: DialogProps) {
  const { boot, close } = useApp();
  const client = useQueryClient();
  const { update, job, ended } = useUpdate();
  const check = useMutation({
    mutationFn: () => ok<Update>(api.POST("/api/update/check")),
    onSuccess: (u) => client.setQueryData(updateKey, u),
  });
  const install = useMutation({
    mutationFn: () => ok<Job>(api.POST("/api/update/install")),
    onSuccess: (j) => client.setQueryData<Update>(updateKey, (u) => u && { ...u, job: j.id }),
  });
  const cancel = useMutation({
    mutationFn: (id: string) => ok<Job>(api.DELETE("/api/jobs/{job_id}", { params: { path: { job_id: id } } })),
  });
  const restart = useMutation({ mutationFn: () => ok<Schemas["Ok"]>(api.POST("/api/update/restart")), onSuccess: close });

  const { mutate: look } = check;
  const asked = useRef(false);
  const unknown = !!update?.can_install && !job && !update.ready && (again || !update.available);
  useEffect(() => {
    if (open && unknown && !asked.current) look();
    asked.current = open && (asked.current || unknown);
  }, [open, unknown, look]);

  if (!update || !boot) return null;
  const { available, ready } = update;
  const problem =
    check.error?.message ?? install.error?.message ?? restart.error?.message ?? (ended?.state === "failed" ? ended.error : null) ?? update.error;
  const title = job ? "Updating" : ready ? `Version ${ready} is ready` : available ? `Version ${available.version} is available` : "Updates";
  const about = !update.can_install
    ? update.how
    : job
      ? `The app keeps working while version ${available?.version ?? ""} is prepared.`
      : ready
        ? "It is used the next time you open the app. If you restart now, photos on the Upload page are cleared. Saved crops, settings and history stay."
        : available
          ? `You have version ${boot.version}. The download is ${megabytes(available.size)}. Photos, saved crops, settings and history stay as they are.`
          : check.isPending
            ? "Asking GitHub for the newest version."
            : update.checked && !problem
              ? `You have the newest version, ${boot.version}.`
              : `You have version ${boot.version}.`;
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) [check, install, restart].forEach((m) => m.reset());
        onOpenChange(o);
      }}
    >
      <DialogContent className="max-w-lg">
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription>{about}</DialogDescription>
        {problem && !job && (
          <p role="alert" className="text-destructive font-medium">
            {problem}
          </p>
        )}
        {update.failed && !ready && !job && (
          <p className="text-warning font-medium">Version {update.failed} could not start on this Mac, so the last version was put back.</p>
        )}
        {job ? <Progress job={job} /> : available && !ready && <Notes notes={available.notes} />}
        {update.can_install && (
          <div className="flex justify-end gap-2">
            {job ? (
              <Button variant="outline" disabled={cancel.isPending || job.state === "cancelling"} onClick={() => cancel.mutate(job.id)}>
                Cancel
              </Button>
            ) : ready ? (
              <>
                <Button variant="outline" onClick={() => onOpenChange(false)}>
                  Later
                </Button>
                {update.can_restart && (
                  <Button disabled={restart.isPending} onClick={() => restart.mutate()}>
                    Restart now
                  </Button>
                )}
              </>
            ) : available ? (
              <>
                <Button variant="outline" onClick={() => onOpenChange(false)}>
                  Later
                </Button>
                <Button disabled={install.isPending} onClick={() => install.mutate()}>
                  Update
                </Button>
              </>
            ) : (
              <Button variant="outline" disabled={check.isPending} onClick={() => check.mutate()}>
                {check.isPending ? "Checking" : "Check again"}
              </Button>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
