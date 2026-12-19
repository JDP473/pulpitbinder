"""The slide column beside Edit manuscript: a slide's arrows bring it up one paragraph earlier or later, and Expand slides
shows every slide at full size, opening space between paragraphs where the slides need it. The usual view is unchanged."""
import asyncio, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures"
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.defineProperty(window, 'S', { get: () => S }); Object.assign(window, { slideStarts, gMoveTo, groupBlocks });\n})();")
JSZIP = open(ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
INIT = "window.claude = { use: async n => null };"
EDHTML = "document.querySelector('#editor').innerHTML.replace(/ class=\"hot\"/g, '').replace(/ ?\\bhot\\b/g, '').replace(/ (style|class)=\"\"/g, '')"   # the highlight under the pointer is not part of the manuscript
STARTS = "Object.fromEntries([...slideStarts()])"
BOXES = """() => { const ed = document.querySelector('#editor'), g = document.querySelector('#gutter'), gt = g.getBoundingClientRect().top;
  const cl = [...g.querySelectorAll('.g-cl')].map(b => { const r = b.getBoundingClientRect(); return [Math.round(r.top - gt), Math.round(r.bottom - gt)]; });
  return { big: g.querySelectorAll('.g-thumb:not(.mini)').length, mini: g.querySelectorAll('.g-thumb.mini').length, overlap: cl.some((b, i) => i && b[0] < cl[i - 1][1]), edH: Math.round(ed.getBoundingClientRect().height),
    html: ed.innerHTML.length, styled: /style=/.test(ed.innerHTML.replace(/<div class="pb-scripture"[\\s\\S]*?<\\/div>/g, '')), pressed: document.querySelector('#tb-gexp').getAttribute('aria-pressed'), label: document.querySelector('#tb-gexp').textContent }; }"""
# every slide's picture starts level with the paragraph that brings it up (the first slide of each paragraph)
ALIGNED = """() => { const g = document.querySelector('#gutter'), ed = document.querySelector('#editor'), groups = groupBlocks([...ed.children]), st = slideStarts(), firsts = new Map();
  [...st].forEach(([sl, sec]) => { if (!firsts.has(sec) || sl < firsts.get(sec)) firsts.set(sec, sl); });
  return [...firsts].every(([sec, sl]) => { const b = g.querySelector(`.g-thumb[data-n="${sl}"]`); return b && Math.abs(b.getBoundingClientRect().top - groups[sec].els[0].getBoundingClientRect().top) < 3; }); }"""
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch(); bad = 0
    def check(tag, what, ok, extra=""):
      nonlocal bad; bad += not ok; print("ok  " if ok else "FAIL", tag, what, "" if ok else extra)
    for w, h, scheme in [(1400, 900, "light"), (1100, 800, "dark"), (390, 800, "light")]:
      tag = f"{w}{'d' if scheme == 'dark' else ''}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script(INIT)
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        u = r.request.url
        if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
        elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1000)
      await page.set_input_files("#file-pptx", str(FIX / "deck.pptx")); await page.wait_for_timeout(2500)
      await page.evaluate("document.querySelector('#sub-edit').click()"); await page.wait_for_timeout(900)
      if w < 700:   # a phone has no slide column, so no button for it and no space opened
        vis = await page.evaluate("[getComputedStyle(document.querySelector('#tb-gexp')).display, getComputedStyle(document.querySelector('#gutter')).display]")
        check(tag, "no Expand slides button without the column", vis == ["none", "none"], str(vis))
        check(tag, "no errors", not errs, str(errs[:2])); await ctx.close(); continue
      b0 = await page.evaluate(BOXES); s0 = await page.evaluate(STARTS); h0 = await page.evaluate(EDHTML)
      check(tag, "usual view as before: not expanded, some slides small", b0["pressed"] == "false" and b0["label"] == "Expand slides" and b0["mini"] > 0 and b0["big"] + b0["mini"] == 12, str(b0))
      await page.screenshot(path=str(OUT / f"slidecol_usual_{tag}.png"))
      # move a slide down a paragraph, then back up, with its arrows
      n = await page.evaluate("+document.querySelector('#gutter .g-mv button[data-d=\"1\"]:not(:disabled)').dataset.n")
      await page.hover(f"#gutter .g-thumb[data-n='{n}']"); await page.wait_for_timeout(150)
      await page.screenshot(path=str(OUT / f"slidecol_arrows_{tag}.png"))
      await page.click(f"#gutter .g-mv button[data-n='{n}'][data-d='1']"); await page.wait_for_timeout(500)
      s1 = await page.evaluate(STARTS)
      check(tag, f"down arrow brings slide {n + 1} up one paragraph later", s1[str(n)] == s0[str(n)] + 1 and all(s1[k] >= s0[k] for k in s0), f"{s0} -> {s1}")
      order = [s1[str(i)] for i in range(12)]
      check(tag, "slides still come up in order", order == sorted(order), str(order))
      check(tag, "the arrow keeps the keyboard", await page.evaluate(f"document.activeElement && document.activeElement.dataset.n === '{n}'"))
      await page.click(f"#gutter .g-mv button[data-n='{n}'][data-d='-1']"); await page.wait_for_timeout(500)
      s2 = await page.evaluate(STARTS)
      check(tag, "up arrow brings it back", s2[str(n)] == s0[str(n)], f"{s0} -> {s2}")
      await page.click("#ed-toolbar [data-cmd='undo']"); await page.wait_for_timeout(400); await page.click("#ed-toolbar [data-cmd='undo']"); await page.wait_for_timeout(500)
      hu = await page.evaluate(EDHTML); su = await page.evaluate(STARTS)
      check(tag, "Undo twice puts the manuscript back", hu == h0 and su == s0, str(su == s0) + " " + "|".join(f"{t} {h0[i1-25:i2+25]!r} -> {hu[j1-25:j2+25]!r}" for t, i1, i2, j1, j2 in __import__("difflib").SequenceMatcher(None, h0, hu, autojunk=False).get_opcodes() if t != "equal")[:700])
      # the same from a slide's choices, and with Alt and an arrow key
      await page.click(f"#gutter .g-thumb[data-n='{n}']"); await page.wait_for_timeout(300)
      await page.click("#gutter .g-pop button:has-text('Later')"); await page.wait_for_timeout(500)
      check(tag, "Later in the slide's choices moves it", (await page.evaluate(STARTS))[str(n)] == s0[str(n)] + 1)
      await page.focus(f"#gutter .g-thumb[data-n='{n}']"); await page.keyboard.press("Alt+ArrowUp"); await page.wait_for_timeout(500)
      check(tag, "Alt and Up moves it back", (await page.evaluate(STARTS))[str(n)] == s0[str(n)])
      # a slide cannot pass the one before it
      blocked = await page.evaluate("(() => { const st = slideStarts(); for (let i = 1; i < S.slides.length; i++) if (st.get(i - 1) === st.get(i)) return [i - 1, gMoveTo(i - 1, 1, st), document.querySelector(`#gutter .g-mv button[data-n=\"${i - 1}\"][data-d=\"1\"]`)?.disabled ?? true]; return null; })()")
      check(tag, "a slide cannot pass the one after it", blocked is None or (blocked[1] == -1 and blocked[2] is True), str(blocked))
      # expanded: every slide full size, none overlapping, each level with its paragraph, nothing written into the manuscript
      # short paragraphs, a slide each: too close together for full-size slides until the text opens up
      await page.evaluate("""(() => { const ed = document.querySelector('#editor'); ed.innerHTML = Array.from({ length: 12 }, (_, i) => `<div class="pb-slide" contenteditable="false" data-n="${i + 1}">SLIDE ${i + 1}</div><p>Short paragraph number ${i + 1} for this slide.</p>`).join(''); ed.dispatchEvent(new InputEvent('input', { bubbles: true })); })()""")
      await page.wait_for_timeout(900); s0 = await page.evaluate(STARTS); n = 5
      check(tag, "a slide for each short paragraph", [s0[str(i)] for i in range(12)] == list(range(12)), str(s0))
      h1 = await page.evaluate(EDHTML); b1 = await page.evaluate(BOXES)
      check(tag, "usual view keeps them small where there is no room", b1["mini"] >= 10, str(b1))
      await page.screenshot(path=str(OUT / f"slidecol_short_{tag}.png"))
      await page.click("#tb-gexp"); await page.wait_for_timeout(500)
      b2 = await page.evaluate(BOXES)
      check(tag, "expanded shows all 12 slides at full size", b2["big"] == 12 and b2["mini"] == 0 and b2["pressed"] == "true" and b2["label"] == "Collapse slides", str(b2))
      check(tag, "none overlap, and the text opened up to make room", not b2["overlap"] and b2["edH"] > b1["edH"], str(b2))
      check(tag, "each paragraph's first slide is level with it", await page.evaluate(ALIGNED))
      hx = await page.evaluate(EDHTML)
      check(tag, "nothing is written into the manuscript", hx == h1, "|".join(f"{t} {h1[i1-25:i2+25]!r} -> {hx[j1-25:j2+25]!r}" for t, i1, i2, j1, j2 in __import__("difflib").SequenceMatcher(None, h1, hx, autojunk=False).get_opcodes() if t != "equal")[:700])
      await page.screenshot(path=str(OUT / f"slidecol_expanded_{tag}.png"))
      await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)"); await page.wait_for_timeout(200)
      await page.screenshot(path=str(OUT / f"slidecol_expanded_mid_{tag}.png"))
      # arrows work while expanded, and the column lays out again
      await page.click(f"#gutter .g-mv button[data-n='{n}'][data-d='1']"); await page.wait_for_timeout(600)
      b3 = await page.evaluate(BOXES)
      check(tag, "moving a slide while expanded keeps them apart and level", (await page.evaluate(STARTS))[str(n)] == s0[str(n)] + 1 and not b3["overlap"] and b3["big"] == 12 and await page.evaluate(ALIGNED), str(b3))
      await page.click("#ed-toolbar [data-cmd='undo']"); await page.wait_for_timeout(500)
      # it is remembered, and turning it off puts the text back
      await page.click("#tb-gexp"); await page.wait_for_timeout(500)
      b4 = await page.evaluate(BOXES)
      check(tag, "collapsed again: the text closes up", b4["edH"] == b1["edH"] and b4["mini"] == b1["mini"] and b4["pressed"] == "false", f"{b1} {b4}")
      sw = await page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
      check(tag, "no sideways scroll, no errors", sw[0] <= sw[1] and not errs, str(sw) + str(errs[:2]))
      await ctx.close()
    await b.close()
    print("ALL OK" if not bad else f"{bad} FAILED"); sys.exit(1 if bad else 0)
asyncio.run(main())
