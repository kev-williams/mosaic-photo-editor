"use client";

import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Keyboard, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import type { Editor, Step } from "@/lib/api";
import { areaOf, MIN, move, resize, SNAP, snap, zoom, ZOOM, type Box, type Handle, type Size } from "@/lib/crop";
import { boxStyle } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Shortcuts } from "./shortcuts";
import { IconButton } from "./icon-button";

const CORNER = "size-5 border-white";
const EDGE = "bg-white";
const HANDLES: { id: Handle; hit: string; mark: string }[] = [
  { id: "n", hit: "inset-x-4 -top-3 h-6 cursor-ns-resize", mark: `${EDGE} top-3 left-1/2 h-1 w-7 -translate-1/2` },
  { id: "s", hit: "inset-x-4 -bottom-3 h-6 cursor-ns-resize", mark: `${EDGE} bottom-3 left-1/2 h-1 w-7 -translate-x-1/2 translate-y-1/2` },
  { id: "w", hit: "inset-y-4 -left-3 w-6 cursor-ew-resize", mark: `${EDGE} top-1/2 left-3 h-7 w-1 -translate-1/2` },
  { id: "e", hit: "inset-y-4 -right-3 w-6 cursor-ew-resize", mark: `${EDGE} top-1/2 right-3 h-7 w-1 translate-x-1/2 -translate-y-1/2` },
  { id: "nw", hit: "-top-3 -left-3 size-8 cursor-nwse-resize", mark: `${CORNER} top-2.5 left-2.5 border-t-3 border-l-3` },
  { id: "ne", hit: "-top-3 -right-3 size-8 cursor-nesw-resize", mark: `${CORNER} top-2.5 right-2.5 border-t-3 border-r-3` },
  { id: "sw", hit: "-bottom-3 -left-3 size-8 cursor-nesw-resize", mark: `${CORNER} bottom-2.5 left-2.5 border-b-3 border-l-3` },
  { id: "se", hit: "-right-3 -bottom-3 size-8 cursor-nwse-resize", mark: `${CORNER} right-2.5 bottom-2.5 border-r-3 border-b-3` },
];

const ARROWS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
const PAUSE = 250; // ms after the last key or scroll before the crop counts as finished

/** The photo with its crop frame: drag, eight handles, arrow keys, pinch and zoom keys. */
export function CropPhoto({
  editor,
  box,
  onLive,
  onDone,
}: {
  editor: Editor;
  box: Box;
  onLive: (box: Box) => void;
  onDone: (box: Box) => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const drag = useRef<{ mode: Handle | "move"; at: [number, number]; from: Box } | null>(null);
  const work = useRef<Box | null>(null); // the box under the hand, not yet sent
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const [lines, setLines] = useState<{ x: number | null; y: number | null }>({ x: null, y: null });
  const [busy, setBusy] = useState(false);

  const area = areaOf(editor.size, editor.pad);
  const wide: Size = [area[2] - area[0], area[3] - area[1]];
  const ratio = editor.ratio ? editor.ratio[0] / editor.ratio[1] : 1;
  const beyond = editor.pad.some(Boolean);

  const perPixel = () => wide[0] / root.current!.clientWidth;
  const point = (e: { clientX: number; clientY: number }): [number, number] => {
    const r = root.current!.getBoundingClientRect();
    const k = perPixel();
    return [area[0] + (e.clientX - r.left) * k, area[1] + (e.clientY - r.top) * k];
  };
  const show = (next: Box) => {
    work.current = next;
    setBusy(true);
    onLive(next);
  };
  const finish = () => {
    clearTimeout(timer.current);
    timer.current = undefined;
    setBusy(false);
    if (work.current) onDone(work.current);
    work.current = null;
  };
  const finishSoon = () => {
    clearTimeout(timer.current);
    timer.current = setTimeout(finish, PAUSE);
  };
  const zoomBy = (factor: number, at?: [number, number]) => {
    const b = work.current ?? box;
    const [x, y] = at ?? [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
    const inside = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high);
    show(zoom(b, factor, inside(x, b[0], b[2]), inside(y, b[1], b[3]), area, ratio, MIN * perPixel()));
    finishSoon();
  };

  // Scrolling must be stoppable, and Safari reports a pinch in events of its own: both need real listeners.
  const onWheel = useEffectEvent((e: WheelEvent) => {
    if (!(e.ctrlKey || e.metaKey || e.altKey) || drag.current) return; // plain scrolling still scrolls
    e.preventDefault();
    zoomBy(Math.exp(Math.max(-0.25, Math.min(0.25, e.deltaY * (e.ctrlKey ? 0.01 : 0.002)))), point(e));
  });
  const pinch = useRef(1);
  const onPinch = useEffectEvent((e: Event) => {
    const { scale, clientX, clientY } = e as Event & { scale: number; clientX: number; clientY: number };
    e.preventDefault();
    if (e.type === "gesturestart" || drag.current) pinch.current = scale || 1;
    else {
      zoomBy(pinch.current / scale, point({ clientX, clientY }));
      pinch.current = scale;
    }
  });
  const onLeave = useEffectEvent(finish);
  const cropping = !!editor.ratio;
  useEffect(() => {
    const el = root.current!;
    if (!cropping) return;
    const wheel = (e: WheelEvent) => onWheel(e);
    const gesture = (e: Event) => onPinch(e);
    el.addEventListener("wheel", wheel, { passive: false });
    el.addEventListener("gesturestart", gesture);
    el.addEventListener("gesturechange", gesture);
    return () => {
      el.removeEventListener("wheel", wheel);
      el.removeEventListener("gesturestart", gesture);
      el.removeEventListener("gesturechange", gesture);
      if (timer.current) onLeave(); // another photo was opened before the pause was over: keep the change
    };
  }, [cropping]);

  const down = (e: React.PointerEvent) => {
    if (e.button !== 0 || !cropping) return;
    const mode = (e.target as HTMLElement).dataset.handle as Handle | "move" | undefined;
    if (!mode) return;
    e.preventDefault();
    clearTimeout(timer.current);
    timer.current = undefined;
    root.current!.focus({ preventScroll: true });
    root.current!.setPointerCapture(e.pointerId);
    drag.current = { mode, at: point(e), from: work.current ?? box };
  };
  const onMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const [x, y] = point(e);
    if (d.mode !== "move") return show(resize(d.mode, d.from, x, y, area, ratio, MIN * perPixel()));
    const moved = move(d.from, x - d.at[0], y - d.at[1], area);
    const held = e.altKey ? { box: moved, x: null, y: null } : snap(moved, editor.size, area, SNAP * perPixel());
    setLines({ x: held.x, y: held.y });
    show(held.box);
  };
  const up = () => {
    if (!drag.current) return;
    const { from } = drag.current;
    drag.current = null;
    setLines({ x: null, y: null });
    if (work.current?.some((v, i) => Math.abs(v - (from[i] ?? v)) > 0.5 * perPixel())) return finish();
    if (work.current) onLive(from); // hardly moved: a click, not a change
    work.current = null;
    setBusy(false);
  };
  const key = (e: React.KeyboardEvent) => {
    if (!cropping || e.metaKey || e.ctrlKey) return;
    const arrow = ARROWS[e.key];
    if (e.key === "Escape" && drag.current) {
      work.current = null;
      onLive(drag.current.from);
      drag.current = null;
      setLines({ x: null, y: null });
      setBusy(false);
    } else if (arrow) {
      const by = (e.shiftKey ? 10 : 1) * perPixel();
      show(move(work.current ?? box, arrow[0] * by, arrow[1] * by, area));
      finishSoon();
    } else if ("+=".includes(e.key)) zoomBy(ZOOM);
    else if ("-_".includes(e.key)) zoomBy(1 / ZOOM);
    else return;
    e.preventDefault();
  };

  const frame = boxStyle(box, wide, area);
  const size = `${Math.round(box[2] - box[0])} × ${Math.round(box[3] - box[1])} px`;
  return (
    <div
      ref={root}
      data-testid="crop-area"
      {...(cropping && {
        role: "application",
        tabIndex: 0,
        "aria-label": "Crop frame",
        "aria-describedby": "crop-help",
      })}
      onPointerDown={down}
      onPointerMove={onMove}
      onPointerUp={up}
      onPointerCancel={up}
      onKeyDown={key}
      className="absolute inset-0 touch-none select-none"
    >
      <div className={cn("absolute inset-0 overflow-hidden", beyond && !editor.fill && "checkerboard")} style={{ backgroundColor: editor.fill ?? undefined }}>
        <img
          src={editor.photo_url}
          alt={`Original of ${editor.name}`}
          draggable={false}
          className={cn("pointer-events-none absolute max-w-none", beyond && "outline-1 -outline-offset-1 outline-white/70 outline-dashed")}
          style={boxStyle([0, 0, ...editor.size], wide, area)}
        />
        {cropping && <div className="absolute" style={{ ...frame, boxShadow: "0 0 0 100vmax var(--crop-shade)" }} />}
        {lines.x !== null && <span className="bg-primary absolute inset-y-0 w-px" style={{ left: `${((lines.x - area[0]) / wide[0]) * 100}%` }} />}
        {lines.y !== null && <span className="bg-primary absolute inset-x-0 h-px" style={{ top: `${((lines.y - area[1]) / wide[1]) * 100}%` }} />}
      </div>
      {cropping && (
        <span id="crop-help" className="sr-only">
          Arrow keys move the crop, plus and minus zoom. The buttons below do the same.
        </span>
      )}
      {cropping && (
        <div
          data-testid="crop-frame"
          data-handle="move"
          className={cn("absolute cursor-move border border-white", !busy && "transition-[left,top,width,height] duration-150")}
          style={frame}
        >
          {[1, 2].map((n) => (
            <span key={n} aria-hidden className="pointer-events-none">
              <span className="absolute inset-y-0 w-px bg-white/35" style={{ left: `${(n * 100) / 3}%` }} />
              <span className="absolute inset-x-0 h-px bg-white/35" style={{ top: `${(n * 100) / 3}%` }} />
            </span>
          ))}
          {editor.eye_line && (
            <span
              data-testid="eye-line"
              aria-hidden
              className="pointer-events-none absolute inset-x-0 border-t border-dashed border-white"
              style={{ top: `${editor.eye_line * 100}%` }}
            >
              <span className="absolute right-1 bottom-0.5 rounded-sm bg-black/65 px-1 text-xs text-white">Eyes</span>
            </span>
          )}
          <span
            data-testid="crop-size"
            className="pointer-events-none absolute bottom-2 left-1/2 -translate-x-1/2 rounded-sm bg-black/65 px-1.5 py-0.5 text-xs whitespace-nowrap text-white tabular-nums"
          >
            {size}
          </span>
          {HANDLES.map((h) => (
            <span key={h.id} aria-hidden data-handle={h.id} className={cn("absolute", h.hit)}>
              <span className={cn("pointer-events-none absolute", h.mark)} />
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

const STEPS: { action: Step; label: string; icon: React.ReactNode }[] = [
  { action: "more", label: "Move crop up", icon: <ArrowUp /> },
  { action: "less", label: "Move crop down", icon: <ArrowDown /> },
  { action: "left", label: "Move crop left", icon: <ArrowLeft /> },
  { action: "right", label: "Move crop right", icon: <ArrowRight /> },
  { action: "out", label: "Zoom out (show more)", icon: <ZoomOut /> },
  { action: "in", label: "Zoom in (show less)", icon: <ZoomIn /> },
];

export function CropTools({ editor, busy, onStep }: { editor: Editor; busy: boolean; onStep: (a: Step) => void }) {
  const [help, setHelp] = useState(false);
  if (!editor.ratio)
    return <p className="text-muted-foreground shrink-0">Shape is None: whole photo kept</p>;
  return (
    <div role="toolbar" aria-label="Crop" aria-busy={busy} className="flex items-center gap-0.5">
      {STEPS.map(({ action, label, icon }) => (
        <IconButton key={action} label={label} onClick={() => onStep(action)}>
          {icon}
        </IconButton>
      ))}
      <IconButton label="Reset crop" disabled={!editor.manual} onClick={() => onStep("reset")}>
        <RotateCcw />
      </IconButton>
      <IconButton label="Shortcuts" onClick={() => setHelp(true)}>
        <Keyboard />
      </IconButton>
      <span
        className={cn(
          "ml-2 rounded-sm px-2 py-0.5 text-xs font-semibold",
          editor.manual ? "bg-accent text-accent-foreground" : "bg-muted text-foreground",
        )}
      >
        {editor.manual ? "Manual" : "Auto"}
      </span>
      <Shortcuts open={help} onOpenChange={setHelp} />
    </div>
  );
}
