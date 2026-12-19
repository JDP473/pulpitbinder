"""Sermon outline slide: choose the whole sermon or one section, and tick the lines under it. It starts on the section the
slide is being made in, with everything down to the next heading of that level ticked."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
INIT = "window.claude = { use: async () => null };"
# three main points, each with points under it; the highlight is in the words under the second point's second line
DOC = """() => { const ed = document.querySelector('#editor'), h = (t, x) => `<${t}>${x}</${t}>`, p = x => h('p', x + ' has a few plain words under it for the test.');
  ed.innerHTML = h('h2', 'First main point') + p('Opening') + h('h3', 'First under one') + p('Alpha') + h('h3', 'Second under one') + p('Beta')
    + h('h2', 'Second main point') + p('Middle') + h('h3', 'First under two') + p('Gamma') + h('h3', 'Second under two') + p('Target words here') + h('h3', 'Third under two') + p('Delta')
    + h('h2', 'Third main point') + p('Closing');
  ed.dispatchEvent(new InputEvent('input', { bubbles: true })); }"""
SEL = """() => { const ed = document.querySelector('#editor'), pp = [...ed.querySelectorAll('p')].find(p => p.textContent.startsWith('Target words')), t = pp.firstChild, r = document.createRange();
  r.setStart(t, 0); r.setEnd(t, 17); pp.scrollIntoView({ block: 'center' }); ed.focus(); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }"""
STATE = """() => { const q = s => document.querySelector(s), sec = q('#mk-f-sec'); return { sec: sec ? sec.options[sec.selectedIndex].textContent.trim() : null, secs: sec ? [...sec.options].map(o => o.textContent.trim()) : [],
  ticks: [...document.querySelectorAll('#mk-f-pick .mk-check')].map(l => (l.querySelector('input').checked ? '[x] ' : '[ ] ') + l.textContent.trim()),
  title: q('#mk-f-ttl').value, list: q('#mk-f-list').value.split('\\n'), on: q('#mk-f-on').options[q('#mk-f-on').selectedIndex].textContent,
  slide: [...document.querySelectorAll('#mk-preview .mk-oi')].map(e => (e.classList.contains('off') ? '' : '*') + (e.classList.contains('in1') ? '>' : '') + e.textContent) }; }"""
async def main():
  bad = 0
  def check(tag, what, ok, extra=""):
    nonlocal bad; bad += not ok; print("ok  " if ok else "FAIL", tag, what, "" if ok else extra)
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, scheme in [(1400, "light"), (1100, "dark"), (390, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": 900}, color_scheme=scheme); await ctx.add_init_script(INIT)
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        u = r.request.url
        if u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#edit"); await page.wait_for_timeout(1200)
      await page.evaluate(DOC); await page.wait_for_timeout(900)
      await page.evaluate(SEL); await page.wait_for_timeout(400)
      await page.click("#btn-make-slide"); await page.wait_for_timeout(200)
      await page.click("#mk-kinds button:has-text('Sermon outline')"); await page.wait_for_timeout(300)
      st = await page.evaluate(STATE)
      check(tag, "starts on the section we are in", st["sec"] == "II. Second main point" and st["title"] == "II. Second main point", str(st))
      check(tag, "sections offered", st["secs"] == ["The whole sermon", "I. First main point", "II. Second main point"], str(st["secs"]))
      check(tag, "its points are ticked, down to the next main point", st["ticks"] == ["[x] A. First under two", "[x] B. Second under two", "[x] C. Third under two"] and st["list"] == ["A. First under two", "B. Second under two", "C. Third under two"], str(st))
      check(tag, "the point reached is the one the highlight is under", st["on"] == "B. Second under two" and st["slide"] == ["A.First under two", "*B.Second under two", "C.Third under two"], str(st))
      await page.screenshot(path=str(OUT / f"outlineslide_section_{tag}.png"))
      # untick one
      await page.click("#mk-f-pick .mk-check:has-text('Third under two')"); await page.wait_for_timeout(200)
      st = await page.evaluate(STATE)
      check(tag, "unticking a line takes it off", st["list"] == ["A. First under two", "B. Second under two"] and len(st["slide"]) == 2 and st["on"] == "B. Second under two", str(st))
      check(tag, "the tick box keeps the keyboard", await page.evaluate("document.activeElement.type === 'checkbox'"))
      # another section
      await page.select_option("#mk-f-sec", label="I. First main point"); await page.wait_for_timeout(200)
      st = await page.evaluate(STATE)
      check(tag, "another section brings its own points", st["title"] == "I. First main point" and st["list"] == ["A. First under one", "B. Second under one"] and st["on"].startswith("None"), str(st))
      # the whole sermon: main points, with the one we are in standing out; a point under it can be ticked and sits in under it
      await page.select_option("#mk-f-sec", "all"); await page.wait_for_timeout(200)
      st = await page.evaluate(STATE)
      check(tag, "the whole sermon shows the main points", st["list"] == ["I. First main point", "II. Second main point", "III. Third main point"] and st["on"] == "II. Second main point" and len(st["ticks"]) == 8, str(st))
      await page.click("#mk-f-pick .mk-check:has-text('Second under two')"); await page.wait_for_timeout(200)
      st = await page.evaluate(STATE)
      check(tag, "a ticked point under a main point is set in", st["list"] == ["I. First main point", "II. Second main point", "    B. Second under two", "III. Third main point"] and st["slide"][2] == "*>B.Second under two", str(st))
      await page.screenshot(path=str(OUT / f"outlineslide_whole_{tag}.png"))
      await page.click("#mk-add"); await page.wait_for_timeout(500)
      sl = await page.evaluate("(() => { const s = S.slides.find(s => s.made === 'outline'); return s && { items: s.items, ind: s.ind, on: s.on, title: s.title }; })()")
      check(tag, "the slide is saved that way", bool(sl) and sl["ind"] == [0, 0, 1, 0] and sl["on"] == 2 and len(sl["items"]) == 4, str(sl))
      # open it again from the Slides tab: its lines are kept as saved until a section is chosen
      await page.evaluate("document.querySelector('#sub-slides').click()"); await page.wait_for_timeout(600)
      i = await page.evaluate("S.slides.findIndex(s => s.made === 'outline')")
      await page.click(f"#sl-grid .sl-card[data-i='{i}'] .sl-act .btn"); await page.wait_for_timeout(400)
      st = await page.evaluate(STATE)
      check(tag, "editing keeps the saved lines", st["sec"] == "As this slide was saved" and st["list"][2] == "    B. Second under two" and st["ticks"] == [] and st["on"] == "B. Second under two", str(st))
      await page.select_option("#mk-f-sec", label="II. Second main point"); await page.wait_for_timeout(200)
      st = await page.evaluate(STATE)
      check(tag, "and a section can be chosen again", len(st["ticks"]) == 3 and st["title"] == "II. Second main point", str(st))
      await page.screenshot(path=str(OUT / f"outlineslide_edit_{tag}.png"))
      sw = await page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
      check(tag, "no sideways scroll, no errors", sw[0] <= sw[1] and not errs, str(sw) + str(errs[:2]))
      await ctx.close()
    await b.close()
  print("ALL OK" if not bad else f"{bad} FAILED"); raise SystemExit(1 if bad else 0)
asyncio.run(main())
