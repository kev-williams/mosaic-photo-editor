"use client";

import { MotionConfig } from "motion/react";
import { Loader, Power, Unplug } from "lucide-react";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppProvider, useApp } from "@/lib/app-context";
import { Header } from "./header";
import { Notice } from "./notice";

function Body({ children }: { children: React.ReactNode }) {
  const { boot, connection } = useApp();
  if (connection === "closed")
    return (
      <Notice icon={<Power />} title="Mosaic Photo-Editor is closed">
        You can close this window.
      </Notice>
    );
  if (connection === "no-token")
    return (
      <Notice alert icon={<Unplug />} title="This page has no key to the app">
        Open Mosaic Photo-Editor again from its icon.
      </Notice>
    );
  if (!boot)
    return connection === "lost" ? (
      <Notice alert icon={<Unplug />} title="The photo engine isn't answering">
        Quit Mosaic Photo-Editor and open it again.
      </Notice>
    ) : (
      <Notice icon={<Loader className="animate-spin" />} title="Starting" />
    );
  return children;
}

function Shell({ children }: { children: React.ReactNode }) {
  const { boot, connection } = useApp();
  const ready = boot && connection !== "closed" && connection !== "no-token";
  return (
    <div
      className="flex h-dvh min-w-[1024px] flex-col"
      // a photo dropped beside the drop area must not replace the app with that photo
      onDragOver={(e) => {
        if (e.defaultPrevented) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "none";
      }}
      onDrop={(e) => e.preventDefault()}
    >
      <Header />
      {ready && connection === "lost" && (
        <p role="alert" className="bg-accent text-accent-foreground border-b px-4 py-2">
          The photo engine stopped answering. Trying again. If this stays, quit the app and open it again.
        </p>
      )}
      {ready ? (
        <Body>{children}</Body>
      ) : (
        <main className="bg-canvas grid min-h-0 flex-1 place-items-center">
          <Body>{null}</Body>
        </main>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <AppProvider>
      <MotionConfig reducedMotion="user" transition={{ duration: 0.18, ease: "easeOut" }}>
        <TooltipProvider delayDuration={400}>
          <Shell>{children}</Shell>
        </TooltipProvider>
      </MotionConfig>
    </AppProvider>
  );
}
