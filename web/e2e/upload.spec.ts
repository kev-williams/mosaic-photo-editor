import { expect, type Locator, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { accessible, add, apply, bytes, choose, photo, result, test } from "./helpers";

const frame = (page: Page) => page.getByTestId("crop-frame");
const at = async (l: Locator) => (await l.boundingBox())!;
const middle = (b: { x: number; y: number; width: number; height: number }) => [b.x + b.width / 2, b.y + b.height / 2] as const;
const settled = (page: Page) => expect(page.getByTestId("live-preview")).toHaveCount(0);

async function cropping(page: Page, shape = /Square/, ...files: string[]) {
  await add(page, ...(files.length ? files : ["Portrait 1.jpg"]));
  await choose(page, "Shape", shape);
  await apply(page);
  await expect(frame(page)).toBeVisible();
  await expect(result(page)).toBeVisible();
  await settled(page);
}

/** Colour of the shown result at a share of its width and height. */
const colorAt = (page: Page, x: number, y: number) =>
  result(page).evaluate(
    async (img: HTMLImageElement, [x, y]) => {
      await img.decode();
      const c = document.createElement("canvas");
      [c.width, c.height] = [img.naturalWidth, img.naturalHeight];
      const g = c.getContext("2d")!;
      g.drawImage(img, 0, 0);
      return [...g.getImageData(x! * (c.width - 1), y! * (c.height - 1), 1, 1).data.slice(0, 3)];
    },
    [x, y],
  );

test("dragging moves the crop, the result follows, and nothing jumps when it is let go", async ({ page }) => {
  await cropping(page);
  const before = await at(frame(page));
  const src = await result(page).getAttribute("src");
  const [x, y] = middle(before);
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x, y + 25);
  await page.mouse.move(x, y + 50);
  await expect(page.getByTestId("live-preview")).toBeVisible(); // while the hand is on it
  const held = await at(frame(page));
  expect(held.y - before.y).toBeCloseTo(50, 0);
  await page.mouse.up();
  await expect(page.getByText("Manual", { exact: true })).toBeVisible();
  await expect(result(page)).not.toHaveAttribute("src", src!);
  await settled(page);
  const after = await at(frame(page));
  for (const side of ["x", "y", "width", "height"] as const) expect(Math.abs(after[side] - held[side])).toBeLessThan(1.5);
});

test("handles keep the shape; Option stops snapping; Esc puts it back", async ({ page }) => {
  await cropping(page, /Landscape/);
  const start = await at(frame(page));
  await page.mouse.move(start.x + start.width - 2, start.y + start.height - 2);
  await page.mouse.down();
  await page.mouse.move(start.x + start.width - 90, start.y + start.height - 60, { steps: 4 });
  await page.mouse.up();
  await expect(page.getByText("Manual", { exact: true })).toBeVisible();
  const small = await at(frame(page));
  expect(small.width).toBeLessThan(start.width - 50);
  expect(small.width / small.height).toBeCloseTo(1.5, 1);
  await settled(page);

  // near the left edge it snaps; with Option it doesn't
  const photoLeft = (await at(page.getByRole("img", { name: /^Original of/ }))).x;
  const [x, y] = middle(small);
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 30, y);
  await page.mouse.move(x + 4, y);
  expect((await at(frame(page))).x).toBeCloseTo(photoLeft, 0);
  await page.keyboard.down("Alt");
  await page.mouse.move(x + 5, y);
  expect((await at(frame(page))).x - photoLeft).toBeGreaterThan(3);
  await page.keyboard.up("Alt");
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await expect.poll(async () => Math.abs((await at(frame(page))).x - small.x)).toBeLessThan(1);
});

test("keys, scroll and pinch change the crop; a quick switch keeps the change", async ({ page }) => {
  await cropping(page, /Square/, "Portrait 1.jpg", "Portrait 2.jpg");
  const area = page.getByRole("application", { name: "Crop frame" });
  const size = async () => (await at(frame(page))).width;
  const first = await size();
  await area.focus();
  await page.keyboard.press("+");
  await page.keyboard.press("+");
  await expect.poll(size).toBeLessThan(first * 0.95);
  await page.keyboard.press("Shift+ArrowDown");
  await expect(page.getByText("Manual", { exact: true })).toBeVisible();
  await settled(page);

  const smaller = await size();
  await area.dispatchEvent("wheel", { deltaY: 60, metaKey: true, clientX: 500, clientY: 400, bubbles: true, cancelable: true });
  await expect.poll(size).toBeGreaterThan(smaller);
  await settled(page);
  const again = await size();
  await area.evaluate((el) => {
    for (const [type, scale] of [["gesturestart", 1], ["gesturechange", 1.2]] as const)
      el.dispatchEvent(Object.assign(new Event(type, { bubbles: true, cancelable: true }), { scale, clientX: 500, clientY: 400 }));
  });
  await expect.poll(size).toBeLessThan(again * 0.9);
  await settled(page);

  await page.getByRole("button", { name: "Reset crop" }).click();
  await expect(page.getByText("Auto", { exact: true })).toBeVisible();
  await settled(page);
  await area.focus();
  await page.keyboard.press("+");
  await page.keyboard.press("PageDown"); // before the pause after a key is over
  await expect(page.getByRole("heading", { name: "Portrait 2.jpg" })).toBeVisible();
  await expect(page.getByText("Auto", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Portrait 1\.jpg/ })).toContainText("Adjusted");
  await page.keyboard.press("PageUp");
  await expect(page.getByText("Manual", { exact: true })).toBeVisible();
});

test("a crop made while the first result is still on its way ends in the right file", async ({ page }) => {
  await cropping(page);
  let held = 0;
  await page.route("**/render", async (route) => {
    if (held++ === 0) await new Promise((r) => setTimeout(r, 1500)); // the result for the automatic crop is slow
    await route.continue().catch(() => {}); // the page has given up on it
  });
  await choose(page, "Shape", /Landscape/);
  await apply(page);
  await expect(page.getByTestId("crop-size")).toHaveText("900 × 600 px");
  await page.getByRole("button", { name: "Zoom in (show less)" }).click();
  await expect(page.getByTestId("crop-size")).not.toHaveText("900 × 600 px");
  const size = (await page.getByTestId("crop-size").textContent())!;
  await expect(page.getByText(new RegExp(`landscape\\.webp\\s+${size} · `))).toBeVisible();
  await page.waitForTimeout(1500);
  await expect(page.getByText(new RegExp(`landscape\\.webp\\s+${size} · `))).toBeVisible();
});

test("a photo marked Check says why", async ({ page }) => {
  // the generated people have no real head, so the finding itself is put in here
  await page.route("**/render", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), attention: true, label: "Too little space above the head" } });
  });
  await cropping(page);
  await expect(page.getByRole("button", { name: /Portrait 1\.jpg/ })).toContainText("Check");
  await expect(page.getByRole("status").filter({ hasText: "Too little space above the head." })).toBeVisible();
});

test("several quick changes end in the last one", async ({ page }) => {
  await cropping(page);
  for (let i = 0; i < 6; i++) await page.getByRole("button", { name: "Zoom in (show less)" }).click();
  await expect(page.getByRole("toolbar", { name: "Crop" })).toHaveAttribute("aria-busy", "false");
  await settled(page);
  const shown = (await page.getByTestId("crop-size").textContent())!;
  await expect(page.getByTestId("crop-size")).toHaveText(shown);
  const [w] = shown.split(" ").map(Number);
  expect(w).toBeLessThan(900 * 0.96 ** 5);
  await expect(page.getByText(new RegExp(`${w} × ${w} px · `))).toBeVisible(); // the file is the crop on screen
});

test("custom size by ratio or by pixels, longest side and size cap", async ({ page }) => {
  await add(page, "Portrait 1.jpg");
  await page.getByLabel("Longest side (px)").fill("600");
  await apply(page);
  await expect(page.getByText(/450 × 600 px/)).toBeVisible();

  await choose(page, "Shape", /Custom/);
  await page.getByLabel("Ratio width").fill("1");
  await page.getByLabel("Ratio height").fill("2");
  await expect(page.getByText(/^Crops to 1:2/)).toBeVisible();
  await page.getByRole("radio", { name: "Exact size" }).click();
  await expect(page.getByLabel("Ratio width")).toHaveCount(0); // never both
  await page.getByLabel("Width (px)").fill("300");
  await page.getByLabel("Height (px)").fill("200");
  await page.getByLabel("Label for file names").fill("Card");
  await expect(page.getByText(/^Output is exactly 300 × 200 px/)).toBeVisible();
  await apply(page);
  await expect(page.getByText(/portrait-1-card\.webp\s+300 × 200 px · /)).toBeVisible();

  await page.getByLabel("Width (px)").fill("5");
  await expect(page.getByText("Use a whole number from 16 to 10000.")).toBeVisible();
  await page.getByLabel("Width (px)").fill("1200");
  await page.getByLabel("Height (px)").fill("1500");
  await page.getByLabel("Size cap (KB)").fill("5");
  await apply(page);
  await expect(page.getByText(/size cap lowered quality|could not reach 5 KB/i).first()).toBeVisible();
  await choose(page, "Format", /PNG/);
  await expect(page.getByLabel("Size cap (KB)")).toBeDisabled();
});

test("a typed colour counts on the first click of Apply, and fills the area beyond the photo", async ({ page }) => {
  await cropping(page, /Landscape/);
  await page.getByRole("button", { name: "Extend canvas" }).click();
  await page.getByRole("switch", { name: "Extend canvas" }).click();
  await page.getByRole("radio", { name: "Plain colour" }).click();
  await page.getByRole("slider", { name: "Most above" }).press("End");
  await page.getByLabel("Fill colour", { exact: true }).fill("#0a7");
  await page.getByRole("button", { name: "Apply changes" }).click(); // the field still has the focus
  await expect(page.getByRole("button", { name: "Settings applied" })).toBeVisible();
  const area = page.getByRole("application", { name: "Crop frame" });
  await expect(async () => {
    const photo = await at(page.getByRole("img", { name: /^Original of/ }));
    expect(photo.y).toBeGreaterThan((await at(area)).y + 50);
  }).toPass();
  const f = await at(frame(page));
  await page.mouse.move(...middle(f));
  await page.mouse.down();
  await page.mouse.move(middle(f)[0], 0, { steps: 5 });
  await expect(page.getByTestId("live-preview")).toBeVisible();
  await page.mouse.up();
  await settled(page);
  const [r, g, b] = await colorAt(page, 0.5, 0.02);
  expect(Math.abs(r! - 0) + Math.abs(g! - 170) + Math.abs(b! - 119)).toBeLessThan(12);
});

test("background: asks each time, No keeps it off, before and after", async ({ page }) => {
  await cropping(page, /Profile/);
  await expect(page.getByTestId("eye-line")).toBeVisible();
  await page.getByRole("button", { name: "Background" }).click();
  const toggle = page.getByRole("switch", { name: "Replace background (AI)" });
  await toggle.click();
  await page.getByRole("button", { name: "No", exact: true }).click();
  await expect(toggle).not.toBeChecked();
  await toggle.click();
  await page.getByRole("button", { name: "Yes, replace it" }).click();
  await expect(toggle).toBeChecked();
  await apply(page);
  await page.getByRole("radio", { name: "Before" }).click();
  await expect(page.getByRole("img", { name: /before the background was changed/ })).toBeVisible();
  await page.getByRole("radio", { name: "After" }).click();
  await expect(result(page)).toBeVisible();
  await toggle.click();
  await toggle.click();
  await expect(page.getByRole("heading", { name: "Replace the background?" })).toBeVisible();
});

test("eyedropper: from this photo, by keyboard, and from another image", async ({ page }) => {
  await cropping(page);
  await page.getByRole("button", { name: "Extend canvas" }).click();
  await page.getByRole("switch", { name: "Extend canvas" }).click();
  await page.getByRole("radio", { name: "Plain colour" }).click();
  const code = page.getByLabel("Fill colour", { exact: true });
  await page.getByRole("button", { name: "Eyedropper" }).click();
  const area = page.getByTestId("pick-area");
  await area.click({ position: { x: 8, y: 8 } }); // the grey backdrop
  await page.getByRole("button", { name: "Use colour" }).click();
  const grey = (await code.inputValue()).match(/[0-9A-F]{2}/g)!.map((v) => parseInt(v, 16));
  for (const v of grey) expect(Math.abs(v - 206)).toBeLessThan(16);

  await page.getByRole("button", { name: "Eyedropper" }).click();
  await page.getByTestId("pick-file").setInputFiles(photo("Colours.png"));
  await expect(page.getByRole("img", { name: "Colours.png" })).toBeVisible();
  await area.focus();
  await page.keyboard.press("Shift+ArrowLeft");
  await expect(page.getByRole("status").filter({ hasText: /^#/ })).toBeVisible();
  await page.getByRole("button", { name: "Use colour" }).click();
  await expect(code).toHaveValue(/^#[0-9A-F]{6}$/);
  await expect(page.getByText("1 of 1", { exact: true })).toBeVisible(); // it was not added to the page
  await page.getByRole("button", { name: "White" }).click();
  await expect(code).toHaveValue("#FFFFFF");
});

test("same names: one kept, or all; exact duplicates left out", async ({ page }) => {
  await add(page, "Portrait 1.jpg", "Portrait 1.jpg", { name: "Portrait 1.jpeg", mimeType: "image/jpeg", buffer: bytes("Portrait 2.jpg") });
  await expect(page.getByText(/Left out 1 exact duplicate: Portrait 1\.jpg/)).toBeVisible();
  await expect(page.getByText("1 of 1", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Choose which to keep" }).click();
  await page.getByRole("radio", { name: /Keep all/ }).check();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("1 of 2", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Next photo" }).click();
  await expect(page.getByText(/portrait-1(-2)?-full\.webp/)).toBeVisible();
  await expect(page.getByText("2 of 2 ready")).toBeVisible();
});

test("zip, report, save and removing", async ({ page }) => {
  await add(page, "Portrait 1.jpg", "Portrait 2.jpg", "Portrait 3.jpg");
  await expect(page.getByText("3 of 3 ready")).toBeVisible();
  let waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "All (.zip)" }).click();
  const zip = await waiting;
  expect(zip.suggestedFilename()).toBe("mosaic-photo-editor.zip");
  const data = readFileSync(await zip.path());
  for (const n of [1, 2, 3]) expect(data.includes(`full/portrait-${n}-full.webp`)).toBe(true);
  waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: "Report" }).click();
  const csv = readFileSync(await (await waiting).path(), "utf8");
  expect(csv.trim().split("\n")).toHaveLength(4);

  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText(/^Saved to .*portrait-1-full\.webp$/)).toBeVisible();

  await page.getByRole("button", { name: "Remove photos" }).click();
  await page.getByRole("menuitem", { name: "Remove this photo" }).click();
  await expect(page.getByRole("heading", { name: "Portrait 2.jpg" })).toBeVisible();
  await expect(page.getByText("1 of 2", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Remove photos" }).click();
  await page.getByRole("menuitem", { name: "Remove all 2 photos" }).click();
  await expect(page.getByRole("heading", { name: "Drop photos here" })).toBeVisible();
});

test("settings and crops are still there after a visit to Batch", async ({ page }) => {
  await cropping(page);
  await page.getByRole("link", { name: "Batch" }).click();
  await expect(page.getByRole("heading", { name: "Batch", exact: true })).toBeAttached();
  await page.getByRole("link", { name: "Upload" }).click();
  await expect(page.getByText("portrait-1-square.webp")).toBeVisible();
});

test.describe("accessibility", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } });
  for (const theme of ["light", "dark"] as const)
    test(`all settings and dialogs, ${theme}`, async ({ page }) => {
      if (theme === "dark") await page.getByRole("button", { name: "Use dark mode" }).click();
      await add(page, "Portrait 1.jpg", { name: "Portrait 1.jpeg", mimeType: "image/jpeg", buffer: bytes("Portrait 2.jpg") });
      await choose(page, "Shape", /Profile/);
      for (const name of ["File names", "Head and face", "Background", "Extend canvas"])
        await page.getByRole("button", { name, exact: true }).click();
      await page.getByRole("switch", { name: "Extend canvas" }).click();
      await page.getByRole("switch", { name: "Replace background (AI)" }).click();
      await accessible(page);
      await page.getByRole("button", { name: "Yes, replace it" }).click();
      await apply(page);
      await expect(result(page)).toBeVisible();
      await settled(page);
      await accessible(page);
      for (const name of ["Shortcuts", "Choose which to keep"]) {
        await page.getByRole("button", { name }).click();
        await expect(page.getByRole("dialog")).toBeVisible();
        await accessible(page);
        await page.keyboard.press("Escape");
      }
      await page.getByRole("button", { name: "Eyedropper" }).first().click();
      await expect(page.getByTestId("pick-area")).toBeVisible();
      await accessible(page);
    });
});
