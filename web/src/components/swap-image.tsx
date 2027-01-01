"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";

/** Shows the old picture until the new one has loaded, so an edit never blinks. */
export function SwapImage({
  src,
  alt,
  busy,
  onShown,
}: {
  src: string;
  alt: string;
  busy: boolean;
  onShown?: (src: string) => void;
}) {
  const [shown, setShown] = useState(src);
  return (
    <span className="absolute inset-0" aria-busy={busy || shown !== src}>
      {[...new Set([shown, src])].map((url) => (
        <img
          key={url}
          src={url}
          alt={url === src ? alt : ""}
          onLoad={() => {
            if (url !== src) return;
            setShown(url);
            onShown?.(url);
          }}
          className={cn("absolute inset-0 size-full object-contain", url !== shown && "opacity-0")}
        />
      ))}
    </span>
  );
}
