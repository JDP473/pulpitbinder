"""A Scripture section's Slides menu: change its slides between individual and scrolling, and delete them, from the section."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { closePicker }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
VERSES = "20 The first line of a sample passage for the test. 21 A second line follows it, a little longer than the first one was. 22 The third line is short. 23 Here the fourth line carries the thought a step further along. 24 A fifth line comes next in order. 25 The sixth line turns toward the close of the sample. 26 Seventh, a line that is nearly the last of them. 27 And the eighth line ends the sample passage."
SEC = "#editor .pb-scripture"
MINE = "(() => { const id = document.querySelector('#editor .pb-scripture').dataset.id; return S.slides.filter(s => s.sc && s.sc.id === id).map(s => s.look === 'context' ? 'scroll' : 'plain'); })()"
PANEL = "(() => { const p = document.querySelector('#editor .pb-sc-sl-panel'); return { btn: document.querySelector('#editor .pb-sc-sl-btn').textContent, open: !!p, hint: p ? p.querySelector('.pb-sc-stk-hint').textContent : '', on: p ? [...p.querySelectorAll('[role=radio]')].filter(b => b.getAttribute('aria-checked') === 'true').map(b => b.dataset.k).join() : '', del: p && p.querySelector('[data-act=sldelete]') ? p.querySelector('[data-act=sldelete]').textContent : '' }; })()"
CUES = "[...document.querySelectorAll('#editor .pb-slide')].every(c => { const n = +c.dataset.n || 0, k = +c.dataset.k || 1; return !n || n + k - 1 <= S.slides.length; })"
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, h, scheme in [(1400, 850, "light"), (1400, 850, "dark"), (390, 780, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200); await page.click("#sub-edit"); await page.wait_for_timeout(300)
      await page.evaluate("""() => { const ps = [...document.querySelectorAll('#editor p')].filter(p => p.textContent.trim().length > 40), p = ps[Math.min(2, ps.length - 1)]; const r = document.createRange(); r.selectNodeContents(p); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.querySelector('#editor').focus(); }""")
      await page.keyboard.type(" Jude 1:20-27"); await page.keyboard.press("Tab")
      await page.wait_for_selector(SEC + " .pb-sc-err", timeout=8000)
      before = await page.evaluate("document.querySelector('#editor .pb-sc-sl-btn').textContent")
      await page.click(SEC + " [data-act=paste]"); await page.fill(SEC + " textarea", VERSES)
      await page.click(SEC + " .pb-sc-paste + p button"); await page.wait_for_timeout(700)
      n0 = await page.evaluate("S.slides.length"); st = await page.evaluate(PANEL)
      check(f"{tag} the button counts the slides made for the section ({before!r} -> {st['btn']!r})", before.startswith("+ Slides") and st["btn"].startswith("Slides · 4") and await page.evaluate(MINE) == ["plain"] * 4)
      await page.evaluate("document.querySelector('#editor .pb-scripture').scrollIntoView({ block: 'center' })")
      await page.click(SEC + " .pb-sc-sl-btn"); await page.wait_for_timeout(300); st = await page.evaluate(PANEL)
      check(f"{tag} the menu shows what the section has {st}", st["open"] and st["on"] == "plain" and "4 slides, individual" in st["hint"] and "4" in st["del"])
      await page.screenshot(path=str(OUT / f"scmenu_{tag}.png"))
      # to scrolling, in one click
      await page.click(SEC + " [data-k=scroll]"); await page.wait_for_timeout(700); st = await page.evaluate(PANEL)
      check(f"{tag} one click makes them scrolling {st['hint']!r}", await page.evaluate(MINE) == ["scroll"] * 4 and st["on"] == "scroll" and "scrolling" in st["hint"] and await page.evaluate("S.slides.length") == n0 and await page.evaluate(CUES))
      await page.click(SEC + " [data-act=slmore]"); await page.wait_for_timeout(500)
      mk = await page.evaluate("({ open: !document.querySelector('#mk-modal').hidden, kind: document.querySelector('#mk-kind-title').textContent, to: !!document.querySelector('#mk-f-to') })")
      check(f"{tag} the choices button opens the whole set {mk}", mk == {"open": True, "kind": "Scrolling passage", "to": True})
      await page.evaluate("closePicker()"); await page.wait_for_timeout(400)
      # and back to individual slides
      await page.click(SEC + " [data-k=plain]"); await page.wait_for_timeout(700); st = await page.evaluate(PANEL)
      check(f"{tag} and one click makes them individual again", await page.evaluate(MINE) == ["plain"] * 4 and st["on"] == "plain" and await page.evaluate("S.slides.length") == n0)
      # delete them all from here
      await page.click(SEC + " [data-act=sldelete]"); await page.wait_for_timeout(700); st = await page.evaluate(PANEL)
      check(f"{tag} Delete removes every slide of the section {st}", await page.evaluate(MINE) == [] and await page.evaluate("S.slides.length") == n0 - 4 and st["btn"].startswith("+ Slides") and "no slides" in st["hint"] and st["del"] == "" and await page.evaluate(CUES))
      check(f"{tag} the passage itself is untouched", "eighth line" in await page.evaluate("document.querySelector('#editor .pb-sc-body').textContent"))
      await page.screenshot(path=str(OUT / f"scmenu_empty_{tag}.png"))
      await page.evaluate("document.querySelector('#ed-toolbar [data-cmd=undo]').click()"); await page.wait_for_timeout(700)
      check(f"{tag} Undo brings them back, and the count with them", await page.evaluate(MINE) == ["plain"] * 4 and (await page.evaluate("document.querySelector('#editor .pb-sc-sl-btn').textContent")).startswith("Slides · 4"))
      # the × on the section removes the section and its slides together, and Undo brings both back
      nA = await page.evaluate("S.slides.length")
      await page.click(SEC + " [data-act=remove]"); await page.wait_for_timeout(700)
      gone = await page.evaluate("({ sec: document.querySelectorAll('#editor .pb-scripture').length, n: S.slides.length, orphans: S.slides.filter(s => s.sc).length })")
      check(f"{tag} × removes the section and its four slides {gone}", gone == {"sec": 0, "n": nA - 4, "orphans": 0} and await page.evaluate(CUES))
      await page.evaluate("document.querySelector('#ed-toolbar [data-cmd=undo]').click()"); await page.wait_for_timeout(700)
      check(f"{tag} Undo brings the section and its slides back", await page.evaluate("document.querySelectorAll('#editor .pb-scripture').length") == 1 and await page.evaluate(MINE) == ["plain"] * 4 and await page.evaluate("S.slides.length") == nA)
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
