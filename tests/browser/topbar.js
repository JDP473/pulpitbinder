// On a tablet the top bar stays on one line in every view: the account circle never wraps under the sections.
// Run from the repository root: node tests/browser/topbar.js
// (once: cd tests/node && npm install --no-save playwright)
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "..", ".."), NM = path.join(ROOT, "tests", "node", "node_modules"), OUT = path.join(ROOT, "tests", "out");
const { chromium } = require(path.join(NM, "playwright"));
let HTML = fs.readFileSync(path.join(ROOT, "pulpit-binder.html"), "utf8");
const HOOK = "setSideTab(sideTab);\n})();";
if (HTML.split(HOOK).length !== 2) throw new Error("hook not found");
HTML = HTML.replace(HOOK, "setSideTab(sideTab); window.__ev = c => eval(c);\n})();");
fs.mkdirSync(OUT, { recursive: true });
const fails = [];
(async () => {
  const b = await chromium.launch();
  for (const [w, h, scheme] of [[744, 1133, "light"], [768, 1024, "dark"], [820, 1180, "light"], [834, 1194, "light"], [1024, 768, "dark"], [1099, 800, "light"]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: h }, hasTouch: true, isMobile: true, colorScheme: scheme });
    await ctx.addInitScript("window.claude = { use: async () => null };");
    const page = await ctx.newPage(), errs = []; page.on("pageerror", e => errs.push(String(e)));
    await page.route("**/*", r => r.request().url().startsWith("https://x.test/") ? r.fulfill({ body: "<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", contentType: "text/html" }) : r.abort());
    await page.goto("https://x.test/#edit"); await page.waitForTimeout(900);
    for (const v of ["edit", "study", "present", "materials", "analysis", "sermons", "dash"]) {
      await page.evaluate(v => window.__ev("setView(" + JSON.stringify(v) + ")"), v); await page.waitForTimeout(400);
      const r = await page.evaluate(() => { const row = document.querySelector(".top-row"), kids = [...row.children].filter(e => e.offsetParent && e.offsetWidth), box = e => e.getBoundingClientRect(), a = box(document.querySelector(".acct")), mid = e => (box(e).top + box(e).bottom) / 2;
        return { h: row.offsetHeight, oneLine: kids.every(e => Math.abs(mid(e) - mid(kids[0])) < 12), acctIn: a.right <= innerWidth && a.left > innerWidth / 2, scrollW: document.documentElement.scrollWidth, tabs: [...document.querySelectorAll(".top-row .tab")].filter(t => t.offsetParent).every(t => box(t).right <= box(document.querySelector(".top-row .tabs")).right + 1) }; });
      const pass = r.oneLine && r.acctIn && r.h < 80 && r.scrollW <= w && r.tabs && !errs.length;
      console.log((pass ? "ok   " : "FAIL ") + w + " " + v + "  " + JSON.stringify(r)); if (!pass) fails.push(w + " " + v);
      if (v === "edit") await page.screenshot({ path: path.join(OUT, `topbar_${w}_${scheme}.png`), clip: { x: 0, y: 0, width: w, height: 200 } });
    }
    await ctx.close();
  }
  await b.close();
  if (fails.length) { console.log("\n" + fails.length + " failed"); process.exit(1); }
  console.log("\nall passed");
})();
