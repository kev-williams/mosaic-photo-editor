"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Download, Eraser, HardDrive, Menu, Moon, Power, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";
import { api, ok, type Schemas } from "@/lib/api";
import { useApp } from "@/lib/app-context";
import { cn } from "@/lib/utils";
import { IconButton } from "./icon-button";
import { StorageDialog } from "./storage";
import { UpdateDialog, useUpdate } from "./update";

const PAGES = [
  { href: "/", name: "Upload" },
  { href: "/batch", name: "Batch" },
];

const AI = {
  idle: { text: "AI on standby", dot: "bg-input" },
  loading: { text: "AI models loading", dot: "bg-warning animate-pulse" },
  ready: { text: "AI ready", dot: "bg-success" },
  failed: { text: "AI could not load", dot: "bg-destructive" },
};

function AiStatus() {
  const { boot, ai } = useApp();
  if (!boot) return null;
  const { text, dot } = boot.ai_available ? AI[ai] : { text: "AI not installed", dot: "bg-input" };
  return (
    <p role="status" className="text-muted-foreground flex items-center gap-2 px-2">
      <span aria-hidden className={cn("size-2 rounded-full", dot)} />
      {text}
    </p>
  );
}

function ThemeButton() {
  const [dark, setDark] = useState(false);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- the server wrote the theme into the page
  useEffect(() => setDark(document.documentElement.dataset.theme === "dark"), []);
  const save = useMutation({
    mutationFn: (theme: "light" | "dark") => ok<Schemas["Ok"]>(api.PUT("/api/preferences", { body: { theme } })),
  });
  const toggle = () => {
    const theme = dark ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    setDark(!dark);
    save.mutate(theme);
  };
  return (
    <IconButton label={dark ? "Use light mode" : "Use dark mode"} onClick={toggle}>
      {dark ? <Sun /> : <Moon />}
    </IconButton>
  );
}

function AppMenu({ onUpdate }: { onUpdate: () => void }) {
  const { boot, close } = useApp();
  const client = useQueryClient();
  const [storage, setStorage] = useState(false);
  const clear = useMutation({
    mutationFn: () => ok<Schemas["Ok"]>(api.POST("/api/system/clear-cache")),
    onSuccess: () => client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "bootstrap" }),
  });
  const quit = useMutation({ mutationFn: () => ok<Schemas["Ok"]>(api.POST("/api/system/quit")), onSuccess: close });
  return (
    <>
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="App menu">
          <Menu />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel>
          {boot ? `Mosaic Photo-Editor ${boot.version}` : "Mosaic Photo-Editor"}
        </DropdownMenuLabel>
        <DropdownMenuItem onSelect={() => clear.mutate()}>
          <Eraser /> Clear cache and unload AI
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => setStorage(true)}>
          <HardDrive /> Storage and history...
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={onUpdate}>
          <Download /> Check for updates...
        </DropdownMenuItem>
        {boot?.can_quit && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => quit.mutate()}>
              <Power /> Quit
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
    <StorageDialog open={storage} onOpenChange={setStorage} />
    </>
  );
}

/** Shown when there is something to do, and stays out of the way otherwise. */
function UpdateButton({ onOpen }: { onOpen: () => void }) {
  const { update, job } = useUpdate();
  if (!update || (!update.available && !update.ready)) return null;
  const text = job ? "Updating" : update.ready ? "Restart to update" : "Update available";
  return (
    <Button variant="outline" size="sm" className="mr-2" onClick={onOpen}>
      <Download /> {text}
    </Button>
  );
}

export function Header() {
  const path = usePathname();
  const { connection } = useApp();
  const [updating, setUpdating] = useState<"menu" | "button">();
  return (
    <header className="bg-card flex h-13 shrink-0 items-center gap-6 border-b px-4">
      <p className="flex items-center gap-2.5 text-[15px]">
        <img src="/icon.svg" alt="" className="size-7 rounded-md" />
        <span>
          <span className="text-primary font-bold">Mosaic</span> Photo-Editor
        </span>
      </p>
      <nav aria-label="Pages" className="flex h-full gap-1">
        {PAGES.map(({ href, name }) => {
          const here = path === href;
          return (
            <Link
              key={href}
              href={href}
              aria-current={here ? "page" : undefined}
              className={cn(
                "relative flex items-center px-3 font-medium -outline-offset-2",
                here ? "text-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {name}
              {here && <motion.span layoutId="page-mark" className="bg-primary absolute inset-x-3 bottom-0 h-0.5" />}
            </Link>
          );
        })}
      </nav>
      {connection !== "closed" && connection !== "no-token" && (
        <div className="ml-auto flex items-center gap-1">
          <UpdateButton onOpen={() => setUpdating("button")} />
          <AiStatus />
          <ThemeButton />
          <AppMenu onUpdate={() => setUpdating("menu")} />
          <UpdateDialog open={!!updating} look={updating === "menu"} onOpenChange={(o) => !o && setUpdating(undefined)} />
        </div>
      )}
    </header>
  );
}
