/** Crop geometry while a hand is on the frame. Everything is in pixels of the full-size photo.
 *  This only draws the preview: Python fits the box again when it is let go, and makes the real result. */
export type Box = [number, number, number, number];
export type Size = readonly [number, number];
export type Pad = readonly [number, number, number]; // top, side, bottom
export type Handle = "nw" | "n" | "ne" | "e" | "se" | "s" | "sw" | "w";

export const MIN = 28; // smallest frame, in screen pixels
export const SNAP = 6; // how near a line pulls, in screen pixels
export const ZOOM = 0.96; // one zoom step, as in Python

/** Where the crop may go: the photo plus what the settings allow beyond it. pad = top, side, bottom. */
export function areaOf([w, h]: Size, [top, side, bottom]: Pad): Box {
  return [-side, -top, w + side, h + bottom];
}

export function clampBox([x0, y0, x1, y1]: Box, area: Box): Box {
  const w = x1 - x0;
  const h = y1 - y0;
  const x = Math.min(Math.max(area[0], x0), area[2] - w);
  const y = Math.min(Math.max(area[1], y0), area[3] - h);
  return [x, y, x + w, y + h];
}

export const move = ([x0, y0, x1, y1]: Box, dx: number, dy: number, area: Box): Box =>
  clampBox([x0 + dx, y0 + dy, x1 + dx, y1 + dy], area);

/** Pulls a moved box to the photo's centre lines and edges. Returns the lines it holds on to. */
export function snap(box: Box, [w, h]: Size, area: Box, near: number) {
  const pull = (a: number, b: number, size: number) => {
    const pairs: [number, number][] = [[(a + b) / 2, size / 2], [a, 0], [b, size]];
    const hit = pairs.find(([at, line]) => Math.abs(at - line) < near);
    return hit ? { by: hit[1] - hit[0], line: hit[1] } : { by: 0, line: null };
  };
  const x = pull(box[0], box[2], w);
  const y = pull(box[1], box[3], h);
  return { box: move(box, x.by, y.by, area), x: x.line, y: y.line };
}

/** Resizes in the crop's shape. A corner pins the opposite corner; an edge pins the middle of the opposite edge. */
export function resize(handle: Handle, [x0, y0, x1, y1]: Box, px: number, py: number, area: Box, ratio: number, min: number): Box {
  const between = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high);
  const east = handle.includes("e");
  const south = handle.includes("s");
  const ax = east ? x0 : x1;
  const ay = south ? y0 : y1;
  const roomX = east ? area[2] - ax : ax - area[0];
  const roomY = south ? area[3] - ay : ay - area[1];
  const dx = east ? px - ax : ax - px;
  const dy = south ? py - ay : ay - py;
  if (handle.length === 2) {
    const w = between(Math.max(dx, dy * ratio), min, Math.min(roomX, roomY * ratio));
    const h = w / ratio;
    return [east ? ax : ax - w, south ? ay : ay - h, east ? ax + w : ax, south ? ay + h : ay];
  }
  const cx = (x0 + x1) / 2;
  const cy = (y0 + y1) / 2;
  if (handle === "e" || handle === "w") {
    const w = between(dx, min, Math.min(roomX, 2 * Math.min(cy - area[1], area[3] - cy) * ratio));
    return [east ? ax : ax - w, cy - w / ratio / 2, east ? ax + w : ax, cy + w / ratio / 2];
  }
  const h = between(dy, min / ratio, Math.min(roomY, (2 * Math.min(cx - area[0], area[2] - cx)) / ratio));
  return [cx - (h * ratio) / 2, south ? ay : ay - h, cx + (h * ratio) / 2, south ? ay + h : ay];
}

/** Zooms around a point, which stays where it is on screen as far as the edges allow. */
export function zoom(box: Box, factor: number, ox: number, oy: number, area: Box, ratio: number, min: number): Box {
  const old = box[2] - box[0];
  const most = Math.min(area[2] - area[0], (area[3] - area[1]) * ratio);
  const w = Math.min(Math.max(old * factor, min), most);
  const x0 = ox - ((ox - box[0]) * w) / old;
  const y0 = oy - ((oy - box[1]) * w) / old;
  return clampBox([x0, y0, x0 + w, y0 + w / ratio], area);
}
