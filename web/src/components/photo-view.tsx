"use client";

import { Loader } from "lucide-react";
import { useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import type { Editor, Rendered } from "@/lib/api";
import type { Work } from "@/lib/app-context";
import { areaOf, type Box, type Size } from "@/lib/crop";
import { useCropChange } from "@/lib/use-photos";
import { CropPhoto } from "./crop-view";
import { SwapImage } from "./swap-image";

/** Fits a picture of any shape in the space there is, whole and with an even edge. */
function Stage({
  title,
  size,
  aside,
  busy,
  children,
}: {
  title: string;
  size: Size;
  aside?: React.ReactNode;
  busy?: string;
  children: React.ReactNode;
}) {
  const ratio = size[0] / size[1];
  return (
    <figure className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
      <figcaption className="text-canvas-foreground flex h-7 shrink-0 items-center gap-3 text-xs font-semibold">
        {title}
        {aside}
        {busy && (
          <span role="status" className="animate-in fade-in fill-mode-both flex items-center gap-1.5 font-normal delay-500 duration-200">
            <Loader aria-hidden className="size-3.5 animate-spin" /> {busy}
          </span>
        )}
      </figcaption>
      <div className="@container-size grid min-h-0 flex-1 place-items-center">
        <div
          data-testid={`stage-${title.toLowerCase()}`}
          className="relative shadow-sm"
          style={{ width: `min(100cqw, calc(100cqh * ${ratio}))`, height: `min(100cqh, calc(100cqw / ${ratio}))` }}
        >
          {children}
        </div>
      </div>
    </figure>
  );
}

const Waiting = () => (
  <div role="status" className="grid min-h-0 flex-1 place-items-center">
    <Loader aria-label="Working" className="text-canvas-foreground size-6 animate-spin" />
  </div>
);

/** What the crop will hold, cut from the photo by the browser. Only shown until Python's file is here. */
function Preview({ editor, box, fill }: { editor: Editor; box: Box; fill?: string }) {
  const [w, h] = [box[2] - box[0], box[3] - box[1]];
  const share = (v: number, of: number) => `${(v / of) * 100}%`;
  return (
    <div data-testid="live-preview" className="absolute inset-0 overflow-hidden" style={{ backgroundColor: fill }}>
      <img
        src={editor.photo_url}
        alt=""
        className="absolute max-w-none"
        style={{ width: share(editor.size[0], w), height: share(editor.size[1], h), left: share(-box[0], w), top: share(-box[1], h) }}
      />
    </div>
  );
}

/** The photo with its crop next to the real result. While a hand is on the crop, the result follows in the browser. */
export function PhotoView({
  id,
  work,
  editor,
  rendered,
  showCrop,
  showResult,
}: {
  id: string;
  work: Work;
  editor: Editor | undefined;
  rendered: UseQueryResult<Rendered>;
  showCrop: boolean;
  showResult: boolean;
}) {
  const [live, setLive] = useState<Box | null>(null);
  const [loaded, setLoaded] = useState("");
  const [compare, setCompare] = useState<"after" | "before">("after");
  const { change, busy } = useCropChange();
  const result = rendered.data;
  const box = live ?? editor?.box;

  const { settings } = work;
  const replaced = settings.shape === "profile" && settings.replace_background && settings.background_consent;
  const beyond = !!box && !!editor && (box[0] < 0 || box[1] < 0 || box[2] > editor.size[0] || box[3] > editor.size[1]);
  const fill = editor?.fill ?? undefined;
  // the browser can't show what the AI makes, so then the last real result stays until the new one is here
  const drawable = !!editor && !replaced && (!beyond || !!fill);
  const settled = !live && !busy && !rendered.isFetching && loaded === result?.image_url;
  const effect = !!editor?.ratio && (!!editor.fill || editor.pad.some(Boolean));
  const before = effect && compare === "before" && settled ? result?.before_url : null;
  const preview = drawable && box && !settled;
  const cut: Size | undefined = box && [box[2] - box[0], box[3] - box[1]];
  const size = preview ? cut : (result?.size ?? (result && cut)); // Batch previews have the crop's shape

  const done = (next: Box) => {
    setLive(next);
    change.mutate({ id, work, box: next }, { onSettled: () => setLive((now) => (now === next ? null : now)) });
  };

  return (
    <div className="flex min-h-0 flex-1 gap-6 px-5 pt-2 pb-5">
      {showCrop &&
        (editor && box ? (
          <Stage title="Original" size={extent(editor)}>
            <CropPhoto editor={editor} box={box} onLive={setLive} onDone={done} />
          </Stage>
        ) : (
          <Waiting />
        ))}
      {showResult &&
        (size ? (
          <Stage
            title="Result"
            size={size}
            busy={!live && (busy || rendered.isFetching) ? (replaced || (beyond && !fill) ? "Running AI on this computer" : work.page === "batch" ? "Updating" : "Making the file") : undefined}
            aside={
              effect && (
                <ToggleGroup
                  type="single"
                  aria-label="Compare"
                  variant="outline"
                  size="sm"
                  spacing={0}
                  value={compare}
                  onValueChange={(v) => v && setCompare(v as typeof compare)}
                >
                  <ToggleGroupItem value="after">After</ToggleGroupItem>
                  <ToggleGroupItem value="before">Before</ToggleGroupItem>
                </ToggleGroup>
              )
            }
          >
            {result?.image_url && (
              <SwapImage
                src={before ?? result.image_url}
                alt={before ? "The same crop before the background was changed" : `Result of ${result.source}`}
                busy={!settled}
                onShown={(url) => url === result.image_url && setLoaded(url)}
              />
            )}
            {preview && <Preview editor={editor} box={box} fill={fill} />}
          </Stage>
        ) : (
          <Waiting />
        ))}
      {change.error && (
        <p role="alert" className="bg-card text-destructive absolute top-14 left-1/2 z-10 -translate-x-1/2 rounded-md border px-3 py-2 font-medium">
          {change.error.message}
        </p>
      )}
    </div>
  );
}

function extent(editor: Editor): Size {
  const [x0, y0, x1, y1] = areaOf(editor.size, editor.pad);
  return [x1 - x0, y1 - y0];
}
