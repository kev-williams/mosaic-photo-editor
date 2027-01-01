"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { api, ok, type Editor, type Item, type Schemas } from "@/lib/api";
import { areaOf, type Box } from "@/lib/crop";

const KEYS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

/** Picks a colour from the open photo or from another image, such as a graphic template. */
export function Eyedropper({
  photoId,
  extensions,
  onPick,
  onClose,
}: {
  photoId: string | undefined;
  extensions: string[];
  onPick: (color: string) => void;
  onClose: () => void;
}) {
  const field = useRef<HTMLInputElement>(null);
  const [spot, setSpot] = useState<{ x: number; y: number } | null>(null);
  const reference = useMutation({
    mutationFn: (file: File) =>
      ok<Item>(
        api.POST("/api/color/reference", {
          body: { file: file as unknown as string },
          bodySerializer: () => {
            const form = new FormData();
            form.append("file", file, file.name);
            return form;
          },
        }),
      ),
    onSuccess: () => {
      setSpot(null);
      sample.reset();
    },
  });
  const id = reference.data?.id ?? photoId;
  const image = useQuery({
    queryKey: ["pick-from", id],
    enabled: !!id,
    queryFn: () => ok<Editor>(api.POST("/api/items/{item_id}/editor", { params: { path: { item_id: id! } } , body: {} as Schemas["PhotoContext"] })),
  });
  const sample = useMutation({
    scope: { id: "sample" },
    mutationFn: (at: { x: number; y: number }) =>
      ok<Schemas["Color"]>(api.POST("/api/color/sample", { body: { item_id: id!, ...at } })),
  });
  const pick = (x: number, y: number) => {
    const at = { x: Math.min(1, Math.max(0, x)), y: Math.min(1, Math.max(0, y)) };
    setSpot(at);
    sample.mutate(at);
  };
  const color = sample.data?.color;
  const box: Box = areaOf(image.data?.size ?? [3, 2], [0, 0, 0]);
  const problem = reference.error?.message ?? image.error?.message ?? sample.error?.message;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogTitle>Eyedropper</DialogTitle>
        <DialogDescription>
          {id ? "Click anywhere on the image to pick its colour." : "Add a photo first, or choose an image to pick from."}
          {id && <span id="pick-help"> With the keyboard, arrow keys move the marker; Shift moves it further.</span>}
        </DialogDescription>
        {image.data && (
          <div
            role="application"
            aria-label="Image to pick a colour from"
            aria-describedby="pick-help"
            tabIndex={0}
            data-testid="pick-area"
            className="relative mx-auto max-w-full cursor-crosshair"
            style={{ aspectRatio: `${box[2]} / ${box[3]}`, width: `min(100%, calc(55vh * ${box[2] / box[3]}))` }}
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              pick((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
            }}
            onKeyDown={(e) => {
              const by = KEYS[e.key];
              if (!by) return;
              e.preventDefault();
              const step = e.shiftKey ? 0.05 : 0.005;
              const from = spot ?? { x: 0.5, y: 0.5 };
              pick(from.x + by[0] * step, from.y + by[1] * step);
            }}
          >
            <img src={image.data.photo_url} alt={image.data.name} draggable={false} className="size-full" />
            {spot && (
              <span
                aria-hidden
                className="absolute size-4 -translate-1/2 rounded-full border-2 border-white outline-1 outline-black"
                style={{ left: `${spot.x * 100}%`, top: `${spot.y * 100}%` }}
              />
            )}
          </div>
        )}
        {problem && (
          <p role="alert" className="text-destructive font-medium">
            {problem}
          </p>
        )}
        <DialogFooter className="items-center">
          <input
            ref={field}
            type="file"
            hidden
            data-testid="pick-file"
            accept={extensions.join(",")}
            onChange={(e) => e.target.files?.[0] && reference.mutate(e.target.files[0])}
          />
          <Button variant="outline" className="mr-auto" onClick={() => field.current?.click()}>
            Use another image...
          </Button>
          <span role="status" className="flex items-center gap-2 tabular-nums">
            {color && (
              <>
                <span aria-hidden className="border-input size-6 rounded-sm border" style={{ background: color }} />
                {color}
              </>
            )}
          </span>
          <Button disabled={!color} onClick={() => color && onPick(color)}>
            Use colour
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
