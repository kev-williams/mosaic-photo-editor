import type { Box, Size } from "./crop";

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  return kb < 1024 ? `${kb.toFixed(1)} KB` : `${(kb / 1024).toFixed(1)} MB`;
}

export const pixels = (size: readonly number[] | null | undefined) =>
  size ? `${size[0]} × ${size[1]} px` : "";

/** A box in photo pixels as CSS percentages of the photo, or of a larger area around it. */
export function boxStyle([x0, y0, x1, y1]: Box, [w, h]: Size, [ax, ay]: readonly [number, number, ...number[]] = [0, 0]) {
  const share = (v: number, of: number) => `${(v / of) * 100}%`;
  return { left: share(x0 - ax, w), top: share(y0 - ay, h), width: share(x1 - x0, w), height: share(y1 - y0, h) };
}
