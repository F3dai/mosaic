// Screenshot the dashboard and report console errors.
// usage: node shot.mjs [url] [outPath] [width]
import { chromium } from "playwright";

const url = process.argv[2] || "http://localhost:5173";
const out = process.argv[3] || "shot.png";
const width = parseInt(process.argv[4] || "1440", 10);

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width, height: 900 }, deviceScaleFactor: 2 });

const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push(String(e)));

await page.goto(url, { waitUntil: "networkidle", timeout: 30000 });
await page.waitForTimeout(1500); // let load animations settle
await page.screenshot({ path: out, fullPage: true });
await browser.close();

console.log("shot ->", out, `(${width}px)`);
if (errors.length) console.log("CONSOLE ERRORS:\n" + errors.join("\n"));
else console.log("no console errors");
