"""Present starts on the first slide when scrolled to the top, and scrolling comes to every slide in order, one at a time."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { setView }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
VERSES = "20 The first line of a sample passage for the test. 21 A second line follows it, a little longer than the first one was. 22 The third line is short."
CUR = "+document.querySelector('#cur-slide').dataset.idx"
LINE = "(() => { const ms = document.querySelector('#manuscript'), d = document.createElement('div'); d.style.cssText = 'position:sticky;height:0;top:var(--read-line,35%)'; ms.prepend(d); const y = d.getBoundingClientRect().top; d.remove(); const s0 = document.querySelector('#sec-0').getBoundingClientRect(); return { line: Math.round(y), want: Math.round(ms.getBoundingClientRect().top + ms.clientHeight * 0.35), secTop: Math.round(s0.top), secBottom: Math.round(s0.bottom), scroll: ms.scrollTop }; })()"
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, h, scheme in [(1400, 850, "light"), (1800, 1170, "dark"), (390, 780, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200); await page.click("#sub-edit"); await page.wait_for_timeout(300)
      # a heading and a one-verse-a-slide passage at the very top, ahead of the sermon's own slides: the heading's part of the
      # manuscript then carries the opening slides and the passage's, as a Scripture reading at the start of a sermon does
      await page.evaluate("""() => { const ed = document.querySelector('#editor'), h = document.createElement('h2'); h.textContent = 'Scripture Reading'; const p = document.createElement('p'); p.textContent = 'x'; ed.prepend(h, p);
        const r = document.createRange(); r.selectNodeContents(p); const s = getSelection(); s.removeAllRanges(); s.addRange(r); ed.focus(); }""")
      await page.keyboard.type("Jude 1:20-22"); await page.keyboard.press("Tab")
      await page.wait_for_selector("#editor .pb-scripture .pb-sc-err", timeout=8000)
      await page.click("#editor .pb-scripture [data-act=paste]"); await page.fill("#editor .pb-scripture textarea", VERSES)
      await page.click("#editor .pb-scripture .pb-sc-paste + p button"); await page.wait_for_timeout(700)
      await page.click("#editor .pb-scripture .pb-sc-sl-btn"); await page.wait_for_timeout(200); await page.click("#editor .pb-scripture [data-act=slmore]"); await page.wait_for_timeout(400)
      await page.evaluate("[...document.querySelectorAll('.mk-kind')].find(b => /Scrolling passage/.test(b.textContent)).click()"); await page.wait_for_timeout(400)
      await page.select_option("#mk-f-per", "1"); await page.wait_for_timeout(200); await page.click("#mk-add"); await page.wait_for_timeout(700)
      total = await page.evaluate("S.slides.length")
      await page.evaluate("setView('present')"); await page.wait_for_timeout(900)
      first = await page.evaluate("[...document.querySelectorAll('#sec-0 .cues .cue')].map(c => c.textContent)")
      g = await page.evaluate(LINE); cur0 = await page.evaluate(CUR)
      print("   ", tag, "first part brings up", first, g)
      check(f"{tag} scrolled to the top, Present is on slide 1", g["scroll"] == 0 and cur0 == 0)
      check(f"{tag} the line rests at the start of the first part of the manuscript", abs(g["line"] - g["want"]) <= 3 and g["secTop"] <= g["line"] <= g["secTop"] + 40)
      await page.screenshot(path=str(OUT / f"presentstart_{tag}.png"))
      # one turn of the wheel at a time, top to bottom: every slide, in order, none passed over
      box = await page.evaluate("(() => { const r = document.querySelector('#manuscript').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
      await page.mouse.move(box[0], box[1]); seen = [cur0]
      for _ in range(400):
        await page.mouse.wheel(0, 100); await page.wait_for_timeout(90)
        c = await page.evaluate(CUR)
        if c != seen[-1]: seen.append(c)
        if await page.evaluate("(() => { const m = document.querySelector('#manuscript'); return m.scrollTop + m.clientHeight >= m.scrollHeight - 2; })()"): break
      check(f"{tag} the wheel comes to all {total} slides in order {seen}", seen == list(range(total)))
      # Next from the top steps through the opening slides one at a time, and a small scroll afterward stays put
      await page.evaluate("document.querySelector('#manuscript').scrollTop = 0"); await page.wait_for_timeout(500)
      nx = [await page.evaluate(CUR)]
      for _ in range(2):
        await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(1400); nx.append(await page.evaluate(CUR))
      await page.mouse.wheel(0, 15); await page.wait_for_timeout(300); nx.append(await page.evaluate(CUR))
      check(f"{tag} Next steps one slide at a time and a nudge of the wheel keeps its place {nx}", nx == [0, 1, 2, 2])
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
