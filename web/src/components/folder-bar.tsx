"use client";

import { ArrowRight, Check, ChevronDown, Folder, FolderOpen, RefreshCw } from "lucide-react";
import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import type { Schemas } from "@/lib/api";
import { useApp } from "@/lib/app-context";
import type { useFolders } from "@/lib/use-batch";
import { cn } from "@/lib/utils";
import { IconButton } from "./icon-button";

type Which = "origin" | "destination";
type Choice = { path: string | null; label: string; title: string };

function FolderMenu({ title, now, choices, onSet, onChoose, disabled }: {
  title: string;
  now: Choice;
  choices: Choice[];
  onSet: (path: string | null) => void;
  onChoose: () => void;
  disabled: boolean;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          disabled={disabled}
          title={now.title}
          aria-label={`${title}: ${now.label}`}
          className="h-11 min-w-0 flex-1 justify-start gap-2.5 px-3"
        >
          <Folder className="shrink-0" />
          <span className="min-w-0 flex-1 text-left">
            <span className="text-muted-foreground block text-xs font-normal">{title}</span>
            <span className="block truncate">{now.label}</span>
          </span>
          <ChevronDown className="shrink-0" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-(--radix-dropdown-menu-trigger-width) min-w-64">
        {choices.map((c) => (
          <DropdownMenuItem key={c.path ?? "default"} title={c.title} onSelect={() => onSet(c.path)}>
            <Check className={cn(c.path !== now.path && "invisible")} />
            <span className="truncate">{c.label}</span>
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={onChoose}>
          <FolderOpen /> Choose folder...
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Where photos come from and where converted files go. */
export function FolderBar({
  folders,
  set,
  pick,
  busy,
  onRefresh,
}: {
  folders: Schemas["Folders"];
  set: ReturnType<typeof useFolders>["set"];
  pick: ReturnType<typeof useFolders>["pick"];
  busy: boolean; // converting: the folders stay as they are
  onRefresh: () => void;
}) {
  const { boot, batch, setBatch } = useApp();
  const [typing, setTyping] = useState<Which | null>(null);
  const [path, setPath] = useState("");
  const id = useId();
  const choose = (which: Which) => {
    if (folders.can_pick) return pick.mutate(which);
    set.reset();
    setPath(which === "origin" ? folders.origin.path : folders.destination.path);
    setTyping(which);
  };
  const view = (f: Schemas["Folder"]): Choice => ({ path: f.path, label: f.label, title: f.path });
  const unique = (list: Choice[]) => [...new Map(list.map((c) => [c.path, c])).values()].slice(0, 5);
  const standard: Choice = {
    path: null,
    label: `${folders.default_destination.label} (default)`,
    title: folders.default_destination.path,
  };
  const target = folders.destination_is_default ? standard : view(folders.destination);
  const waiting = busy || pick.isPending || set.isPending;
  const error = !typing && (set.error ?? pick.error);
  return (
    <section aria-label="Folders" className="bg-card shrink-0 space-y-2 border-b px-4 py-3">
      <div className="flex items-center gap-2">
        <FolderMenu
          title="Origin folder"
          now={view(folders.origin)}
          choices={unique([view(folders.origin), ...folders.recent_origins.map(view)])}
          disabled={waiting}
          onSet={(p) => set.mutate({ which: "origin", path: p })}
          onChoose={() => choose("origin")}
        />
        <ArrowRight aria-hidden className="text-muted-foreground size-4 shrink-0" />
        <FolderMenu
          title="Destination folder"
          now={target}
          choices={unique([standard, target, ...folders.recent_destinations.map(view)])}
          disabled={waiting}
          onSet={(p) => set.mutate({ which: "destination", path: p })}
          onChoose={() => choose("destination")}
        />
        <IconButton label="Read the folder again" disabled={waiting} onClick={onRefresh}>
          <RefreshCw />
        </IconButton>
      </div>
      <div className="flex items-center gap-6">
        <Label className="font-normal">
          <Switch checked={batch.recursive} disabled={busy} onCheckedChange={(recursive) => setBatch({ recursive })} />
          Include subfolders
        </Label>
        <Label className="font-normal">
          <Switch checked={batch.report} disabled={busy} onCheckedChange={(report) => setBatch({ report })} />
          Also save a CSV report there
        </Label>
        {error && (
          <p role="alert" className="text-destructive min-w-0 truncate font-medium" title={error.message}>
            {error.message}
          </p>
        )}
      </div>
      <Dialog open={!!typing} onOpenChange={(open) => !open && setTyping(null)}>
        <DialogContent>
          <DialogTitle>{typing === "origin" ? "Origin folder" : "Destination folder"}</DialogTitle>
          <DialogDescription>
            {boot?.in_docker
              ? "Only folders shared with Docker can be used (see docker/env.example)."
              : "Type or paste the path of the folder."}
          </DialogDescription>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (typing && path.trim()) set.mutate({ which: typing, path: path.trim() }, { onSuccess: () => setTyping(null) });
            }}
          >
            <div className="space-y-1.5">
              <Label htmlFor={id}>Folder path</Label>
              <Input id={id} value={path} spellCheck={false} autoComplete="off" onChange={(e) => setPath(e.target.value)} />
              {set.error && (
                <p role="alert" className="text-destructive text-xs font-medium">
                  {set.error.message}
                </p>
              )}
            </div>
            <DialogFooter>
              <Button type="submit" disabled={!path.trim() || set.isPending}>
                Use folder
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </section>
  );
}
