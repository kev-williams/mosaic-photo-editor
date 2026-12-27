"use client";

import { ImagePlus, Loader } from "lucide-react";
import { useRef } from "react";
import { Button } from "@/components/ui/button";
import type { Bootstrap } from "@/lib/api";
import { Notice } from "./notice";

/** In the app window the Mac's own picker opens, which also takes folders. Elsewhere the browser's. */
export function useBrowse(boot: Bootstrap, onFiles: (files: File[]) => void, onNative: () => void) {
  const input = useRef<HTMLInputElement>(null);
  const field = (
    <input
      ref={input}
      type="file"
      multiple
      hidden
      data-testid="files"
      accept={boot.input_extensions.join(",")}
      onChange={(e) => {
        const files = [...(e.target.files ?? [])];
        e.target.value = "";
        if (files.length) onFiles(files);
      }}
    />
  );
  return { field, open: () => (boot.can_pick ? onNative() : input.current?.click()) };
}

export function EmptyWorkspace({ busy, onBrowse, error }: { busy: boolean; onBrowse: () => void; error?: string }) {
  return (
    <div className="border-canvas-foreground/50 m-6 grid flex-1 place-items-center rounded-xl border border-dashed">
      <Notice
        icon={busy ? <Loader className="animate-spin" /> : <ImagePlus />}
        title={busy ? "Reading your photos" : "Drop photos here"}
      >
        <p>JPG, PNG, HEIC, AVIF, WebP, TIFF, BMP or GIF. Your photos stay on this computer.</p>
        <Button onClick={onBrowse} disabled={busy} size="lg" className="px-4">
          Browse...
        </Button>
        {error && (
          <p role="alert" className="text-destructive font-medium">
            {error}
          </p>
        )}
      </Notice>
    </div>
  );
}
