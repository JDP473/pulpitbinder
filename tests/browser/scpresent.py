"""In Present, a Scripture section with several slides is laid out one slide's verses at a time, and scrolling comes to every slide in turn."""
import asyncio, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { setView, deleteSlideAt, makeScriptureSlides, editSlide }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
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
      # slides that start partway into the section (as Start at makes them): Present opens on the starting verse, the earlier verses set apart
      await page.evaluate("setView('build')"); await page.wait_for_timeout(300)
      await page.evaluate("i => deleteSlideAt(i)", own[0]); await page.wait_for_timeout(500)
      await page.evaluate("setView('present')"); await page.wait_for_timeout(700)
      lay = await page.evaluate("[...document.querySelector('#manuscript .pb-sc-body').children].map(c => c.className.split(' ')[0] + ':' + [...c.querySelectorAll('.vn')].map(v => v.textContent).join('+'))")
      check(f"{tag} the earlier verses are set apart and the first block opens on the starting verse {lay}", lay == ["sc-lead:20+21", "sc-chunk:22+23", "sc-chunk:24+25", "sc-chunk:26+27"])
      await page.evaluate("document.querySelector('#manuscript .sc-chunk').dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))"); await page.wait_for_timeout(1500)
      at = await page.evaluate("(() => { const ms = document.querySelector('#manuscript'), c = document.querySelector('#manuscript .sc-chunk.on'), line = ms.getBoundingClientRect().top + ms.clientHeight * 0.35, r = c.getBoundingClientRect(); return { first: c === document.querySelector('#manuscript .sc-chunk'), gap: Math.round(line - r.top), text: document.querySelector('#cur-slide .mk-text').textContent.slice(0, 20) }; })()")
      check(f"{tag} going to it puts the starting verse at the line, past the earlier ones {at}", at["first"] and 0 <= at["gap"] <= 40 and "third line" in at["text"])
      await page.mouse.wheel(0, 20); await page.wait_for_timeout(300)
      check(f"{tag} and it stays on that slide", "third line" in await page.evaluate("document.querySelector('#cur-slide .mk-text').textContent"))
      await page.screenshot(path=str(OUT / f"scpresent_from_{tag}.png"))
      # Scrolling passage slides made for the section take the place of the passage slides it had, and Start at carries into Present
      await page.evaluate("setView('build')"); await page.wait_for_timeout(300)
      sid = await page.evaluate("document.querySelector('#editor .pb-scripture').dataset.id"); n0 = await page.evaluate("S.slides.length")
      await page.evaluate("id => makeScriptureSlides(id)", sid); await page.wait_for_timeout(400)
      await page.evaluate("[...document.querySelectorAll('.mk-kind')].find(b => /Scrolling passage/.test(b.textContent)).click()"); await page.wait_for_timeout(400)
      await page.select_option("#mk-f-from", "4"); await page.wait_for_timeout(300); await page.click("#mk-add"); await page.wait_for_timeout(700)
      mine = await page.evaluate("id => S.slides.filter(s => s.sc && s.sc.id === id).map(s => (s.look || 'plain') + ' ' + s.sc.a)", sid)
      check(f"{tag} the two new slides replace the three it had {mine}", mine == ["context 1:24", "context 1:26"] and await page.evaluate("S.slides.length") == n0 - 1)
      cues = await page.evaluate("[...document.querySelectorAll('#editor .pb-slide')].map(c => [+c.dataset.n, +(c.dataset.k || 1)])")
      check(f"{tag} slide cues still point inside the deck {cues}", all(n != n or n == 0 or (n >= 1 and n + k - 1 <= n0 - 1) for n, k in cues) and any(n == 3 and k == 2 for n, k in cues))
      await page.evaluate("setView('present')"); await page.wait_for_timeout(700)
      lay = await page.evaluate("[...document.querySelector('#manuscript .pb-sc-body').children].map(c => c.className.split(' ')[0] + ':' + [...c.querySelectorAll('.vn')].map(v => v.textContent).join('+'))")
      check(f"{tag} Present sets the four earlier verses apart {lay}", lay == ["sc-lead:20+21+22+23", "sc-chunk:24+25", "sc-chunk:26+27"])
      await page.evaluate("document.querySelector('#manuscript .sc-chunk').dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))"); await page.wait_for_timeout(1500)
      keys = await page.evaluate("[...document.querySelectorAll('#cur-slide .cu.on')].map(e => e.dataset.k).join(',')")
      check(f"{tag} and the first slide opens on the starting verse {keys}", keys == "1:24,1:25")
      await page.screenshot(path=str(OUT / f"scpresent_scroll_{tag}.png"))
      # editing any scrolling slide opens the whole set, with Start at and End at; verses after the end are set apart in Present
      await page.evaluate("setView('build')"); await page.wait_for_timeout(300)
      await page.evaluate("editSlide(S.slides.findIndex(s => s.look === 'context') + 1)"); await page.wait_for_timeout(500)
      ed0 = await page.evaluate("({ kind: document.querySelector('#mk-kind-title').textContent, from: document.querySelector('#mk-f-from').value, to: document.querySelector('#mk-f-to').value, opts: document.querySelectorAll('#mk-f-to option').length, n: document.querySelectorAll('#mk-preview .slide').length })")
      check(f"{tag} edit opens the set as it stands {ed0}", ed0 == {"kind": "Scrolling passage", "from": "4", "to": "7", "opts": 4, "n": 2})
      await page.select_option("#mk-f-from", "2"); await page.wait_for_timeout(300); await page.select_option("#mk-f-to", "5"); await page.wait_for_timeout(300)
      pv = await page.evaluate("({ n: document.querySelectorAll('#mk-preview .slide').length, on: [...document.querySelectorAll('#mk-preview .slide')].map(s => [...s.querySelectorAll('.cu.on')].map(e => e.dataset.k).join('+')), all: document.querySelector('#mk-preview .ctx-col').children.length })")
      check(f"{tag} the preview runs from the start verse to the end verse {pv}", pv == {"n": 2, "on": ["1:22+1:23", "1:24+1:25"], "all": 8})
      await page.screenshot(path=str(OUT / f"scpresent_endat_{tag}.png"))
      await page.click("#mk-add"); await page.wait_for_timeout(700)
      mine = await page.evaluate("id => S.slides.filter(s => s.sc && s.sc.id === id).map(s => s.sc.a + '-' + s.sc.z + ' after ' + s.ctx.a.length)", sid)
      check(f"{tag} saving remakes the set in place {mine}", mine == ["1:22-1:23 after 4", "1:24-1:25 after 2"] and await page.evaluate("S.slides.length") == n0 - 1)
      await page.evaluate("setView('present')"); await page.wait_for_timeout(700)
      lay = await page.evaluate("[...document.querySelector('#manuscript .pb-sc-body').children].map(c => c.className.replace(' on', '').split(' ').pop() + ':' + [...c.querySelectorAll('.vn')].map(v => v.textContent).join('+'))")
      check(f"{tag} Present sets apart the verses before and after {lay}", lay == ["sc-lead:20+21", "sc-chunk:22+23", "sc-chunk:24+25", "sc-tail:26+27"])
      # scrolling on past the end goes from the last passage slide to the next part of the sermon, never to a slide for the later verses
      await page.evaluate("document.querySelectorAll('#manuscript .sc-chunk')[1].dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))"); await page.wait_for_timeout(1500)
      lastc = await page.evaluate(CUR); await page.mouse.move(box[0], box[1]); seen = [lastc]
      for _ in range(25):
        await page.mouse.wheel(0, 100); await page.wait_for_timeout(140)
        c = await page.evaluate(CUR)
        if c != seen[-1]: seen.append(c)
      check(f"{tag} past the end verse the wheel moves straight on to the next slide {seen}", seen[:2] == [lastc, lastc + 1])
      await page.screenshot(path=str(OUT / f"scpresent_tail_{tag}.png"))
      # verses outside the slides are small in Present and in the manuscript, and are not counted in the sermon's words
      fs = await page.evaluate("(() => { const f = q => parseFloat(getComputedStyle(document.querySelector(q)).fontSize); return [f('#manuscript .sc-lead p'), f('#manuscript .sc-tail p'), f('#manuscript .sc-chunk p')]; })()")
      check(f"{tag} Present shows them much smaller {fs}", fs[0] <= fs[2] * 0.6 and fs[1] <= fs[2] * 0.6)
      await page.screenshot(path=str(OUT / f"scpresent_small_{tag}.png"))
      await page.evaluate("setView('edit')"); await page.wait_for_timeout(500)
      await page.evaluate("document.querySelector('#editor .pb-scripture').scrollIntoView({ block: 'center' })"); await page.wait_for_timeout(200)
      edv = await page.evaluate("(() => { const b = document.querySelector('#editor .pb-sc-body'), f = e => parseFloat(getComputedStyle(e).fontSize), offs = [...b.querySelectorAll('.pb-sc-off')]; return { off: offs.map(o => [...o.querySelectorAll('.vn')].map(v => v.textContent).join('+')), small: offs.map(o => f(o.querySelector('p'))), main: f(b.querySelector(':scope > p')), on: [...b.querySelectorAll(':scope > p .vn')].map(v => v.textContent).join('+'), text: b.textContent.length }; })()")
      check(f"{tag} the manuscript shows them much smaller too {edv}", edv["off"] == ["20+21", "26+27"] and edv["on"] == "22+23+24+25" and all(x <= edv["main"] * 0.6 for x in edv["small"]))
      tr = await page.evaluate("S.transcript")
      check(f"{tag} and leaves them out of the sermon's words", "third line" in tr and "sixth line" in tr and "first line of a sample" not in tr and "eighth line" not in tr and "Seventh" not in tr)
      w1 = await page.evaluate("+document.querySelector('#ed-stats').textContent.replace(/,/g, '').match(/(\\d+) words/)[1]")
      await page.screenshot(path=str(OUT / f"scpresent_edsmall_{tag}.png"))
      # putting the slides back over the whole section brings the verses back to full size and into the count
      await page.click("#editor .pb-scripture .pb-sc-sl-btn"); await page.wait_for_timeout(200); await page.click("#editor .pb-scripture [data-k=plain]"); await page.wait_for_timeout(800)
      w2 = await page.evaluate("+document.querySelector('#ed-stats').textContent.replace(/,/g, '').match(/(\\d+) words/)[1]")
      back = await page.evaluate("({ off: document.querySelectorAll('#editor .pb-sc-off').length, tr: S.transcript.includes('eighth line') })")
      check(f"{tag} slides over the whole section count every verse again ({w1} -> {w2} words) {back}", back == {"off": 0, "tr": True} and w2 - w1 == 37)
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
