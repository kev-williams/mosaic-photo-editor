import { defineConfig, devices } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

// Each worker gets a server of its own, so tests can run side by side.
// GitHub's computers are several times slower than a Mac: fewer at once there, and more time for each.
const CI = !!process.env.CI;
const WORKERS = CI ? 2 : 4;
const engines = { webkit: devices["Desktop Safari"], chromium: devices["Desktop Chrome"] };
export const port = (worker: number) => 8611 + worker;
export const TOKEN = "e2e-token-0123456789abcdef0123456789abcdef";
export const photos = (worker: number) => join(tmpdir(), `mosaic-e2e-photos-${worker}`);

export default defineConfig({
  testDir: "e2e",
  outputDir: join(tmpdir(), "mosaic-e2e-results"), // screenshots of failures stay out of the project
  fullyParallel: true,
  workers: WORKERS,
  timeout: CI ? 120_000 : 30_000,
  expect: { timeout: CI ? 15_000 : 5_000 },
  reporter: CI ? "list" : "line", // "list" shows how long each test took
  use: { viewport: { width: 1440, height: 900 }, trace: "off" },
  projects: Object.entries(engines).map(([name, device]) => ({
    name,
    use: { ...device, viewport: { width: 1440, height: 900 } },
  })),
  webServer: Array.from({ length: WORKERS }, (_, i) => ({
    command: `"${process.env.MOSAIC_PYTHON ?? "python3"}" e2e/server.py --port ${port(i)}`,
    url: `http://127.0.0.1:${port(i)}/api/health`,
    env: { MOSAIC_API_TOKEN: TOKEN, MOSAIC_E2E_DIR: photos(i), PYTHONDONTWRITEBYTECODE: "1" },
    gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
  })),
});
