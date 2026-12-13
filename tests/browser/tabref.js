// Tab after a plain Scripture reference does what it does after "#reference": the verses come from your own Bible, as a
// Scripture Presenter section. Without a Bible file it falls back to fetching the default translation.
// Run from the repository root: node tests/browser/tabref.js
// (once: cd tests/node && npm install --no-save playwright)
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "..", ".."), NM = path.join(ROOT, "tests", "node", "node_modules"), OUT = path.join(ROOT, "tests", "out");
const { chromium } = require(path.join(NM, "playwright"));
let HTML = fs.readFileSync(path.join(ROOT, "pulpit-binder.html"), "utf8");
const HOOK = "setSideTab(sideTab);\n})();";
if (HTML.split(HOOK).length !== 2) throw new Error("hook not found");
HTML = HTML.replace(HOOK, "setSideTab(sideTab); window.__ev = c => eval(c);\n})();");
const fails = [];
const ok = (name, cond, extra = "") => { console.log((cond ? "ok   " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) fails.push(name); };
// generic words, not Bible text
const BIBLE = `bibleSrc = { name: 'Test Bible', ver: 'ESV', order: ['Jude'], n: 12, books: { Jude: Array.from({ length: 12 }, (_, i) => [1, i + 1, 'Sample line number ' + (i + 1) + ' of the test passage.']) } }`;

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch();
  for (const [w, scheme] of [[1400, "light"], [390, "dark"]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: 850 }, colorScheme: scheme }); await ctx.addInitScript("window.claude = { use: async n => null };");
    const page = await ctx.newPage(), errs = []; page.on("pageerror", e => errs.push(String(e)));
    await page.route("**/*", r => r.request().url().startsWith("https://x.test/") ? r.fulfill({ body: "<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", contentType: "text/html" }) : r.abort());
    await page.goto("https://x.test/#build"); await page.waitForTimeout(1200); await page.click("#sub-edit"); await page.waitForTimeout(300);
    const ev = c => page.evaluate(c => window.__ev(c), c), T = n => `${w} ${n}`;
    const caret = i => page.evaluate(i => { const ps = [...document.querySelectorAll("#editor > p")].filter(p => p.textContent.trim().length > 40), p = ps[Math.min(i, ps.length - 1)], r = document.createRange(); r.selectNodeContents(p); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.querySelector("#editor").focus(); p.dataset.t = "p" + i; }, i);
    const secs = () => ev("[...ed.querySelectorAll('.pb-scripture')].map(e => { const d = readSc(e); return { ref: d.ref, ver: d.ver, pres: !!d.pres, has: !!d.texts[d.ver] }; })");

    // no Bible file: as before, the passage is fetched in the default translation
    await caret(0); await page.keyboard.type(" Jude 1:1-2"); await page.waitForTimeout(250);
    ok(T("no Bible: the hint names the default translation"), await page.textContent("#sc-hint-ver") === "ESV");
    await page.keyboard.press("Tab"); await page.waitForTimeout(400);
    let s = await secs(); ok(T("no Bible: Tab adds a plain Scripture section"), s.length === 1 && s[0].ref === "Jude 1:1-2" && !s[0].pres && !s[0].has, JSON.stringify(s));

    // with a Bible file: the same as after "#reference"
    await ev(BIBLE);
    await caret(1); await page.keyboard.type(" Jude 1:3-6"); await page.waitForTimeout(250);
    ok(T("with a Bible: the hint says Presenter"), await page.textContent("#sc-hint-ver") === "Presenter" && await page.textContent("#sc-hint-ref") === "Jude 1:3-6");
    if (w === 1400) await page.screenshot({ path: path.join(OUT, "tabref_hint_1400.png") });
    await page.keyboard.press("Tab"); await page.waitForTimeout(600);
    s = await secs(); const plain = s.find(x => x.ref === "Jude 1:3-6");
    ok(T("with a Bible: Tab after a plain reference makes a Scripture Presenter section"), !!plain && plain.pres && plain.has && plain.ver === "ESV", JSON.stringify(plain));
    ok(T("the words typed stay in the manuscript"), await page.$eval('#editor > p[data-t="p1"]', p => / Jude 1:3-6$/.test(p.textContent)));
    await caret(2); await page.keyboard.type(" #jude 1:7-10"); await page.waitForTimeout(250); await page.keyboard.press("Tab"); await page.waitForTimeout(600);
    s = await secs(); const hash = s.find(x => x.ref === "Jude 1:7-10");
    ok(T("and after #reference, as before"), !!hash && hash.pres && hash.has && await page.$eval('#editor > p[data-t="p2"]', p => !/#jude/i.test(p.textContent)));
    const slides = await ev("(() => { const of = ref => S.slides.filter(x => x.sc && x.ref && x.ref.startsWith('Jude 1:') && x.sc.id === readSc([...ed.querySelectorAll('.pb-scripture')].find(e => readSc(e).ref === ref)).id).map(x => ({ look: x.look, pr: !!x.pr })); return [of('Jude 1:3-6'), of('Jude 1:7-10')]; })()");
    ok(T("both make the same scrolling presenter slides"), slides[0].length > 0 && slides[1].length > 0 && [...slides[0], ...slides[1]].every(x => x.look === "context" && x.pr), JSON.stringify(slides));

    // a passage the file does not have falls back, and the hint's button does what Tab does
    await caret(3); await page.keyboard.type(" Psalm 23:1-2"); await page.waitForTimeout(250);
    ok(T("a passage the file lacks: the hint names the default translation"), await page.textContent("#sc-hint-ver") === "ESV");
    await page.keyboard.press("Tab"); await page.waitForTimeout(400);
    s = await secs(); ok(T("a passage the file lacks is fetched as before"), s.some(x => x.ref === "Psalm 23:1-2" && !x.pres));
    await caret(4); await page.keyboard.type(" Jude 1:11-12"); await page.waitForTimeout(250); await page.click("#sc-hint-btn"); await page.waitForTimeout(600);
    s = await secs(); ok(T("the hint's button does the same"), s.some(x => x.ref === "Jude 1:11-12" && x.pres && x.has));
    if (w === 390) await page.screenshot({ path: path.join(OUT, "tabref_390.png") });
    ok(T("no page errors"), errs.length === 0, errs.slice(0, 2).join(" / "));
    await ctx.close();
  }
  await b.close();
  console.log(fails.length ? `\n${fails.length} FAILED: ${fails.join("; ")}` : "\nall passed"); process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
