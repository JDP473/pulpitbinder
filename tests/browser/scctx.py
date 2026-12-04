"""Passage slides in context: the verses in view at full strength, their neighbors dimmed, scrolling from slide to slide in Present."""
import asyncio, pathlib, base64, io, zipfile
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { openPicker, deckEdited, setView }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
JSZIP = open(ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
INIT = """window.__saved = null;
window.claude = { use: async n => n === 'downloads' ? { save: async o => { const b = o.data; window.__saved = { b64: await new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result.split(',')[1]); f.readAsDataURL(b); }) }; } } : null };"""
# generic words, not Bible text
PICK = """(() => { const lines = ['The first line of a sample passage for the test.', 'A second line follows it, a little longer than the first one was.', 'The third line is short.', 'Here the fourth line carries the thought a step further along.', 'A fifth line comes next in order.', 'The sixth line turns toward the close of the sample.', 'Seventh, a line that is nearly the last of them.', 'And the eighth line ends the sample passage.'];
  const t = lines.map((l, i) => `{{${i + 1}}} ${l} `).join('').trim(), d = { id: 'tctx', ref: 'Sample 1:1-8', ver: 'ESV', texts: { ESV: { t, s: 'typed' } } };
  openPicker({ kind: 'scripture', d, ref: d.ref, ver: d.ver, tokens: t, text: t.replace(/\\{\\{\\d+\\}\\}\\s*/g, ''), target: document.querySelector('#editor p') }); })()"""
STATE = """(() => { const box = document.querySelector('#cur-slide .slide'), col = box && box.querySelector('.ctx-col'); if (!col) return null;
  const a = box.getBoundingClientRect(), on = [...col.querySelectorAll('.cu.on')], top = on[0].getBoundingClientRect().top, bot = on[on.length - 1].getBoundingClientRect().bottom;
  return { keys: on.map(e => e.dataset.k).join(','), off: Math.round(((top + bot) / 2 - (a.top + a.height / 2)) / a.height * 1000) / 1000, y: new DOMMatrix(getComputedStyle(col).transform).m42 / a.width,
    dim: +getComputedStyle(col.querySelector('.cu:not(.on)')).opacity, lit: +getComputedStyle(on[0]).opacity, n: col.children.length, anim: col.classList.contains('anim') }; })()"""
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
      await page.click("#sub-edit"); await page.wait_for_timeout(300)
      # the passage maker: plain unless you choose the context style
      await page.evaluate(PICK); await page.wait_for_timeout(300)
      # Scrolling passage is a kind of its own, with a text size you can set
      await page.evaluate("[...document.querySelectorAll('.mk-kind')].find(b => /Scrolling passage/.test(b.textContent)).click()"); await page.wait_for_timeout(400)
      FS = "parseFloat(getComputedStyle(document.querySelector('#mk-preview .ctx-col')).fontSize)"
      sc0 = await page.evaluate("({ title: document.querySelector('#mk-kind-title').textContent, look: !!document.querySelector('#mk-f-look'), ctx: !!document.querySelector('#mk-preview .ctx-col'), from: !!document.querySelector('#mk-f-from'), zoom: document.querySelector('#mk-f-zoom').value })")
      f0 = await page.evaluate(FS)
      await page.evaluate("(() => { const z = document.querySelector('#mk-f-zoom'); z.value = '150'; z.dispatchEvent(new Event('input', { bubbles: true })); })()"); await page.wait_for_timeout(400)
      f1 = await page.evaluate(FS); lbl = await page.evaluate("document.querySelector('label[for=mk-f-zoom]').textContent")
      off = await page.evaluate("(() => { const s = document.querySelector('#mk-preview .slide'), a = s.getBoundingClientRect(), on = [...s.querySelectorAll('.cu.on')], t = on[0].getBoundingClientRect().top, b2 = on[on.length - 1].getBoundingClientRect().bottom; return Math.abs((t + b2) / 2 - (a.top + a.height / 2)) / a.height; })()")
      check(f"{tag} Scrolling passage opens in context with no Style list {sc0}", sc0["title"] == "Scrolling passage" and not sc0["look"] and sc0["ctx"] and sc0["from"] and sc0["zoom"] == "100")
      check(f"{tag} text size 150% enlarges it and keeps the verses centered ({f0:.1f} -> {f1:.1f}, {lbl})", abs(f1 / f0 - 1.5) < 0.03 and "150%" in lbl and off < 0.02)
      await page.screenshot(path=str(OUT / f"scctx_scrollkind_{tag}.png"))
      await page.click("#mk-back"); await page.wait_for_timeout(300)
      await page.evaluate("[...document.querySelectorAll('.mk-kind')].find(b => /Passage/.test(b.textContent)).click()"); await page.wait_for_timeout(400)
      PF = "parseFloat(getComputedStyle(document.querySelector('#mk-preview .mk-text')).fontSize)"
      p0 = await page.evaluate(PF)
      await page.evaluate("(() => { const z = document.querySelector('#mk-f-zoom'); z.value = '80'; z.dispatchEvent(new Event('input', { bubbles: true })); })()"); await page.wait_for_timeout(300)
      p1 = await page.evaluate(PF)
      check(f"{tag} plain passage slides take the text size too ({p0:.1f} -> {p1:.1f})", abs(p1 / p0 - 0.8) < 0.03)
      await page.evaluate("(() => { const z = document.querySelector('#mk-f-zoom'); z.value = '100'; z.dispatchEvent(new Event('input', { bubbles: true })); })()"); await page.wait_for_timeout(300)
      check(f"{tag} plain is the default", await page.evaluate("document.querySelector('#mk-f-look').value") == "plain" and not await page.evaluate("!!document.querySelector('#mk-preview .ctx-col')"))
      await page.select_option("#mk-f-look", "context"); await page.wait_for_timeout(400)
      pv = await page.evaluate("(() => { const s = document.querySelector('#mk-preview .slide'), col = s.querySelector('.ctx-col'), a = s.getBoundingClientRect(), on = [...col.querySelectorAll('.cu.on')], t = on[0].getBoundingClientRect().top, b2 = on[on.length - 1].getBoundingClientRect().bottom; return { on: on.length, all: col.children.length, off: Math.abs((t + b2) / 2 - (a.top + a.height / 2)) / a.height }; })()")
      check(f"{tag} preview shows the verses in view centered, with neighbors {pv}", pv["on"] == 2 and pv["all"] > 2 and pv["off"] < 0.02)
      # the starting verse: slides begin there, and the earlier verses stay above it, dimmed
      await page.select_option("#mk-f-from", "2"); await page.wait_for_timeout(400)
      fr = await page.evaluate("(() => { const ss = [...document.querySelectorAll('#mk-preview .slide')], col = ss[0].querySelector('.ctx-col'), a = ss[0].getBoundingClientRect(), on = [...col.querySelectorAll('.cu.on')], t = on[0].getBoundingClientRect().top, b2 = on[on.length - 1].getBoundingClientRect().bottom; return { n: ss.length, keys: on.map(e => e.dataset.k).join(','), first: col.firstElementChild.dataset.k, off: Math.abs((t + b2) / 2 - (a.top + a.height / 2)) / a.height, btn: document.querySelector('#mk-add').textContent }; })()")
      check(f"{tag} starting at verse 3 gives three slides from there {fr}", fr["n"] == 3 and fr["keys"] == "1:3,1:4" and fr["first"] == "1:1" and fr["off"] < 0.02 and "3" in fr["btn"])
      await page.screenshot(path=str(OUT / f"scctx_from_{tag}.png"))
      await page.select_option("#mk-f-from", "0"); await page.wait_for_timeout(300)
      await page.screenshot(path=str(OUT / f"scctx_maker_{tag}.png"))
      await page.click("#mk-add"); await page.wait_for_timeout(500)
      sl = await page.evaluate("S.slides.filter(s => s.look === 'context').map(s => [s.made, s.look, s.ctx && s.ctx.b.length, s.ctx && s.ctx.f.map(u => u.k).join(','), s.ctx && s.ctx.a.length, s.ctx && s.ctx.size])")
      check(f"{tag} four context slides, one text size {[x[3] for x in sl]}", len(sl) == 4 and all(x[0] == "scripture" and x[1] == "context" for x in sl) and [x[3] for x in sl] == ["1:1,1:2", "1:3,1:4", "1:5,1:6", "1:7,1:8"] and len({x[5] for x in sl}) == 1 and sl[0][2] == 0 and sl[1][2] == 2 and sl[3][4] == 0 and sl[0][4] == 6 and sl[3][2] == 6)
      # every slide, still, side by side
      await page.evaluate("document.querySelector('#tb-preview').click()"); await page.wait_for_timeout(600)
      await page.screenshot(path=str(OUT / f"scctx_slides_{tag}.png")); await page.keyboard.press("Escape")
      # Present: moving on scrolls from the last verses to the next
      await page.evaluate("setView('present')"); await page.wait_for_timeout(900)
      for _ in range(80):
        st = await page.evaluate(STATE)
        if st and st["keys"] == "1:1,1:2": break
        await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(120)
      await page.wait_for_timeout(1300); st = await page.evaluate(STATE)
      check(f"{tag} first slide at rest, verses centered, neighbors dimmed {st}", st and st["keys"] == "1:1,1:2" and abs(st["off"]) < 0.02 and st["dim"] < 0.5 and st["lit"] == 1)
      for _ in range(12):
        await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(60)
        mid = await page.evaluate(STATE)
        if mid and mid["keys"] == "1:3,1:4": break
      await page.wait_for_timeout(350); mid = await page.evaluate(STATE)
      await page.screenshot(path=str(OUT / f"scctx_present_mid_{tag}.png"))
      await page.wait_for_timeout(1300); end = await page.evaluate(STATE)
      check(f"{tag} the passage is moving partway through mid={mid and mid['off']} lit={mid and mid['lit']}", mid and mid["anim"] and abs(mid["off"]) > 0.01)
      check(f"{tag} and settles on the next verses {end}", end and end["keys"] == "1:3,1:4" and abs(end["off"]) < 0.02 and not end["anim"] and end["lit"] == 1 and end["dim"] < 0.5)
      await page.screenshot(path=str(OUT / f"scctx_present_{tag}.png"))
      # a jump across the whole section still scrolls, since every verse is on every slide
      await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(1300)
      await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(1300)
      far = await page.evaluate(STATE)
      check(f"{tag} the last slide holds all eight verses {far and far['n']}", far and far["keys"] == "1:7,1:8" and far["n"] == 8 and abs(far["off"]) < 0.02)
      # moving on again before the scroll has finished carries on from where it is, with no jump
      POS = "(() => { const b = document.querySelector('#cur-slide .slide'), u = b.querySelector('.cu[data-k=\"1:5\"]'); return (u.getBoundingClientRect().top - b.getBoundingClientRect().top) / b.getBoundingClientRect().height; })()"
      await page.evaluate("document.querySelector('#btn-prev').click()"); await page.wait_for_timeout(300)
      before = await page.evaluate(POS)
      after = await page.evaluate("(() => { document.querySelector('#btn-prev').click(); return " + POS + "; })()")
      keys = await page.evaluate("[...document.querySelectorAll('#cur-slide .cu.on')].map(e => e.dataset.k).join(',')")
      await page.wait_for_timeout(1300); rest = await page.evaluate(STATE)
      check(f"{tag} a second change mid-scroll does not jump (verse 5 at {before:.3f}, then {after:.3f})", abs(after - before) < 0.03 and rest["keys"] == "1:3,1:4" and abs(rest["off"]) < 0.02)
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      # the saved PowerPoint: still, with a verse of context either side
      await page.evaluate("setView('build')"); await page.wait_for_timeout(500)
      await page.evaluate("document.querySelector('#btn-save-pptx').click()"); await page.wait_for_function("window.__saved", timeout=60000)
      raw = base64.b64decode(await page.evaluate("__saved.b64")); n2 = await page.evaluate("S.slides.findIndex(s => s.look === 'context') + 2"); x2 = zipfile.ZipFile(io.BytesIO(raw)).read(f"ppt/slides/slide{n2}.xml").decode()
      check(f"{tag} PowerPoint slide carries the verse before and after", "third line" in x2 and "second line" in x2 and "fifth line" in x2 and "seventh" not in x2.lower())
      if tag == "1400_light": open(OUT / "scctx.pptx", "wb").write(raw)
      check(f"{tag} no page errors", not errs)
      if errs: print(errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
