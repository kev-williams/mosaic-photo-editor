import { expect } from "@playwright/test";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { accessible, photo, test } from "./helpers";

const releases = () => photo("releases");
const menu = async (page: import("@playwright/test").Page) => {
  await page.getByRole("button", { name: "App menu" }).click();
  await page.getByRole("menuitem", { name: "Check for updates..." }).click();
};

test.afterEach(() => rmSync(releases(), { recursive: true, force: true }));

test("finds, installs and restarts into a new version", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(page.getByRole("button", { name: "Update available" })).toHaveCount(0);
  const release = (version: string) => {
    mkdirSync(`${releases()}/latest/download`, { recursive: true });
    const notes = [{ title: "Added", items: ["Faster batches", "A new shape"] }];
    writeFileSync(`${releases()}/latest/download/update.json`, JSON.stringify({ version, size: 4_200_000, sha256: "0".repeat(64), notes }));
  };
  release("99.0.0");
  await menu(page);
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "Version 99.0.0 is available" })).toBeVisible();
  await expect(dialog.getByText("Faster batches")).toBeVisible();
  await expect(dialog.getByText(/4\.2 MB/)).toBeVisible();
  await accessible(page);

  await dialog.getByRole("button", { name: "Later" }).click();
  await page.getByRole("button", { name: "Update available" }).click(); // the notice stays
  await dialog.getByRole("button", { name: "Update", exact: true }).click();
  await expect(dialog.getByRole("progressbar")).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog.getByRole("button", { name: "Update", exact: true })).toBeVisible();

  await dialog.getByRole("button", { name: "Update", exact: true }).click();
  await page.keyboard.press("Escape"); // goes on in the background
  await expect(page.getByRole("button", { name: "Updating" })).toBeVisible();
  await page.getByRole("button", { name: "Restart to update" }).click();
  await expect(dialog.getByRole("heading", { name: "Version 99.0.0 is ready" })).toBeVisible();
  await accessible(page);
  await dialog.getByRole("button", { name: "Restart now" }).click();
  await expect(page.getByRole("button", { name: "App menu" })).toHaveCount(0);

  release("0.0.1"); // leave the server as it was for the next test
  await page.goto("/");
  await menu(page);
  await expect(dialog.getByText(/You have the newest version/)).toBeVisible();
});

test("says why a check did not work", async ({ page, problems }) => {
  await menu(page);
  await expect(page.getByRole("alert")).toContainText("GitHub");
  await page.getByRole("button", { name: "Check again" }).click();
  await expect(page.getByRole("alert")).toContainText("GitHub");
  expect(problems).toEqual([]);
});
