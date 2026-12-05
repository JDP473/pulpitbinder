"""While a finger is on the manuscript in Present, its scrolling area is held still, whatever changes around it; what was held
back is done once the scroll is over. (An iPad lets go of a drag when the area being scrolled changes under the finger.)"""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { setView });\n})();")
GEO = "(() => { const ms = document.querySelector('#manuscript'), cs = getComputedStyle(ms); return { h: ms.offsetHeight, top: Math.round(ms.getBoundingClientRect().top), pad: Math.round(parseFloat(cs.paddingTop) + (ms.querySelector('.ms-lead') ? ms.querySelector('.ms-lead').offsetHeight : 0)), want: Math.round(ms.clientHeight * 0.35) - 12, fits: Math.round(ms.getBoundingClientRect().bottom) <= innerHeight, sh: ms.scrollHeight, style: ms.style.height }; })()"
TOUCH = """t => { const ms = document.querySelector('#manuscript'), r = ms.getBoundingClientRect(); const pt = new Touch({ identifier: 1, target: ms, clientX: r.left + 80, clientY: r.top + 200 });
  ms.dispatchEvent(new TouchEvent(t, { bubbles: true, cancelable: true, touches: t === 'touchstart' ? [pt] : [], targetTouches: t === 'touchstart' ? [pt] : [], changedTouches: [pt] })); }"""
GROW = "n => { const sl = document.querySelector('#cur-slide .slide'); sl.style.aspectRatio = n ? '1' : '16 / 9'; }"   # a slide of another shape arrives
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, h, name in [(820, 1180, "iPad upright"), (1180, 820, "iPad on its side"), (390, 780, "phone")]:
      ctx = await b.new_context(viewport={"width": w, "height": h}, has_touch=True, color_scheme="dark"); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
      await page.evaluate("setView('present')"); await page.wait_for_timeout(900)
      g0 = await page.evaluate(GEO)
      # with no finger down, a change around the manuscript is taken in at once
      await page.evaluate(GROW, 90); await page.wait_for_timeout(600); g1 = await page.evaluate(GEO)
      moves = g1["h"] != g0["h"] or g1["top"] != g0["top"]
      print("   ", name, "at rest", g0, "after the stage grows", g1)
      check(f"{name}: with no finger down the room above follows the new size, and the manuscript still fits the screen", abs(g1["pad"] - g1["want"]) <= 1 and g1["fits"] and g0["fits"])
      await page.evaluate(GROW, 0); await page.wait_for_timeout(600); g2 = await page.evaluate(GEO)
      # finger down, then the same change: the scrolling area keeps its size and its padding
      await page.evaluate(TOUCH, "touchstart"); await page.evaluate("document.querySelector('#manuscript').scrollTop = 300"); await page.wait_for_timeout(100)
      await page.evaluate(GROW, 90); await page.wait_for_timeout(300); g3 = await page.evaluate(GEO)
      check(f"{name}: with a finger down the scrolling area keeps its height, padding, and length {g3}", g3["h"] == g2["h"] and g3["pad"] == g2["pad"] and g3["sh"] == g2["sh"] and g3["style"] != "")
      # still held through the glide after the finger lifts, then caught up
      await page.evaluate(TOUCH, "touchend"); await page.evaluate("document.querySelector('#manuscript').scrollTop = 340"); await page.wait_for_timeout(200); g4 = await page.evaluate(GEO)
      check(f"{name}: it stays held while the scroll glides on", g4["h"] == g2["h"] and g4["style"] != "")
      await page.wait_for_timeout(700); g5 = await page.evaluate(GEO)
      check(f"{name}: once the scroll is over it catches up {g5}", g5["style"] == "" and abs(g5["pad"] - g5["want"]) <= 1 and g5["fits"] and (not moves or g5["h"] == g1["h"]))
      check(f"{name}: no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{name}: no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
