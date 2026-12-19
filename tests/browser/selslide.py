"""Make slide from highlighted words: the slide cue lands at the highlighted words, never at the paragraph before them.
A highlight often starts at the end of the paragraph above (Shift+Down from the end of a line, or a drag begun in the margin)."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
INIT = "window.claude = { use: async () => null };"
# two plain paragraphs in a row, far from any cue, and a way to highlight from a given start to the middle of the second
PICK = """() => { const ed = document.querySelector('#editor'), ps = [...ed.children];
  const i = ps.findIndex((p, k) => k > 0 && p.tagName === 'P' && ps[k - 1].tagName === 'P' && p.textContent.trim().split(/\\s+/).length > 8 && ps[k - 1].textContent.trim().length > 20 && !p.querySelector('*') && !ps[k - 1].querySelector('*'));
  window.T = { a: ps[i - 1], b: ps[i], before: ps[i - 1].textContent, words: ps[i].textContent.trim().split(/\\s+/).slice(0, 5).join(' ') }; return [i, T.before.slice(0, 40), T.words]; }"""
SEL = """how => { const ed = document.querySelector('#editor'), { a, b } = T, r = document.createRange(), bt = b.firstChild, end = bt.data.indexOf(T.words) + T.words.length;
  if (how === 'prevEnd') r.setStart(a.lastChild, a.lastChild.length);          // caret at the end of the paragraph above
  else if (how === 'prevElEnd') r.setStart(a, a.childNodes.length);            // the same, as an element boundary
  else if (how === 'between') r.setStart(ed, [...ed.childNodes].indexOf(b));   // between the two paragraphs
  else if (how === 'blockStart') r.setStart(b, 0);
  else r.setStart(bt, bt.data.indexOf(T.words));
  r.setEnd(bt, end); ed.focus(); const s = getSelection(); s.removeAllRanges(); s.addRange(r); return r.toString().trim(); }"""
CHECK = """() => { const ed = document.querySelector('#editor'), kids = [...ed.children], made = S.slides.findIndex(s => s.made === 'quote'), cue = kids.find(c => c.classList.contains('pb-slide') && +c.dataset.n === made + 1);
  const nx = cue && cue.nextElementSibling, pv = cue && cue.previousElementSibling;
  return { slideText: made >= 0 ? S.slides[made].text : null, cueBefore: nx ? nx.textContent.trim().slice(0, T.words.length) : null, aboveKept: !!pv && pv.textContent === T.before, empties: kids.filter(k => k.tagName === 'P' && !k.textContent.trim() && !k.querySelector('img')).length }; }"""
async def main():
  bad = 0
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, scheme in [(1400, "light"), (390, "dark")]:
      for how in ["words", "prevEnd", "prevElEnd", "between", "blockStart"]:
        ctx = await b.new_context(viewport={"width": w, "height": 900}, color_scheme=scheme); await ctx.add_init_script(INIT)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        async def route(r):
          u = r.request.url
          if u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
          else: await r.abort()
        await page.route("**/*", route)
        await page.goto("https://x.test/#edit"); await page.wait_for_timeout(1200)
        picked = await page.evaluate(PICK); e0 = (await page.evaluate("[...document.querySelectorAll('#editor > p')].filter(k => !k.textContent.trim() && !k.querySelector('img')).length"))
        await page.evaluate("T.b.scrollIntoView({ block: 'center' })")
        sel = await page.evaluate(SEL, how); await page.wait_for_timeout(250)
        if how == "prevEnd": await page.screenshot(path=str(OUT / f"selslide_pop_{w}_{scheme}.png"))
        await page.click("#btn-make-slide"); await page.wait_for_timeout(200)
        await page.click("#mk-kinds button:has-text('Quote')"); await page.wait_for_timeout(200); await page.click("#mk-add"); await page.wait_for_timeout(400)
        r = await page.evaluate(CHECK); words = picked[2]
        ok = r["slideText"] and words in r["slideText"] and r["cueBefore"] == words and r["aboveKept"] and r["empties"] == e0 and not errs
        bad += not ok
        print("ok  " if ok else "FAIL", w, how, "| selected:", sel, "|", r, "empties before", e0, errs)
        if how == "prevEnd": await page.screenshot(path=str(OUT / f"selslide_made_{w}_{scheme}.png"))
        await ctx.close()
    # highlighting a main point's own heading: the outline slide marks that point, and the Main point slide shows it, not the point before
    for w, scheme in [(1400, "light"), (390, "dark")]:
      for kind, made in [("Sermon outline", "outline"), ("Main point", "point")]:
        ctx = await b.new_context(viewport={"width": w, "height": 900}, color_scheme=scheme); await ctx.add_init_script(INIT)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        async def route(r):
          u = r.request.url
          if u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
          else: await r.abort()
        await page.route("**/*", route)
        await page.goto("https://x.test/#edit"); await page.wait_for_timeout(1200)
        heads = await page.evaluate("""() => { const ed = document.querySelector('#editor'); let hs = [...ed.querySelectorAll(':scope > h2')];
          if (hs.length < 2) { const ps = [...ed.querySelectorAll(':scope > p')].filter(p => !p.querySelector('*')); ['First point here', 'Second point here', 'Third point here'].forEach((t, i) => { const h = document.createElement('h2'); h.textContent = t; ps[1 + i * 2].before(h); }); ed.dispatchEvent(new InputEvent('input', { bubbles: true })); hs = [...ed.querySelectorAll(':scope > h2')]; }
          const h = hs[1], r = document.createRange(); r.selectNodeContents(h); h.scrollIntoView({ block: 'center' }); ed.focus(); const s = getSelection(); s.removeAllRanges(); s.addRange(r); return hs.map(x => x.textContent.trim()); }""")
        await page.wait_for_timeout(500)
        await page.click("#btn-make-slide"); await page.wait_for_timeout(200)
        await page.click(f"#mk-kinds button:has-text('{kind}')"); await page.wait_for_timeout(300)
        if made == "outline": await page.screenshot(path=str(OUT / f"selslide_outline_{w}_{scheme}.png"))
        await page.click("#mk-add"); await page.wait_for_timeout(400)
        sl = await page.evaluate(f"(() => {{ const s = S.slides.find(s => s.made === '{made}'); return s ? {{ on: s.on, items: s.items, num: s.num, text: s.text }} : null; }})()")
        ok = bool(sl) and not errs and ((sl["on"] == 1 and heads[1] in sl["items"][1]) if made == "outline" else (sl["text"] == heads[1] and sl["num"] == "II."))
        bad += not ok
        print("ok  " if ok else "FAIL", w, kind, "| headings:", heads, "|", sl, errs)
        await ctx.close()
    await b.close()
  print("ALL OK" if not bad else f"{bad} FAILED"); raise SystemExit(1 if bad else 0)
asyncio.run(main())
