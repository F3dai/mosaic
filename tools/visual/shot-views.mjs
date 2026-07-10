// Capture each dashboard view into docs/images/ for the README.
//
//   node shot-views.mjs [base-url]        (default http://localhost:6969)
//
// PRIVACY: this screenshots whatever the connected backend shows. For images
// you'll publish, point it at a SEEDED / demo instance so real activity data
// (window titles, messages, project names) never lands in the repo.
import { chromium } from "playwright";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { mkdirSync } from "node:fs";

const here = dirname(fileURLToPath(import.meta.url));
const outDir = join(here, "..", "..", "docs", "images");
mkdirSync(outDir, { recursive: true });

const base = process.argv[2] || "http://localhost:6969";
const VIEWS = ["Feed", "Calendar", "Tasks", "Stats", "Automation", "Screenshots", "Settings"];

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push(String(e)));

await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
await page.waitForTimeout(1500);

for (const v of VIEWS) {
  try {
    await page.getByRole("button", { name: v }).click();
    await page.waitForLoadState("networkidle").catch(() => {});
    await page.waitForTimeout(2000);
    const out = join(outDir, `${v.toLowerCase()}.png`);
    await page.screenshot({ path: out, fullPage: true });
    console.log("shot", v, "→", out);
  } catch (e) {
    console.log("FAIL", v, String(e).slice(0, 120));
  }
}
await browser.close();
console.log(errors.length ? "CONSOLE ERRORS:\n" + errors.join("\n") : "no console errors");
