import { describe, expect, it } from "vitest";
import { areaOf, clampBox, move, resize, snap, zoom, type Box, type Handle } from "./crop";

const PHOTO = [1000, 800] as const;
const AREA = areaOf(PHOTO, [0, 0, 0]);
const RATIO = 2 / 3;
const BOX: Box = [300, 200, 500, 500];
const HANDLES: Handle[] = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
const shape = (b: Box) => (b[2] - b[0]) / (b[3] - b[1]);
const inside = (b: Box, a: Box) => b[0] >= a[0] - 1e-6 && b[1] >= a[1] - 1e-6 && b[2] <= a[2] + 1e-6 && b[3] <= a[3] + 1e-6;

describe("crop frame", () => {
  it("keeps its shape, its minimum and its limits with every handle, wherever the pointer goes", () => {
    for (const area of [AREA, areaOf(PHOTO, [80, 50, 20])])
      for (const handle of HANDLES)
        for (let x = -300; x <= 1300; x += 160)
          for (let y = -300; y <= 1100; y += 140) {
            const b = resize(handle, BOX, x, y, area, RATIO, 28);
            expect(shape(b)).toBeCloseTo(RATIO, 6);
            expect(inside(b, area), `${handle} ${x},${y}`).toBe(true);
            expect(b[2] - b[0]).toBeGreaterThanOrEqual(28 - 1e-6);
          }
  });

  it("pins the opposite corner or edge", () => {
    expect(resize("se", BOX, 520, 0, AREA, RATIO, 28)).toEqual([300, 200, 520, 530]);
    expect(resize("nw", BOX, 280, 600, AREA, RATIO, 28)).toEqual([280, 170, 500, 500]);
    expect(resize("e", BOX, 520, 0, AREA, RATIO, 28)).toEqual([300, 185, 520, 515]);
    expect(resize("n", BOX, 0, 170, AREA, RATIO, 28)).toEqual([290, 170, 510, 500]);
  });

  it("moves up to the edge, and beyond the photo only where the settings allow it", () => {
    expect(move(BOX, 0, -999, AREA).map(Math.round)).toEqual([300, -0, 500, 300]);
    expect(move(BOX, 0, -999, areaOf(PHOTO, [80, 0, 0]))).toEqual([300, -80, 500, 220]);
  });

  it("snaps to centre and edges when near, and says which line holds", () => {
    expect(snap([403, 200, 603, 500], PHOTO, AREA, 6)).toEqual({ box: [400, 200, 600, 500], x: 500, y: null });
    expect(snap([300, 4, 500, 304], PHOTO, areaOf(PHOTO, [50, 50, 50]), 6)).toMatchObject({ y: 0, x: null });
    expect(snap(BOX, PHOTO, AREA, 6)).toMatchObject({ box: BOX, x: null, y: null });
  });

  it("zooms around the pointer and stops at the smallest and largest crop", () => {
    const b = zoom(BOX, 0.5, 300, 200, AREA, RATIO, 28);
    expect(b).toEqual([300, 200, 400, 350]);
    expect(zoom(BOX, 0.001, 400, 350, AREA, RATIO, 28)[2] - zoom(BOX, 0.001, 400, 350, AREA, RATIO, 28)[0]).toBeCloseTo(28);
    const all = zoom(BOX, 99, 400, 350, AREA, RATIO, 28);
    expect(all[3] - all[1]).toBeCloseTo(800);
    expect(clampBox(all, AREA)).toEqual(all);
  });
});
