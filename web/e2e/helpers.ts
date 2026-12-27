import AxeBuilder from "@axe-core/playwright";
import { expect, test as base, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { photos, port, TOKEN } from "../playwright.config";

/** Every test starts with an empty Upload page in light mode, and fails on any error or outside request. */
export const test = base.extend<{ problems: string[] }>({
  baseURL: ({}, provide, info) => provide(`http://127.0.0.1:${port(info.parallelIndex)}`),
  problems: [
    async ({ page, baseURL }, use) => {
      const problems: string[] = [];
      page.on("pageerror", (e) => {
        const stack = e.stack ?? e.message;
        if (!stack.includes("expectHitTarget")) problems.push(stack); // Playwright's own click check, not the page
      });
      page.on("console", (m) => m.type() === "error" && !m.text().startsWith("Failed to load") && problems.push(m.text()));
      page.on("response", (r) => r.status() >= 400 && problems.push(`${r.status()} ${r.url()}`));
      page.on("request", (r) => {
        if (!/^(http:\/\/127\.0\.0\.1:|data:|blob:)/.test(r.url())) problems.push(`outside request: ${r.url()}`);
      });
      const headers = { "X-Mosaic-Token": TOKEN, Origin: baseURL! };
      await page.request.delete("/api/items", { headers });
      await page.request.delete("/api/history", { headers });
      await page.request.put("/api/preferences", { headers, data: { theme: "light" } });
      await page.goto(`/#token=${TOKEN}`);
      await expect(page.getByRole("heading", { name: "Drop photos here" })).toBeVisible();
      await use(problems);
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
});

export const photo = (name: string) => join(photos(test.info().parallelIndex), name);
export const bytes = (name: string) => readFileSync(photo(name));

type File = string | { name: string; mimeType: string; buffer: Buffer };
export async function add(page: Page, ...files: File[]) {
  const all = files.map((f) => (typeof f === "string" ? { name: f, mimeType: "image/jpeg", buffer: bytes(f) } : f));
  await page.getByTestId("files").setInputFiles(all);
}

export async function choose(page: Page, label: string, option: RegExp) {
  await page.getByRole("combobox", { name: label }).click();
  await page.getByRole("option", { name: option }).click();
  await expect(page.getByRole("listbox")).toHaveCount(0); // the menu has faded out
}

export const apply = async (page: Page) => {
  await page.getByRole("button", { name: "Apply changes" }).click();
  await expect(page.getByRole("button", { name: "Settings applied" })).toBeVisible();
};

export const result = (page: Page) => page.getByRole("img", { name: /^Result of/ });

export async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => `${n.target} ${n.any[0]?.message ?? ""}`).join(", ")}`)).toEqual([]);
}
