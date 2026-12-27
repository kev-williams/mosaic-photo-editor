import { execFileSync } from "node:child_process";
import { expect, type Page } from "@playwright/test";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { TOKEN } from "../playwright.config";
import { accessible, apply, bytes, choose, photo, test } from "./helpers";

let root: string, shoot: string, out: string;

test.beforeEach(() => {
  root = mkdtempSync(join(tmpdir(), "mosaic-batch-"));
  shoot = join(root, "Shoot");
  out = join(root, "Converted");
  mkdirSync(join(shoot, "More"), { recursive: true });
  mkdirSync(out);
  for (const name of ["Portrait 1.jpg", "Portrait 2.jpg", "Portrait 3.jpg"]) writeFileSync(join(shoot, name), bytes(name));
  writeFileSync(join(shoot, "More", "Colours.png"), bytes("Colours.png"));
});
test.afterEach(() => rmSync(root, { recursive: true, force: true }));

/** Many different photos: the same picture with other bytes after its end. */
const many = (n: number) => {
  for (let i = 1; i <= n; i++)
    writeFileSync(join(shoot, `Shot ${String(i).padStart(3, "0")}.jpg`), Buffer.concat([bytes("Portrait 2.jpg"), Buffer.from(`${i}`)]));
};

async function open(page: Page, baseURL: string) {
  const headers = { "X-Mosaic-Token": TOKEN, Origin: baseURL };
  for (const [which, path] of [["origin", shoot], ["destination", out]])
    expect((await page.request.post("/api/folders/set", { headers, data: { which, path } })).ok()).toBe(true);
  await page.getByRole("link", { name: "Batch" }).click();
  await expect(tiles(page).first()).toBeVisible();
}
const tiles = (page: Page) => page.getByRole("region", { name: "Previews" }).getByRole("listitem");
const convert = (page: Page) => page.getByRole("button", { name: /^Convert/ });
const files = (shape = "profile") => (existsSync(join(out, shape)) ? readdirSync(join(out, shape)).sort() : []);
const originals = () => readdirSync(shoot).sort();

test("a batch run: previews, convert with progress, results, report, and a second run", async ({ page, baseURL }) => {
  await open(page, baseURL!);
  const before = originals();
  await expect(tiles(page)).toHaveCount(3);
  await expect(tiles(page).locator("img")).toHaveCount(3); // every preview has arrived
  await expect(page.getByText("3 files to create")).toBeVisible();
  await page.getByRole("switch", { name: "Also save a CSV report there" }).click();
  await convert(page).click();
  await expect(page.getByRole("heading", { name: "3 files created" })).toBeVisible();
  expect(files()).toEqual(["portrait-1-profile.webp", "portrait-2-profile.webp", "portrait-3-profile.webp"]);
  expect(readdirSync(out).filter((f) => f.startsWith("mosaic-report-"))).toHaveLength(1);
  expect(originals()).toEqual(before);
  await expect(page.getByRole("region", { name: "Files" }).getByRole("row")).toHaveCount(4);

  const [csv] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "CSV report" }).click()]);
  expect(readFileSync(await csv.path(), "utf8")).toContain("portrait-1-profile.webp");

  await expect(page.getByText("3 already there, skipped")).toBeVisible();
  await convert(page).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Nothing to convert");
});

test("cancel stops the batch, keeps finished files, and Convert does the rest", async ({ page, baseURL }) => {
  test.slow(); // converts 93 photos
  many(90);
  await open(page, baseURL!);
  await convert(page).click();
  const bar = page.getByRole("progressbar", { name: "Converting" });
  await expect(bar).toHaveAttribute("aria-valuenow", /^[1-9]/);
  await page.getByRole("link", { name: "Upload" }).click(); // it goes on while another page is open
  await page.getByRole("link", { name: "Batch" }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("heading", { name: /^Stopped after \d+ files?$/ })).toBeVisible();
  const made = files().length;
  expect(made).toBeGreaterThan(0);
  expect(made).toBeLessThan(93);
  await expect(page.getByText(`${93 - made} not started`)).toBeVisible();
  await convert(page).click();
  await expect(page.getByRole("heading", { name: `${93 - made} files created` })).toBeVisible({ timeout: 90_000 });
  expect(files()).toHaveLength(93);
});

test("a reloaded page finds the running batch again", async ({ page, baseURL }) => {
  many(90);
  await open(page, baseURL!);
  await convert(page).click();
  await expect(page.getByRole("progressbar", { name: "Converting" })).toHaveAttribute("aria-valuenow", /^[1-9]/);
  await page.reload();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("region", { name: "Previews" })).toBeVisible();
  await expect(page.getByRole("radio", { name: "Results" })).toBeVisible();
});

test("Convert applies settings that were changed but not applied", async ({ page, baseURL }) => {
  await open(page, baseURL!);
  await choose(page, "Shape", /^Square/);
  await expect(page.getByRole("button", { name: "Apply changes" })).toBeEnabled();
  await convert(page).click();
  await expect(page.getByRole("heading", { name: "3 files created" })).toBeVisible();
  expect(files("square")).toHaveLength(3);
  expect(files("profile")).toHaveLength(0);
});

test("adjust a crop by hand; adjusted photos are converted again", async ({ page, baseURL }) => {
  await open(page, baseURL!);
  await convert(page).click();
  await expect(page.getByRole("heading", { name: "3 files created" })).toBeVisible();
  const first = readFileSync(join(out, "profile", files()[0]!));
  await page.getByRole("radio", { name: "Previews" }).click();
  await tiles(page).first().getByRole("button").click();
  await expect(page.getByRole("img", { name: /^Result of/ })).toBeVisible();
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect(page.getByText("Preview quality. Your crop is saved")).toBeVisible();
  await page.getByRole("button", { name: "Next photo" }).click();
  await expect(page.getByRole("heading", { name: "Portrait 2.jpg" })).toBeVisible();
  await page.keyboard.press("PageUp");
  await expect(page.getByRole("heading", { name: "Portrait 1.jpg" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(tiles(page).first().getByRole("button")).toBeFocused();
  await expect(tiles(page).first()).toContainText("Adjusted");
  await expect(page.getByText("1 file to create")).toBeVisible();
  await convert(page).click();
  await expect(page.getByRole("heading", { name: "1 file created" })).toBeVisible();
  expect(readFileSync(join(out, "profile", files()[0]!)).equals(first)).toBe(false);
});

test("photos of an earlier launch are marked, with the date", async ({ page, baseURL }) => {
  await open(page, baseURL!);
  await convert(page).click();
  await expect(page.getByRole("heading", { name: "3 files created" })).toBeVisible();
  const database = readFileSync(photo("photos-dir.txt"), "utf8").replace(/photos$/, "state/history.sqlite3");
  const code = "import sqlite3, sys; c = sqlite3.connect(sys.argv[1]); c.execute(\"UPDATE processed SET session = 'earlier'\"); c.commit()";
  execFileSync(process.env.MOSAIC_PYTHON ?? "python3", ["-c", code, database]);
  await page.getByRole("radio", { name: "Previews" }).click();
  await page.getByRole("button", { name: "Read the folder again" }).click();
  await expect(page.getByText("3 processed in the last 7 days")).toBeVisible();
  await choose(page, "Show", /^Processed before/);
  await expect(tiles(page)).toHaveCount(3);
  await expect(tiles(page).first()).toContainText("Processed before");
  await expect(tiles(page).first().getByRole("button")).toHaveAttribute("title", /converted in a batch on \d+ \w+ 20\d\d/);
});

test("filters, search, sorting and pages", async ({ page, baseURL }) => {
  many(60);
  await open(page, baseURL!);
  await expect(tiles(page)).toHaveCount(30);
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.getByText("31-60 of 63")).toBeVisible();
  await page.getByRole("searchbox", { name: "Search file names" }).fill("portrait");
  await expect(tiles(page)).toHaveCount(3);
  await choose(page, "Sort", /Z-A/);
  await expect(tiles(page).first()).toContainText("Portrait 3.jpg");
  await choose(page, "Show", /^Adjusted/);
  await expect(page.getByRole("heading", { name: "No photos match" })).toBeVisible();
  // whole photos have no crop to filter by, or to adjust
  await choose(page, "Shape", /^None/);
  await apply(page);
  await expect(tiles(page)).toHaveCount(3);
  await expect(tiles(page).getByRole("button")).toHaveCount(0);
  await page.getByRole("combobox", { name: "Show" }).click();
  await expect(page.getByRole("option")).toHaveText(["All photos", "Processed before", "New"]);
});

test("subfolders, duplicates, name clashes and files that can't be read", async ({ page, baseURL }) => {
  writeFileSync(join(shoot, "broken.jpg"), "not a photo");
  writeFileSync(join(shoot, "More", "Portrait 1.jpg"), bytes("Portrait 1.jpg"));
  writeFileSync(join(shoot, "More", "Portrait 3.jpg"), Buffer.concat([bytes("Portrait 3.jpg"), Buffer.from("x")]));
  await open(page, baseURL!);
  await expect(page.getByText(/^1 file could not be read/)).toBeVisible();
  await page.getByRole("switch", { name: "Include subfolders" }).click();
  await expect(page.getByText(/named "portrait-3.*Left out 1 exact duplicate/i)).toBeVisible();
  await page.getByRole("button", { name: "Choose which to keep" }).click();
  await page.getByRole("radio", { name: /Keep all/ }).check();
  await page.keyboard.press("Escape");
  await expect(convert(page)).toBeEnabled();
  await convert(page).click();
  await expect(page.getByRole("heading", { name: /files created/ })).toBeVisible();
  expect(files()).toEqual(expect.arrayContaining(["portrait-3-profile.webp", "portrait-3-2-profile.webp"]));
});

test("a folder link opens that folder; no picker means typing the path", async ({ page }) => {
  await page.route(/\/api\/folders(\/set)?$/, async (route) => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    await route.fulfill({ response, json: { ...(await response.json()), can_pick: false } });
  });
  await page.goto(`/batch?folder=${encodeURIComponent(shoot)}#token=${TOKEN}`);
  await expect(page.getByRole("button", { name: /^Origin folder: .*Shoot/ })).toBeVisible();
  await expect(tiles(page)).toHaveCount(3);
  expect(page.url()).not.toContain("folder=");
  await page.getByRole("button", { name: /^Origin folder/ }).click();
  await page.getByRole("menuitem", { name: "Choose folder..." }).click();
  await page.getByRole("textbox", { name: "Folder path" }).fill(join(shoot, "More"));
  await page.getByRole("button", { name: "Use folder" }).click();
  await expect(tiles(page)).toHaveCount(1);
});

test.describe("accessibility", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" }, viewport: { width: 1024, height: 700 } });
  for (const theme of ["light", "dark"] as const)
    test(`Batch, ${theme}, 1024 px wide`, async ({ page, baseURL }) => {
      await open(page, baseURL!);
      if (theme === "dark") await page.getByRole("button", { name: "Use dark mode" }).click();
      await expect(tiles(page).locator("img")).toHaveCount(3);
      await accessible(page);
      await tiles(page).first().getByRole("button").click();
      await expect(page.getByRole("radiogroup", { name: "View" })).toBeVisible();
      await accessible(page);
      await page.getByRole("button", { name: "Previews" }).click();
      await convert(page).click();
      await expect(page.getByRole("heading", { name: "3 files created" })).toBeVisible();
      await accessible(page);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(1024);
    });
});
