"""Present: Previous and Next are large and on a row of their own, larger still on a wide or touch screen, and the Resend slide
button is there only while the live view is on."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { setView, lv, liveRender, liveResend });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
BOX = """(() => { const r = q => { const e = document.querySelector(q), b = e.getBoundingClientRect(); return { x: Math.round(b.left), y: Math.round(b.top), w: Math.round(b.width), h: Math.round(b.height), shown: !e.hidden && b.width > 0, size: parseFloat(getComputedStyle(e).fontSize) }; };
  const c = document.querySelector('#view-present .controls').getBoundingClientRect();
  return { prev: r('#btn-prev'), next: r('#btn-next'), live: r('#btn-live'), resend: r('#btn-resend'), up: r('#btn-font-up'), row: Math.round(c.width), right: Math.round(c.right), wide: document.documentElement.scrollWidth, win: innerWidth }; })()"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    #            width height scheme touch  at least this tall
    for w, h, scheme, touch, tall in [(390, 780, "dark", True, 52), (820, 1100, "light", True, 52), (1400, 850, "light", False, 56), (1180, 820, "dark", True, 64), (1920, 1080, "dark", False, 64)]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=touch, is_mobile=touch); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
      await page.evaluate("setView('present')"); await page.wait_for_timeout(500)
      m = await page.evaluate(BOX)
      check(f"{tag} Previous and Next are {m['prev']['h']} and {m['next']['h']} pixels tall (at least {tall}), in {m['next']['size']:.0f} pixel type", m["prev"]["h"] >= tall and m["next"]["h"] >= tall and m["next"]["size"] >= 16)
      check(f"{tag} they share a row and fill it, Next the wider or as wide ({m['prev']['w']} and {m['next']['w']} of {m['row']})", m["prev"]["y"] == m["next"]["y"] and m["next"]["w"] >= m["prev"]["w"] and m["prev"]["w"] + m["next"]["w"] >= m["row"] * 0.9)
      check(f"{tag} everything else sits under them", m["up"]["y"] >= m["next"]["y"] + m["next"]["h"] and m["live"]["y"] >= m["next"]["y"] + m["next"]["h"])
      check(f"{tag} with the live view off there is no Resend button", not m["resend"]["shown"])
      await page.screenshot(path=str(OUT / f"presentbtns_{tag}.png"))
      await page.evaluate("lv.on = true; liveRender()"); await page.wait_for_timeout(200); m = await page.evaluate(BOX)
      check(f"{tag} with it on, Resend slide is beside the live view button, inside the controls ({m['resend']['w']} by {m['resend']['h']})", m["resend"]["shown"] and m["resend"]["h"] >= 30 and m["resend"]["x"] + m["resend"]["w"] <= m["right"] + 1 and m["live"]["x"] + m["live"]["w"] <= m["right"] + 1)
      check(f"{tag} Previous and Next are still on their own row and nothing scrolls sideways", m["prev"]["y"] == m["next"]["y"] and m["resend"]["y"] >= m["next"]["y"] + m["next"]["h"] and m["wide"] <= m["win"])
      await page.screenshot(path=str(OUT / f"presentbtns_live_{tag}.png"))
      await page.evaluate("lv.on = false; liveRender()")
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
