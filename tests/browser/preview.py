"""The slides full screen, to scroll through, and the size slider on the Slides tab."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures"
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { deckEdited, openPreview }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
JSZIP = open(ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
INIT = "window.claude = { use: async n => null };"
DECK = """(() => { const th = { bg:'#1a1510', bg2:'#4a3218', fg:'#f6efe2', accent:'#e8b45a', head:'Lora', body:'Lora', tex:'vignette' };
  const base = { theme: th, notes: '', body: [] };
  S.slides = [{made:'title',title:'Enough Light',kicker:'A sermon on',ref:'Psalm 119'},
    {made:'title',section:true,kicker:'Point 1',title:'Light for one step'},
    ...Array.from({ length: 10 }, (_, k) => ({made:'statement',title:'Statement ' + (k + 1),text:'Walk by the light you have, step ' + (k + 1) + '.'}))].map(o => ({ ...base, ...o })); deckEdited(); })()"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, scheme in [(1400, "light"), (1400, "dark"), (390, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": 850}, color_scheme=scheme); await ctx.add_init_script(INIT)
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        u = r.request.url
        if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
        elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
      await page.evaluate(DECK); await page.wait_for_timeout(300)
      # from the writer's toolbar
      await page.click("#sub-edit"); await page.wait_for_timeout(500)
      vis = await page.evaluate("(() => { const b = document.querySelector('#tb-preview'); return !!(b && b.offsetParent); })()")
      check(f"{tag} Preview slides is in the writer's toolbar", vis)
      await page.screenshot(path=str(OUT / f"preview_toolbar_{tag}.png"))
      await page.evaluate("document.querySelector('#tb-preview').scrollIntoView({ block: 'center', inline: 'center' })"); await page.click("#tb-preview"); await page.wait_for_timeout(400)
      st = await page.evaluate("(() => { const m = document.querySelector('#pv-modal'), f = document.querySelector('.pv-fig .slide').getBoundingClientRect(); return { open: !m.hidden, n: document.querySelectorAll('.pv-fig').length, w: f.width, h: f.height, count: document.querySelector('#pv-count').textContent, drawn: document.querySelectorAll('.pv-fig .slide.made').length, sw: document.documentElement.scrollWidth }; })()")
      check(f"{tag} opens with every slide, large", st["open"] and st["n"] == 12 and st["count"] == "1 of 12" and st["w"] >= min(w - 40, 900) and st["h"] <= 850 - 100 and st["sw"] <= w)
      check(f"{tag} far slides wait to be drawn", 1 <= st["drawn"] < 12)
      await page.screenshot(path=str(OUT / f"preview_open_{tag}.png"))
      for _ in range(3): await page.keyboard.press("ArrowDown"); await page.wait_for_timeout(500)
      c = await page.evaluate("document.querySelector('#pv-count').textContent")
      check(f"{tag} arrow keys step through", c == "4 of 12")
      await page.mouse.move(w / 2, 500); await page.mouse.wheel(0, 3000); await page.wait_for_timeout(700)
      c2 = await page.evaluate("document.querySelector('#pv-count').textContent")
      check(f"{tag} scrolling moves the count ({c2})", int(c2.split()[0]) > 4)
      await page.screenshot(path=str(OUT / f"preview_scrolled_{tag}.png"))
      await page.keyboard.press("Escape"); await page.wait_for_timeout(200)
      check(f"{tag} Escape closes it", await page.evaluate("document.querySelector('#pv-modal').hidden"))
      # the Slides tab: its size slider, and full screen from a card
      await page.click("#sub-slides"); await page.wait_for_timeout(500)
      cols = "getComputedStyle(document.querySelector('#sl-grid')).gridTemplateColumns.split(' ').length"
      c0 = await page.evaluate(cols)
      await page.screenshot(path=str(OUT / f"preview_slidestab_{tag}.png"))
      await page.evaluate("(() => { const s = document.querySelector('#sl-size'); s.value = '520'; s.dispatchEvent(new Event('input', { bubbles: true })); })()"); await page.wait_for_timeout(300)
      c1 = await page.evaluate(cols); cw = await page.evaluate("document.querySelector('.sl-card').getBoundingClientRect().width")
      check(f"{tag} slider makes the slides larger ({c0} -> {c1} columns)", c1 < c0 and cw >= min(w - 80, 500) and await page.evaluate("localStorage.getItem('pb-sl-size')") == "520" and await page.evaluate("document.documentElement.scrollWidth") <= w)
      await page.screenshot(path=str(OUT / f"preview_slidestab_large_{tag}.png"))
      await page.evaluate("(() => { const s = document.querySelector('#sl-size'); s.value = '110'; s.dispatchEvent(new Event('input', { bubbles: true })); })()"); await page.wait_for_timeout(300)
      check(f"{tag} and smaller", await page.evaluate(cols) > c1)
      await page.evaluate("document.querySelectorAll('.sl-card')[5].querySelector('[aria-label=\"View full screen\"]').click()"); await page.wait_for_timeout(400)
      check(f"{tag} a card opens the preview at its slide", await page.evaluate("document.querySelector('#pv-count').textContent") == "6 of 12")
      await page.click("#pv-edit"); await page.wait_for_timeout(400)
      check(f"{tag} Edit slide leaves the preview for the editor", await page.evaluate("document.querySelector('#pv-modal').hidden && !document.querySelector('#mk-modal').hidden"))
      check(f"{tag} no page errors", not errs)
      if errs: print(errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
