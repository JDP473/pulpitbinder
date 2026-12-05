"""A live view link of your own, set in Settings: every sermon presents at that one address."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { openSettings, liveUrl, liveLink }); Object.defineProperty(window, 'settingsNow', { get: () => settings }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, h, scheme in [(1400, 850, "light"), (390, 780, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
      own0 = await page.evaluate("(() => { liveLink(); return liveUrl(); })()")
      check(f"{tag} to begin, the sermon has a link of its own {own0}", own0.startswith("https://live.pettijohn.me/v/") and len(own0.rsplit('/', 1)[1]) == 12)
      async def settings_set(value):
        await page.evaluate("openSettings()"); await page.wait_for_timeout(300)
        await page.evaluate("document.querySelector('#set-tab-defaults').click()"); await page.wait_for_timeout(200)
        await page.fill("#set-live", value); await page.wait_for_timeout(150)
      await settings_set("Bridge Creek")
      now = await page.evaluate("document.querySelector('#set-live-now').textContent")
      check(f"{tag} Settings shows the link as you type {now!r}", now == "Your link will be https://live.pettijohn.me/v/bridge-creek")
      await page.evaluate("document.querySelector('#set-live').scrollIntoView({ block: 'center' })"); await page.screenshot(path=str(OUT / f"livelink_settings_{tag}.png"))
      await page.click("#settings button[type=submit]"); await page.wait_for_timeout(500)
      st = await page.evaluate("({ url: liveUrl(), code: settingsNow.live && settingsNow.live.code, secret: !!(settingsNow.live && /^[0-9a-f]{32}$/.test(settingsNow.live.secret)), stored: JSON.parse(localStorage.getItem('pb-settings')).live.code, open: !document.querySelector('#settings').hidden })")
      check(f"{tag} saved, Share live view uses it {st}", st["url"] == "https://live.pettijohn.me/v/bridge-creek" and st["code"] == "bridge-creek" and st["secret"] and st["stored"] == "bridge-creek")
      sec1 = await page.evaluate("settingsNow.live.secret")
      await page.evaluate("document.querySelector('#btn-live').click()"); await page.wait_for_timeout(400)
      dlg = await page.evaluate("({ url: document.querySelector('#lv-url').value, embed: document.querySelector('#lv-embed').value.includes('/v/bridge-creek') })")
      check(f"{tag} the Share live view box shows it {dlg}", dlg == {"url": "https://live.pettijohn.me/v/bridge-creek", "embed": True})
      await page.screenshot(path=str(OUT / f"livelink_dialog_{tag}.png")); await page.click("#lv-close"); await page.wait_for_timeout(200)
      # a whole address pasted in is understood, and the same name keeps its key
      await settings_set("https://live.pettijohn.me/v/bridge-creek"); await page.click("#settings button[type=submit]"); await page.wait_for_timeout(400)
      check(f"{tag} a pasted address is read as its name, and nothing changes", await page.evaluate("settingsNow.live.code") == "bridge-creek" and await page.evaluate("settingsNow.live.secret") == sec1)
      # too short is refused
      await settings_set("ab"); await page.click("#settings button[type=submit]"); await page.wait_for_timeout(300)
      check(f"{tag} too short a name is refused and Settings stays open", await page.evaluate("settingsNow.live.code") == "bridge-creek" and await page.evaluate("document.querySelector('#set-msg').textContent.length > 10"))
      # cleared: back to a link for each sermon
      await page.fill("#set-live", ""); await page.click("#settings button[type=submit]"); await page.wait_for_timeout(400)
      back = await page.evaluate("({ own: settingsNow.live, url: liveUrl() })")
      check(f"{tag} cleared, the sermon's own link is back {back['url']}", back["own"] is None and back["url"] == own0)
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
