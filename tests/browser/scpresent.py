"""In Present, a Scripture section with several slides is laid out one slide's verses at a time, and scrolling comes to every slide in turn."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { setView }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
# generic words, not Bible text
VERSES = "20 The first line of a sample passage for the test. 21 A second line follows it, a little longer than the first one was. 22 The third line is short. 23 Here the fourth line carries the thought a step further along. 24 A fifth line comes next in order. 25 The sixth line turns toward the close of the sample. 26 Seventh, a line that is nearly the last of them. 27 And the eighth line ends the sample passage."
CUR = "+document.querySelector('#cur-slide').dataset.idx"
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
      # a Scripture section in the middle of the manuscript; its text is pasted, and its passage slides make themselves
      await page.evaluate("""() => { const ps = [...document.querySelectorAll('#editor p')].filter(p => p.textContent.trim().length > 40), p = ps[Math.min(2, ps.length - 1)]; const r = document.createRange(); r.selectNodeContents(p); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.querySelector('#editor').focus(); }""")
      await page.keyboard.type(" Jude 1:20-27"); await page.keyboard.press("Tab")
      await page.wait_for_selector("#editor .pb-scripture .pb-sc-err", timeout=8000)
      await page.click("#editor .pb-scripture [data-act=paste]"); await page.fill("#editor .pb-scripture textarea", VERSES)
      await page.click("#editor .pb-scripture .pb-sc-paste + p button"); await page.wait_for_timeout(600)
      own = await page.evaluate("S.slides.map((s, i) => s.sc ? i : -1).filter(i => i >= 0)")
      check(f"{tag} the section made four passage slides {own}", len(own) == 4)
      await page.evaluate("setView('present')"); await page.wait_for_timeout(700)
      chunks = await page.evaluate("[...document.querySelectorAll('#manuscript .sc-chunk')].map(c => ({ h: Math.round(c.getBoundingClientRect().height), n: c.querySelectorAll('.vn').length, t: c.querySelector('.sc-chunk-n').textContent }))")
      check(f"{tag} Present lays it out one slide's verses at a time {chunks}", len(chunks) == 4 and all(c["n"] == 2 and c["h"] >= 150 for c in chunks))
      text = await page.evaluate("document.querySelector('#manuscript .pb-sc-body').textContent")
      check(f"{tag} every verse is still there to read", all(x in text for x in ["first line", "fourth line", "eighth line"]))
      # one turn of the wheel at a time, from above the section to below it: every slide comes up, none is passed over
      box = await page.evaluate("(() => { const r = document.querySelector('#manuscript').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
      await page.evaluate("document.querySelector('#manuscript').scrollTop = 0"); await page.wait_for_timeout(300)
      await page.mouse.move(box[0], box[1]); seen = [await page.evaluate(CUR)]
      for _ in range(60):
        await page.mouse.wheel(0, 100); await page.wait_for_timeout(140)
        c = await page.evaluate(CUR)
        if c != seen[-1]: seen.append(c)
        if c > own[-1]: break
      got = [x for x in seen if x in own]
      check(f"{tag} the wheel stops on every passage slide {seen}", got == own and all(b2 - a <= 1 for a, b2 in zip(seen, seen[1:]) if a in own or b2 in own))
      # and back up again
      back = [await page.evaluate(CUR)]
      for _ in range(60):
        await page.mouse.wheel(0, -100); await page.wait_for_timeout(140)
        c = await page.evaluate(CUR)
        if c != back[-1]: back.append(c)
        if c < own[0]: break
      check(f"{tag} and on every one going back {back}", [x for x in back if x in own] == own[::-1])
      # the block under the reading line is the slide on screen
      await page.evaluate("(() => { const ms = document.querySelector('#manuscript'), c = document.querySelectorAll('#manuscript .sc-chunk')[2]; ms.scrollTop += c.getBoundingClientRect().top - (ms.getBoundingClientRect().top + ms.clientHeight * 0.35) + 30; })()"); await page.wait_for_timeout(400)
      on = await page.evaluate("({ cur: " + CUR + ", on: [...document.querySelectorAll('#manuscript .sc-chunk')].findIndex(c => c.classList.contains('on')) })")
      check(f"{tag} the third block at the line shows the third slide {on}", on["cur"] == own[2] and on["on"] == 2)
      ln = await page.evaluate("(() => { const ms = document.querySelector('#manuscript'), d = document.createElement('div'); d.style.cssText = 'position:sticky;height:0;top:var(--read-line,35%)'; ms.prepend(d); const y = d.getBoundingClientRect().top - ms.getBoundingClientRect().top; d.remove(); return [Math.round(y), Math.round(ms.clientHeight * 0.35)]; })()")
      check(f"{tag} the dashed line is drawn where the slides change {ln}", abs(ln[0] - ln[1]) <= 3)
      await page.screenshot(path=str(OUT / f"scpresent_{tag}.png"))
      # Next brings the next block to the line, so a small scroll afterward does not snap back
      await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(1500)
      at = await page.evaluate("(() => { const ms = document.querySelector('#manuscript'), c = document.querySelector('#manuscript .sc-chunk.on'), line = ms.getBoundingClientRect().top + ms.clientHeight * 0.35, r = c.getBoundingClientRect(); return { cur: " + CUR + ", inside: r.top <= line && r.bottom > line }; })()")
      await page.mouse.wheel(0, 20); await page.wait_for_timeout(300)
      check(f"{tag} Next moves to the fourth block and it stays {at}", at["cur"] == own[3] and at["inside"] and await page.evaluate(CUR) == own[3])
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
