"""Copy a Scripture section and paste it: the section comes with copies of its slides."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { scClip }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
VERSES = "20 The first line of a sample passage for the test. 21 A second line follows it, a little longer than the first one was. 22 The third line is short. 23 Here the fourth line carries the thought a step further along."
SECS = "[...document.querySelectorAll('#editor .pb-scripture')].map(e => ({ id: e.dataset.id, ref: e.dataset.ref, btn: e.querySelector('.pb-sc-sl-btn').textContent, text: e.querySelector('.pb-sc-body').textContent.includes('fourth line'), slides: S.slides.filter(s => s.sc && s.sc.id === e.dataset.id).map(s => s.look === 'context' ? 'scroll' : 'plain'), cue: !!(e.previousElementSibling && e.previousElementSibling.classList.contains('pb-slide')) }))"
CUES = "[...document.querySelectorAll('#editor .pb-slide')].every(c => { const n = +c.dataset.n || 0, k = +c.dataset.k || 1; return !n || n + k - 1 <= S.slides.length; })"
CARET = """i => { const ps = [...document.querySelectorAll('#editor > p')].filter(p => p.textContent.trim().length > 40), p = ps[i < 0 ? ps.length + i : i]; p.scrollIntoView({ block: 'center' }); const r = document.createRange(); r.selectNodeContents(p); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.querySelector('#editor').focus(); }"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, h, scheme in [(1400, 850, "light"), (390, 780, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, permissions=["clipboard-read", "clipboard-write"]); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200); await page.click("#sub-edit"); await page.wait_for_timeout(300)
      await page.evaluate(CARET, 1); await page.keyboard.type(" Jude 1:20-23"); await page.keyboard.press("Tab")
      await page.wait_for_selector("#editor .pb-scripture .pb-sc-err", timeout=8000)
      await page.click("#editor .pb-scripture [data-act=paste]"); await page.fill("#editor .pb-scripture textarea", VERSES)
      await page.click("#editor .pb-scripture .pb-sc-paste + p button"); await page.wait_for_timeout(700)
      await page.click("#editor .pb-scripture .pb-sc-sl-btn"); await page.wait_for_timeout(200); await page.click("#editor .pb-scripture [data-k=scroll]"); await page.wait_for_timeout(700)
      await page.click("#editor .pb-scripture .pb-sc-sl-btn"); await page.wait_for_timeout(200)
      n0 = await page.evaluate("S.slides.length"); s0 = await page.evaluate(SECS)
      check(f"{tag} one section with two scrolling slides to begin {s0}", len(s0) == 1 and s0[0]["slides"] == ["scroll", "scroll"])
      await page.screenshot(path=str(OUT / f"sccopy_button_{tag}.png"))
      # Copy, then paste at the end of the sermon
      await page.click("#editor .pb-scripture [data-act=copy]"); await page.wait_for_timeout(400)
      clip = await page.evaluate("navigator.clipboard.readText()")
      check(f"{tag} Copy puts the section on the clipboard", clip.startswith("::: scripture Jude 1:20-23") and "fourth line" in clip)
      await page.evaluate(CARET, -1); await page.keyboard.press("Control+V"); await page.wait_for_timeout(900)
      s1 = await page.evaluate(SECS); print("   ", tag, s1)
      check(f"{tag} paste makes a second section with its own id", len(s1) == 2 and s1[0]["id"] != s1[1]["id"] and s1[1]["ref"] == "Jude 1:20-23" and s1[1]["text"])
      check(f"{tag} and brings copies of its slides, cued where it sits", s1[1]["slides"] == ["scroll", "scroll"] and s1[0]["slides"] == ["scroll", "scroll"] and s1[1]["cue"] and s1[1]["btn"].startswith("Slides · 2") and await page.evaluate("S.slides.length") == n0 + 2 and await page.evaluate(CUES))
      check(f"{tag} with somewhere to write after it", await page.evaluate("document.querySelector('#editor').lastElementChild.tagName") == "P")
      await page.evaluate("document.querySelectorAll('#editor .pb-scripture')[1].scrollIntoView({ block: 'center' })"); await page.screenshot(path=str(OUT / f"sccopy_pasted_{tag}.png"))
      # the pasted copy is its own: changing its slides leaves the original's alone
      await page.evaluate("document.querySelectorAll('#editor .pb-scripture')[1].querySelector('.pb-sc-sl-btn').click()"); await page.wait_for_timeout(200)
      await page.evaluate("document.querySelectorAll('#editor .pb-scripture')[1].querySelector('[data-k=plain]').click()"); await page.wait_for_timeout(700)
      s2 = await page.evaluate(SECS)
      check(f"{tag} the copy's slides change without touching the original's", s2[0]["slides"] == ["scroll", "scroll"] and s2[1]["slides"] == ["plain", "plain"])
      # Undo takes the paste back out, slides and all
      await page.evaluate("document.querySelector('#ed-toolbar [data-cmd=undo]').click()"); await page.wait_for_timeout(500)
      await page.evaluate("document.querySelector('#ed-toolbar [data-cmd=undo]').click()"); await page.wait_for_timeout(700)
      s3 = await page.evaluate(SECS)
      check(f"{tag} Undo removes the pasted section and its slides {len(s3)}", len(s3) == 1 and await page.evaluate("S.slides.length") == n0)
      # pasted where the slides are not remembered (another device, or after a reload): the section still comes, and makes its slides
      await page.evaluate("scClip.clear()"); await page.evaluate(CARET, -1)
      await page.evaluate("t => { const dt = new DataTransfer(); dt.setData('text/plain', t.replace(/#[\\\\w-]+/, '')); document.querySelector('#editor').dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }", clip); await page.wait_for_timeout(900)
      s4 = await page.evaluate(SECS)
      check(f"{tag} as plain text it still pastes as a section, with slides made for it {s4[-1]}", len(s4) == 2 and s4[1]["text"] and s4[1]["slides"] == ["plain", "plain"] and s4[1]["id"] != s4[0]["id"] and await page.evaluate(CUES))
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
