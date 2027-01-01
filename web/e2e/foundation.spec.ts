import { expect } from "@playwright/test";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { accessible, add, choose, photo, test } from "./helpers";

test("warns when the file lost colour, and not otherwise", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" }); // contrast is measured on finished colours, not mid-fade
  await add(page, "Colours.png");
  await expect(page.getByText("colours-full.webp")).toBeVisible();
  await expect(page.getByText(/Compared with the original/i)).toHaveCount(0);
  await choose(page, "Format", /GIF/);
  await expect(page.getByText(/compared with the original, some colours shift/i)).toBeVisible();
  await accessible(page);
  await choose(page, "Format", /PNG/);
  await expect(page.getByText("colours-full.png")).toBeVisible();
  await expect(page.getByText(/compared with the original/i)).toHaveCount(0);
});

test("upload, crop, apply and download", async ({ page }) => {
  await expect(page).toHaveURL("/"); // the key is out of the address
  await add(page, "Portrait 1.jpg", "Portrait 2.jpg", "Portrait 3.jpg");
  await expect(page.getByText("1 of 3")).toBeVisible();
  await expect(page.getByText("portrait-1-full.webp")).toBeVisible();
  await expect(page.locator("section img")).toHaveCount(3);

  await choose(page, "Shape", /Profile/);
  await expect(page.getByText(/^Crops to 2:3/)).toBeVisible();
  await expect(page.getByTestId("crop-frame")).toHaveCount(0); // waits for Apply
  await page.getByRole("button", { name: "Apply changes" }).click();
  await expect(page.getByRole("button", { name: "Settings applied" })).toBeVisible();
  await expect(page.getByTestId("crop-frame")).toBeVisible();
  await expect(page.getByText("portrait-1-profile.webp")).toBeVisible();

  // the result has the shape of the output: no bars around it
  const result = (await page.getByTestId("stage-result").boundingBox())!;
  expect(result.width / result.height).toBeCloseTo(2 / 3, 3);
  const picture = (await page.getByRole("img", { name: /^Result of/ }).boundingBox())!;
  for (const side of ["x", "y", "width", "height"] as const) expect(picture[side]).toBeCloseTo(result[side], 0);

  const src = await page.getByRole("img", { name: /^Result of/ }).getAttribute("src");
  await page.getByRole("button", { name: "Zoom in (show less)" }).click();
  await expect(page.getByText("Manual")).toBeVisible();
  await expect(page.getByRole("img", { name: /^Result of/ })).toHaveCount(1);
  await expect(page.getByRole("img", { name: /^Result of/ })).not.toHaveAttribute("src", src!);
  await expect(page.getByRole("button", { name: /Portrait 1\.jpg/ })).toContainText("Adjusted");

  const link = page.getByRole("link", { name: "Download" });
  const waiting = page.waitForEvent("download");
  await link.click();
  const download = await waiting;
  expect(download.suggestedFilename()).toBe("portrait-1-profile.webp");
  const shown = await page.request.get((await page.getByRole("img", { name: /^Result of/ }).getAttribute("src"))!);
  expect(readFileSync(await download.path()).equals(await shown.body())).toBe(true);

  await page.getByRole("button", { name: "Reset crop" }).click();
  await expect(page.getByText("Auto", { exact: true })).toBeVisible();
});

test("format counts at once and keeps other changes waiting", async ({ page }) => {
  await add(page, "Portrait 1.jpg");
  await page.getByRole("switch", { name: "Keep EXIF metadata" }).click();
  await choose(page, "Format", /PNG/);
  await expect(page.getByText("portrait-1-full.png")).toBeVisible();
  await expect(page.getByRole("button", { name: "Apply changes" })).toBeVisible();
  await expect(page.getByText("Not used", { exact: true })).toBeVisible();
});

test("a wrong prefix is explained and not applied", async ({ page, problems }) => {
  await page.getByRole("button", { name: "File names" }).click();
  await page.getByLabel("Prefix (optional)").fill("../up");
  await expect(page.getByRole("alert").filter({ hasText: "prefix can't" })).toBeVisible();
  problems.length = 0; // the refused check itself
});

test("photo switching by button, thumbnail and keyboard; damaged photo", async ({ page }) => {
  await add(page, "Portrait 1.jpg", "Portrait 2.jpg", "broken.jpg");
  await page.getByRole("button", { name: "Next photo" }).click();
  await expect(page.getByRole("heading", { name: "Portrait 2.jpg" })).toBeVisible();
  const last = page.getByRole("button", { name: /broken\.jpg/ });
  await last.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "This photo can't be shown" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Next photo" })).toBeDisabled();
});

test("theme is remembered and never flashes", async ({ page }) => {
  await page.getByRole("button", { name: "Use dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect
    .poll(async () => (await (await page.request.get("/")).text()).includes('data-theme="dark"'))
    .toBe(true); // the page itself arrives dark
  await page.reload();
  await expect(page.getByRole("button", { name: "Use light mode" })).toBeVisible();
});

test.describe("accessibility", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } }); // measures finished colours, not fades
  for (const theme of ["light", "dark"] as const)
    test(theme, async ({ page }) => {
      if (theme === "dark") await page.getByRole("button", { name: "Use dark mode" }).click();
      await accessible(page);
      await add(page, "Portrait 1.jpg", "Portrait 2.jpg");
      await choose(page, "Shape", /Square/);
      await accessible(page);
      await page.getByRole("button", { name: "Apply changes" }).click();
      await expect(page.getByText("portrait-1-square.webp")).toBeVisible();
      await accessible(page);
    });
});

test("fits a 1024 px window", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 700 });
  await add(page, "Portrait 1.jpg");
  await expect(page.getByRole("link", { name: "Download" })).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(1024);
});

test("Batch page opens; without a key the app says what to do", async ({ page, browser, baseURL }) => {
  await page.getByRole("link", { name: "Batch" }).click();
  await expect(page.getByRole("heading", { name: "Batch", exact: true })).toBeAttached();
  const other = await (await browser.newContext()).newPage();
  await other.goto(baseURL!);
  await expect(other.getByRole("heading", { name: "This page has no key to the app" })).toBeVisible();
});

test("storage and history: only a full hold empties the folders", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const dir = readFileSync(photo("photos-dir.txt"), "utf8");
  for (const f of ["Input", "Output"]) writeFileSync(join(dir, f, "test.txt"), "x");
  await page.getByRole("button", { name: "App menu" }).click();
  await page.getByRole("menuitem", { name: "Storage and history..." }).click();
  const dialog = page.getByRole("dialog", { name: "Storage and history" });
  const hold = dialog.getByRole("button", { name: "Hold to empty Input and Output" });
  await expect(hold).toBeEnabled();
  await accessible(page);
  await hold.click({ delay: 400 }); // let go too early
  await hold.focus();
  await page.keyboard.press("Enter");
  await page.waitForTimeout(1700);
  expect(existsSync(join(dir, "Input", "test.txt"))).toBe(true);
  await page.keyboard.down("Space");
  await expect(dialog.getByText(/^Moved \d+ items to the Trash/)).toBeVisible();
  await page.keyboard.up("Space");
  expect(readdirSync(join(dir, "Input"))).toEqual([]);
  expect(readdirSync(join(dir, "Output"))).toEqual([]);
  const log = dialog.getByRole("button", { name: "Clear log" });
  if (await log.isEnabled()) await log.click();
  await expect(dialog.getByText("Nothing yet.")).toBeVisible();
  await expect(log).toBeDisabled();
});
