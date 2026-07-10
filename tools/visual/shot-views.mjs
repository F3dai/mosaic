// Screenshot each dashboard view by clicking the sidebar nav.
import { chromium } from "playwright";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const base = process.argv[2] || "http://localhost:5173";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1500, height: 1000 }, deviceScaleFactor: 2 });
const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push(String(e)));

await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
await page.waitForTimeout(1500);

for (const v of ["Feed", "Calendar", "Tasks", "Stats"]) {
  try {
    await page.getByRole("button", { name: v }).click();
    await page.waitForLoadState("networkidle").catch(() => {});
    await page.waitForTimeout(2000);
    await page.screenshot({ path: join(here, `view-${v}.png`), fullPage: true });
    console.log("shot", v);
  } catch (e) {
    console.log("FAIL", v, String(e).slice(0, 120));
  }
}
await browser.close();
console.log(errors.length ? "CONSOLE ERRORS:\n" + errors.join("\n") : "no console errors");
