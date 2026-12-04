"""A Scripture section at the end of the manuscript still leaves somewhere to go on writing."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { loadEditor, onEdit }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
LAST = "(() => { const e = document.querySelector('#editor').lastElementChild; return e.tagName + (e.className ? '.' + e.className : ''); })()"
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, scheme in [(1400, "light"), (390, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": 850}, color_scheme=scheme); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200); await page.click("#sub-edit"); await page.wait_for_timeout(300)
      # a Scripture section at the very end, then the empty paragraph after it removed, as a saved sermon can have it
      await page.evaluate("""() => { const ps = [...document.querySelectorAll('#editor p')], p = ps[ps.length - 1]; const r = document.createRange(); r.selectNodeContents(p); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.querySelector('#editor').focus(); }""")
      await page.keyboard.type(" Jude 1:20-21"); await page.keyboard.press("Tab")
      await page.wait_for_selector("#editor .pb-scripture", timeout=8000); await page.wait_for_timeout(500)
      await page.evaluate("(() => { const ed = document.querySelector('#editor'); while (ed.lastElementChild && !ed.lastElementChild.classList.contains('pb-scripture')) ed.lastElementChild.remove(); S.html = ed.innerHTML; })()")
      check(f"{tag} set up: the section is last", "pb-scripture" in await page.evaluate(LAST))
      await page.evaluate("loadEditor()")
      check(f"{tag} opening the sermon leaves a paragraph after it", await page.evaluate(LAST) == "P")
      # click below the section and type
      box = await page.evaluate("(() => { const p = document.querySelector('#editor').lastElementChild; p.scrollIntoView({ block: 'center' }); const r = p.getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; })()")
      await page.mouse.click(box[0], box[1]); await page.keyboard.type("A closing thought after the passage."); await page.wait_for_timeout(600)
      txt = await page.evaluate("document.querySelector('#editor').lastElementChild.textContent")
      check(f"{tag} typing lands after the section", txt == "A closing thought after the passage." and "closing thought" in await page.evaluate("S.html"))
      await page.screenshot(path=str(OUT / f"tail_{tag}.png"))
      # deleting that paragraph again still leaves a place to write
      await page.evaluate("(() => { document.querySelector('#editor').lastElementChild.remove(); onEdit(true); })()")
      check(f"{tag} removing it brings an empty one back", await page.evaluate(LAST) == "P" and await page.evaluate("document.querySelector('#editor').lastElementChild.textContent") == "")
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
