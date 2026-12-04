"""The section name in a corner of the slides under a section header: on the slide, in the theme panel, and in the saved PowerPoint."""
import asyncio, pathlib, base64, io, zipfile
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { renderSlide, secTagFor, deckEdited, renderThemePanel, thBindOnce }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
JSZIP = open(ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
INIT = """window.__saved = null;
window.claude = { use: async n => n === 'downloads' ? { save: async o => { const b = o.data; window.__saved = { name: o.filename, b64: await new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result.split(',')[1]); f.readAsDataURL(b); }) }; } } : null };"""
DECK = """(() => { const th = { bg:'#1a1510', bg2:'#4a3218', fg:'#f6efe2', accent:'#e8b45a', head:'Lora', body:'Lora', tex:'vignette' };
  const base = { theme: th, notes: '', title: 'x', body: [] };
  S.slides = [{made:'title',title:'Enough Light',kicker:'A sermon on',ref:'Psalm 119'},
    {made:'statement',text:'Before any section.'},
    {made:'title',section:true,kicker:'Point 1',title:'Light for one step'},
    {made:'statement',text:'Walk by the light you have.'},
    {made:'points',title:'Three steps',points:['Light','Trust','Step'],ref:'Psalm 119'},
    {made:'title',section:true,kicker:'Point 2',title:'Trust for the next'},
    {made:'question',text:'What is the next faithful step?'}].map(o => ({ ...base, ...o })); deckEdited(); })()"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, scheme in [(1400, "light"), (1400, "dark"), (390, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": 900}, color_scheme=scheme); await ctx.add_init_script(INIT)
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        u = r.request.url
        if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
        elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
      await page.evaluate(DECK)
      tags = await page.evaluate("S.slides.map((_, i) => { const t = secTagFor(i); return t ? t.pos + ':' + t.text : ''; })")
      check(f"{tag} tags follow the section above", tags == ["", "", "", "right:Light for one step", "right:Light for one step", "", "right:Trust for the next"])
      # the slides themselves, drawn side by side
      await page.evaluate("""(() => { const h = document.createElement('div'); h.id = 'tt'; h.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#888;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,420px),1fr));gap:8px;padding:8px;overflow:auto';
        S.slides.forEach((_, i) => h.append(renderSlide(i))); document.body.append(h); })()""")
      await page.wait_for_timeout(400)
      box = await page.evaluate("(() => { const s = document.querySelectorAll('#tt .slide')[3], t = s.querySelector('.mk-sec'), a = s.getBoundingClientRect(), r = t.getBoundingClientRect(); return { right: a.right - r.right, bottom: a.bottom - r.bottom, w: a.width, n: document.querySelectorAll('#tt .mk-sec').length }; })()")
      check(f"{tag} label sits in the lower right", box["n"] == 3 and 0 < box["right"] < box["w"] * 0.08 and 0 < box["bottom"] < box["w"] * 0.06)
      await page.screenshot(path=str(OUT / f"sectag_slides_{tag}.png"))
      await page.evaluate("document.querySelector('#tt').remove()")
      # the setting in Materials, Slide theme
      await page.evaluate("thBindOnce(); renderThemePanel(); document.querySelectorAll('.view,[data-view]').forEach(v => 0)")
      await page.goto("https://x.test/#materials") if False else None
      await page.evaluate("(() => { let e = document.querySelector('#mat-theme'); while (e && e !== document.body) { e.hidden = false; e.style.display = e.style.display === 'none' ? '' : e.style.display; e = e.parentElement; } document.querySelector('#th-sectag').scrollIntoView({ block: 'center' }); })()")
      await page.wait_for_timeout(300)
      await page.screenshot(path=str(OUT / f"sectag_panel_{tag}.png"))
      # the wider choice of typefaces, grouped, for headings and body text
      fonts = await page.evaluate("({ n: document.querySelectorAll('#th-head option').length, g: [...document.querySelectorAll('#th-head optgroup')].map(o => o.label), b: document.querySelectorAll('#th-body option').length })")
      check(f"{tag} {fonts['n']} typefaces in {len(fonts['g'])} groups", fonts["n"] >= 30 and fonts["b"] == fonts["n"] and len(fonts["g"]) == 3)
      await page.select_option("#th-head", "Cinzel"); await page.select_option("#th-body", "Open Sans"); await page.wait_for_timeout(300)
      check(f"{tag} a new typeface takes on the samples", "Cinzel" in await page.evaluate("getComputedStyle(document.querySelector('#th-prev .mk-title')).fontFamily") and "Open Sans" in await page.evaluate("getComputedStyle(document.querySelector('#th-prev .made-scripture .mk-text')).fontFamily"))
      await page.select_option("#th-sectag", "left"); await page.wait_for_timeout(300)
      check(f"{tag} lower left takes", await page.evaluate("secTagFor(3).pos") == "left" and await page.evaluate("S.mat.secTag") == "left" and await page.evaluate("document.querySelectorAll('#th-prev .mk-sec.p-left').length") >= 1)
      await page.evaluate("document.querySelector('#th-prev').scrollIntoView({ block: 'start' })"); await page.wait_for_timeout(200)
      await page.screenshot(path=str(OUT / f"sectag_preview_{tag}.png"))
      # the saved PowerPoint carries the label as its own text box
      await page.evaluate("document.querySelector('#btn-save-pptx').click()"); await page.wait_for_function("window.__saved", timeout=60000)
      z = zipfile.ZipFile(io.BytesIO(base64.b64decode(await page.evaluate("__saved.b64"))))
      xml = [z.read(f"ppt/slides/slide{i}.xml").decode() for i in range(1, 8)]
      has = ['name="Section ' in x for x in xml]
      check(f"{tag} PowerPoint labels the same slides", has == [False, False, False, True, True, False, True] and "Light for one step" in xml[3] and 'algn="l"' in xml[3].split('name="Section ')[1])
      if tag == "1400_light": open(OUT / "sectag.pptx", "wb").write(base64.b64decode(await page.evaluate("__saved.b64")))
      # every outside position: upper and lower, left, center, and right
      seen = {}
      for pos in ["right", "center", "left", "tr", "tc", "tl"]:
        await page.select_option("#th-sectag", pos); await page.wait_for_timeout(150)
        seen[pos] = await page.evaluate("(() => { const s = document.querySelector('#th-prev .mk-sec').parentElement, t = s.querySelector('.mk-sec'), a = s.getBoundingClientRect(), r = t.getBoundingClientRect(); const cx = (r.left + r.right) / 2 - a.left, cy = (r.top + r.bottom) / 2 - a.top; const tx = getComputedStyle(t).textAlign; return (cy < a.height / 2 ? 'upper' : 'lower') + ' ' + (tx === 'center' ? 'center' : tx === 'right' ? 'right' : 'left') + (r.left >= a.left && r.right <= a.right && r.top >= a.top && r.bottom <= a.bottom ? '' : ' OUTSIDE'); })()")
      check(f"{tag} six positions {seen}", seen == {"right": "lower right", "center": "lower center", "left": "lower left", "tr": "upper right", "tc": "upper center", "tl": "upper left"})
      await page.evaluate("document.querySelector('#th-prev').scrollIntoView({ block: 'start' })"); await page.screenshot(path=str(OUT / f"sectag_upper_{tag}.png"))
      await page.evaluate("window.__saved = null; document.querySelector('#btn-save-pptx').click()"); await page.wait_for_function("window.__saved", timeout=60000)
      x4 = zipfile.ZipFile(io.BytesIO(base64.b64decode(await page.evaluate("__saved.b64")))).read("ppt/slides/slide4.xml").decode().split('name="Section ')[1]
      check(f"{tag} PowerPoint puts it upper left", 'anchor="t"' in x4 and 'algn="l"' in x4)
      await page.select_option("#th-sectag", "off"); await page.wait_for_timeout(200)
      check(f"{tag} off removes it", await page.evaluate("S.slides.every((_, i) => !secTagFor(i))") and await page.evaluate("!document.querySelector('#th-prev .mk-sec')"))
      check(f"{tag} no page errors", not errs)
      if errs: print(errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
