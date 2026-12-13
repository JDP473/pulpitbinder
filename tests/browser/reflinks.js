// Scripture references in the manuscript: painted as links in the editor (nothing added to what is saved), real links in
// the read-only copies, and the passage in a card on hover, or on a tap on a phone.
// Run from the repository root: node tests/browser/reflinks.js
// (once: cd tests/node && npm install --no-save playwright)
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "..", ".."), NM = path.join(ROOT, "tests", "node", "node_modules"), OUT = path.join(ROOT, "tests", "out");
const { chromium } = require(path.join(NM, "playwright"));
let HTML = fs.readFileSync(path.join(ROOT, "pulpit-binder.html"), "utf8");
const HOOK = "setSideTab(sideTab);\n})();";
if (HTML.split(HOOK).length !== 2) throw new Error("hook not found");
HTML = HTML.replace(HOOK, "setSideTab(sideTab); window.__ed = ed; window.__linkRefs = linkRefs; window.__refAt = refAtPoint;\n})();");
const JSZIP = fs.readFileSync(path.join(NM, "jszip", "dist", "jszip.min.js"), "utf8");
fs.mkdirSync(OUT, { recursive: true });
const fails = [], ok = (name, pass, extra) => { console.log((pass ? "ok   " : "FAIL ") + name + (extra === undefined ? "" : "  " + JSON.stringify(extra))); if (!pass) fails.push(name); };
const INIT = `window.__calls = [];
window.claude = { use: async n => n !== 'mcp' ? null : { callTool: async (srv, tool, input) => { window.__calls.push(input.url); await new Promise(r => setTimeout(r, 250));
  if (input.url.includes('Jude')) throw Object.assign(new Error('down'), { code: 'tool_error' });
  return { payload: { markdown: '16 Alpha beta gamma delta epsilon zeta eta theta. 17 Iota kappa lambda mu nu xi omicron. 18 Pi rho sigma tau upsilon phi chi psi omega.' } }; } } };`;
const rectOf = want => { for (const g of CSS.highlights.get("pb-ref") || []) if (g.toString() === want) { const b = g.getClientRects()[0]; return { x: b.left + b.width / 2, y: b.top + b.height / 2, bottom: b.bottom }; } return null; };
const card = () => { const c = document.querySelector("#ref-card"); if (c.hidden) return null; const b = c.getBoundingClientRect(); return { head: c.querySelector(".ref-card-h").textContent, body: c.querySelector(".ref-card-body").textContent, links: [...c.querySelectorAll(".ref-card-f a")].map(a => a.textContent + " " + a.host), left: b.left, top: b.top, right: b.right, bottom: b.bottom, vw: innerWidth, vh: innerHeight }; };
(async () => {
  const b = await chromium.launch();
  for (const [w, scheme, touch] of [[1400, "light", false], [1400, "dark", false], [390, "dark", true]]) {
    const tag = `${w}_${scheme}`, t = n => `${tag} ${n}`;
    const ctx = await b.newContext({ viewport: { width: w, height: 844 }, colorScheme: scheme, hasTouch: touch, isMobile: touch }); await ctx.addInitScript(INIT);
    const page = await ctx.newPage(), errs = []; page.on("pageerror", e => errs.push(String(e)));
    await page.route("**/*", r => { const u = r.request().url();
      if (u.includes("jszip")) return r.fulfill({ body: JSZIP, contentType: "application/javascript" });
      if (u.startsWith("https://x.test/")) return r.fulfill({ body: "<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", contentType: "text/html" });
      return r.abort(); });
    await page.goto("https://x.test/#edit"); await page.waitForTimeout(1200);
    await page.evaluate(() => { const e = window.__ed; e.innerHTML = "<h2>Opening</h2><p>God so loved the world, as John 3:16-18 says, and <strong>Romans 8:28</strong> agrees. See also 1 Cor. 13:4–7, Psalm 23 and Jude 1:3. Mark my words, there were 3 of them.</p><p>Nothing to see in this one.</p>"; e.dispatchEvent(new Event("input", { bubbles: true })); });
    await page.waitForTimeout(500);
    const painted = await page.evaluate(() => [...(CSS.highlights.get("pb-ref") || [])].map(g => g.toString()));
    ok(t("references are painted"), JSON.stringify(painted) === JSON.stringify(["John 3:16-18", "Romans 8:28", "1 Cor. 13:4–7", "Psalm 23", "Jude 1:3"]), painted);
    ok(t("nothing is added to the manuscript"), await page.evaluate(() => !/<a[ >]/.test(window.__ed.innerHTML)));
    const at = await page.evaluate(rectOf, "John 3:16-18");
    ok(t("the reference is found under the pointer"), await page.evaluate(([x, y]) => { const h = window.__refAt(x, y); return h && h.ref; }, [at.x, at.y]) === "John 3:16-18");
    ok(t("and not below the line"), await page.evaluate(([x, y]) => window.__refAt(x, y), [at.x, at.y + 200]) === null);
    if (touch) await page.touchscreen.tap(at.x, at.y); else { await page.mouse.move(at.x - 5, at.y); await page.mouse.move(at.x, at.y); }
    await page.waitForTimeout(touch ? 120 : 420); let c = await page.evaluate(card);
    ok(t("the card opens, loading"), !!c && /Loading/.test(c.body), c && c.body);
    await page.waitForTimeout(600); c = await page.evaluate(card);
    ok(t("the card shows the passage"), !!c && c.head === "John 3:16-18ESV" && /^16\s?Alpha beta/.test(c.body) && /18\s?Pi rho/.test(c.body), c);
    ok(t("it has the links"), !!c && c.links.join() === "Bible Gateway www.biblegateway.com,Logos ref.ly", c && c.links);
    ok(t("it sits under the reference, inside the window"), !!c && Math.abs(c.top - at.bottom - 6) < 2 && c.left >= 0 && c.right <= c.vw && c.bottom <= c.vh);
    await page.screenshot({ path: path.join(OUT, `reflinks_${tag}.png`) });
    if (!touch) {
      await page.mouse.move(at.x, c.top + 20); await page.waitForTimeout(400); ok(t("it stays while the pointer is on it"), !!(await page.evaluate(card)));
      await page.mouse.move(at.x, c.bottom + 150); await page.waitForTimeout(450); ok(t("it goes when the pointer leaves"), !(await page.evaluate(card)));
      const n0 = (await page.evaluate("__calls")).length; await page.mouse.move(at.x - 3, at.y); await page.mouse.move(at.x, at.y); await page.waitForTimeout(450);
      c = await page.evaluate(card); ok(t("a second look asks for nothing new"), !!c && /Alpha/.test(c.body) && (await page.evaluate("__calls")).length === n0);
      await page.keyboard.press("Escape"); await page.waitForTimeout(100); ok(t("Escape closes it"), !(await page.evaluate(card)));
      const j = await page.evaluate(rectOf, "Jude 1:3"); await page.mouse.move(j.x - 3, j.y); await page.mouse.move(j.x, j.y); await page.waitForTimeout(1100);
      c = await page.evaluate(card); ok(t("a passage that will not load says so and keeps the links"), !!c && /Couldn't load/.test(c.body) && c.links.length === 2, c && c.body);
      await page.screenshot({ path: path.join(OUT, `reflinks_fail_${tag}.png`) });
      await page.mouse.move(5, 5); await page.waitForTimeout(400);
      await page.mouse.move(at.x - 3, at.y); await page.mouse.move(at.x, at.y); await page.waitForTimeout(500);
      await page.evaluate(() => { const p = window.__ed.querySelector("p:last-child"), r = document.createRange(); r.selectNodeContents(p); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); window.__ed.focus(); });
      await page.keyboard.type(" And Hebrews 11:1."); ok(t("typing closes it"), !(await page.evaluate(card)));
      await page.waitForTimeout(450); ok(t("a reference just typed is painted"), await page.evaluate(() => [...CSS.highlights.get("pb-ref")].map(g => g.toString()).includes("Hebrews 11:1")));
      const [pop] = await Promise.all([ctx.waitForEvent("page", { timeout: 3000 }).catch(() => null), (async () => { await page.keyboard.down("Control"); await page.mouse.click(at.x, at.y); await page.keyboard.up("Control"); })()]);
      ok(t("Ctrl and a click opens Bible Gateway"), !!pop && /biblegateway\.com\/passage\/\?search=John%203%3A16-18/.test(pop.url()), pop && pop.url()); if (pop) await pop.close();
    } else {
      await page.touchscreen.tap(200, 760); await page.waitForTimeout(200); ok(t("a tap elsewhere closes it"), !(await page.evaluate(card)));
    }
    // a read-only copy has real links
    await page.evaluate(() => { const d = document.createElement("div"); d.className = "ser-doc"; d.id = "ro"; d.style.cssText = "position:fixed;left:0;right:0;bottom:0;z-index:70;background:var(--surface);padding:16px"; d.innerHTML = '<p>Read John 3:16-18 and <em>James 1:2-4</em> this week.</p><div class="pb-scripture"><span>John 1:1</span></div>'; document.body.append(d); window.__linkRefs(d); });
    const links = await page.evaluate(() => [...document.querySelectorAll("#ro a.pb-ref")].map(a => [a.textContent, a.dataset.ref, a.target, a.host]));
    ok(t("read-only copies get real links, and Scripture sections are left alone"), JSON.stringify(links) === JSON.stringify([["John 3:16-18", "John 3:16-18", "_blank", "www.biblegateway.com"], ["James 1:2-4", "James 1:2-4", "_blank", "www.biblegateway.com"]]), links);
    const a = page.locator("#ro a.pb-ref").first(), ab = await a.boundingBox();
    if (touch) await a.tap(); else await a.hover();
    await page.waitForTimeout(900); c = await page.evaluate(card);
    ok(t("a link shows the passage, above it when there is no room below"), !!c && /Alpha beta/.test(c.body) && c.bottom <= ab.y && c.top >= 0, c);
    ok(t("the tap did not leave the page"), ctx.pages().length === 1 && page.url() === "https://x.test/#edit");
    await page.screenshot({ path: path.join(OUT, `reflinks_link_${tag}.png`) });
    ok(t("no errors, no sideways scroll"), !errs.length && await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), errs);
    await ctx.close();
  }
  await b.close();
  if (fails.length) { console.log("\n" + fails.length + " failed"); process.exit(1); }
  console.log("\nall passed");
})();
