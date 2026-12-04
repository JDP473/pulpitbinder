"""While writing, the sermon's name, the tabs, and the formatting bar stay docked, and the manuscript scrolls under them."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
GEO = """(() => { const r = q => { const e = document.querySelector(q), b = e.getBoundingClientRect(), cs = getComputedStyle(e); return { top: Math.round(b.top), bottom: Math.round(b.bottom), shown: !!e.offsetParent && b.height > 0, bg: cs.backgroundColor }; };
  const ed = document.querySelector('#editor');
  return { title: r('#sb-title'), bar: r('#sermon-bar'), tabs: r('#subtabs'), tools: r('#ed-toolbar'), header: r('header.top'), y: Math.round(scrollY), view: document.body.dataset.view,
    under: [...ed.children].filter(e => { const b = e.getBoundingClientRect(); return b.bottom > 0 && b.top < innerHeight; }).length, sw: document.documentElement.scrollWidth, side: document.querySelector('.sg-col') ? Math.round(document.querySelector('.sg-col').getBoundingClientRect().top) : null }; })()"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, h, scheme in [(1400, 850, "light"), (1400, 850, "dark"), (900, 800, "light"), (390, 780, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200); await page.click("#sub-edit"); await page.wait_for_timeout(500)
      # make the manuscript long, then scroll well down it
      await page.evaluate("(() => { const ed = document.querySelector('#editor'), ps = [...ed.querySelectorAll('p')]; for (let k = 0; k < 6; k++) ps.forEach(p => ed.append(p.cloneNode(true))); ed.dispatchEvent(new Event('input', { bubbles: true })); })()"); await page.wait_for_timeout(600)
      g0 = await page.evaluate(GEO)
      await page.evaluate("scrollTo(0, 2400)"); await page.wait_for_timeout(500)
      g = await page.evaluate(GEO); print("   ", tag, {k: (v if not isinstance(v, dict) else [v['top'], v['bottom']]) for k, v in g.items()})
      check(f"{tag} the page has scrolled", g["y"] >= 2000 and g["view"] == "edit")
      check(f"{tag} the tabs stay in view", g["tabs"]["shown"] and 0 <= g["tabs"]["top"] < 260 and g["tabs"]["bg"] not in ("rgba(0, 0, 0, 0)", "transparent"))
      check(f"{tag} the formatting bar sits right under them", g["tools"]["top"] >= g["tabs"]["bottom"] and g["tools"]["top"] - g["tabs"]["bottom"] <= 12 and g["tools"]["bottom"] < h * 0.6)
      if w >= 1100:
        check(f"{tag} the sermon bar stays in view above the tabs", g["bar"]["shown"] and g["bar"]["top"] >= -20 and g["bar"]["bottom"] <= g["tabs"]["top"] + 1 and g["bar"]["bg"] not in ("rgba(0, 0, 0, 0)", "transparent"))
      if w >= 1100: check(f"{tag} with the sermon's name showing", g["title"]["shown"] and g["title"]["top"] >= 0)
      elif w > 700: check(f"{tag} under the app header, which stays too", g["header"]["top"] == 0 and abs(g["tabs"]["top"] - g["header"]["bottom"]) <= 1)
      else: check(f"{tag} at the top of the screen", g["tabs"]["top"] == 0)
      if g["side"] is not None and w >= 1100: check(f"{tag} the side column hangs below the dock", g["side"] >= g["tabs"]["bottom"])
      check(f"{tag} the manuscript still has room under it", g["under"] >= 2 and h - g["tools"]["bottom"] > h * 0.4)
      check(f"{tag} no sideways scroll", g["sw"] <= w)
      await page.screenshot(path=str(OUT / f"dock_{tag}.png"))
      # other tabs are left as they were
      await page.evaluate("scrollTo(0, 0)"); await page.click("#sub-details"); await page.wait_for_timeout(400)
      pos = await page.evaluate("[getComputedStyle(document.querySelector('#subtabs')).position, getComputedStyle(document.documentElement).getPropertyValue('--sb-h').trim()]")
      check(f"{tag} Details does not dock {pos}", pos[0] != "sticky" and pos[1] in ("0px", ""))
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
