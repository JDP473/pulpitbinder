"""A Scripture Presenter section and the slides made from it stay together: writing around the section, moving it, cutting and
pasting it, deleting its cue, changing its reference, and undoing any of it. Real keystrokes in a real browser. After each
change, every section must bring up its own slides, all of them, in the order of the text, and no other section may.
Name another copy of the page after the script to run the same edits on it."""
import asyncio, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "pulpit-binder.html").read()   # another copy of the page may be named, to compare
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { setView, openSettings, buildSteps, groupBlocks, onEdit, renderOutline, moveSection, gMoveSlide, slideStarts, moveSlide, snapshot, undoEdit, loadEditor, insertMadeSlides, tieScripture: typeof tieScripture === 'undefined' ? null : tieScripture, rebuild, slideCueHtml, bibleFind }); for (const [k, g] of Object.entries({ S: () => S, sections: () => sections, bibleSrc: () => bibleSrc, olModel: () => olModel })) Object.defineProperty(window, k, { get: g });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
# a made-up Bible, not Bible text
def line(b, c, v): return f"Sample sentence {v} of {b} chapter {c}, set down plainly for the test."
MD = ["# The Sample Bible", ""]
for bk, chs in (("John", 5), ("Romans", 9), ("Jude", 1)):
  MD += ["", f"# {bk}", ""]
  for c in range(1, chs + 1): MD += ["", f"## Chapter {c}", ""] + [f"{v} {line(bk, c, v)}" for v in range(1, 31)]
BIBLE = "\n".join(MD)
PARAS = ["Opening words of the lesson, plain and simple.", "The second paragraph says something about grace.", "The third paragraph turns to the text itself.", "The fourth paragraph presses the point home.", "The last paragraph is the invitation."]
# what comes up where: each section's own slides, the slides its paragraph brings up, and any that come up somewhere else
LINKS = """() => { const groups = groupBlocks([...document.querySelector('#editor').children]), steps = buildSteps(), at = new Map();
  steps.forEach(x => { if (x.slide == null) return; if (!at.has(x.slide)) at.set(x.slide, []); at.get(x.slide).push([x.sec, !!x.extra]); });
  const secs = [...document.querySelectorAll('#editor .pb-scripture')].map(e => { const id = e.dataset.id, si = groups.findIndex(g => g.els.includes(e)), mine = S.slides.map((s, i) => s.sc && s.sc.id === id ? i : -1).filter(i => i >= 0);
    const shown = [...new Set(steps.filter(x => x.sec === si && !x.extra && x.slide != null).map(x => x.slide))];
    const first = mine.map(i => (at.get(i) || [])[0]);
    return { ref: e.dataset.ref, si, mine, shown, v: mine.map(i => S.slides[i].sc.a).join(' '), ok: mine.length > 0 && mine.every((i, k) => first[k] && first[k][0] === si && !first[k][1]) && !shown.some(i => S.slides[i].sc && S.slides[i].sc.id !== id && S.slides[i].made === 'scripture') }; });
  const ids = new Set([...document.querySelectorAll('#editor .pb-scripture')].map(e => e.dataset.id)), orphans = S.slides.map((s, i) => s.sc && !ids.has(s.sc.id) ? i + 1 : 0).filter(Boolean);
  const cues = [...document.querySelectorAll('#editor > .pb-slide')].map(c => [+c.dataset.n || 0, +c.dataset.k || 1]), order = steps.filter(x => x.slide != null).map(x => x.slide);
  return { secs, orphans, cues, total: S.slides.length, forward: order.every((v, i) => !i || v >= order[i - 1]), all: new Set(order).size === S.slides.length }; }"""
RESET = """paras => { const ed = document.querySelector('#editor'); S.example = false; S.slides = []; S.manual = {}; S.pptxName = ''; ed.innerHTML = paras.map(p => p[0] === '#' ? `<h2>${p.slice(1)}</h2>` : `<p>${p}</p>`).join(''); onEdit(true); }"""
CARET = """([txt, end]) => { const ed = document.querySelector('#editor'), p = [...ed.children].find(e => !e.classList.contains('pb-scripture') && e.textContent.includes(txt)); p.scrollIntoView({ block: 'center' }); ed.focus({ preventScroll: true });
  const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), ns = []; let n; while ((n = w.nextNode())) ns.push(n); const t = end ? ns[ns.length - 1] : ns[0], r = document.createRange(); r.setStart(t, end ? t.length : 0); r.collapse(true); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }"""
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch(); bad = 0
    def check(what, ok, extra=""):
      nonlocal bad; bad += not ok; print("ok  " if ok else "FAIL", what, "" if ok else extra, flush=True)
    ctx = await b.new_context(viewport={"width": 1400, "height": 900}, permissions=["clipboard-read", "clipboard-write"]); await ctx.add_init_script("window.claude = { use: async n => null };")
    page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
    async def route(r):
      if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", content_type="text/html")
      else: await r.abort()
    await page.route("**/*", route)
    await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
    await page.evaluate("openSettings()"); await page.wait_for_timeout(300)
    await page.set_input_files("#set-bible-file", files=[{"name": "sample-bible.md", "mimeType": "text/markdown", "buffer": BIBLE.encode()}]); await page.wait_for_timeout(700)
    await page.evaluate("document.querySelector('#set-cancel').click()"); await page.evaluate("setView('edit')"); await page.wait_for_timeout(300)
    key = page.keyboard
    async def reset(paras=PARAS): await page.evaluate(RESET, paras); await page.wait_for_timeout(120)
    async def caret(txt, end=True): await page.evaluate(CARET, [txt, end])
    async def tab(ref, after): await caret(after); await key.press("Enter"); await key.type("#" + ref); await key.press("Tab"); await page.wait_for_timeout(350)
    async def linked(what, refs, n=None):   # refs: the sections expected, in order; n: how many slides in all
      await page.wait_for_timeout(500); L = await page.evaluate(LINKS)
      good = [s["ref"] for s in L["secs"]] == refs and all(s["ok"] for s in L["secs"]) and not L["orphans"] and L["forward"] and L["all"] and (n is None or L["total"] == n)
      check(what, good, str(L)); return L
    await reset(); await tab("john 2:5-7", "second paragraph"); await linked("a section made with Tab has its slides", ["John 2:5-7"], 3)
    await tab("romans 8:28-29", "fourth paragraph"); await linked("and so does a second one", ["John 2:5-7", "Romans 8:28-29"], 5)
    await tab("jude 1:3", "Opening words"); await linked("and one added above them both", ["Jude 1:3", "John 2:5-7", "Romans 8:28-29"], 6)

    await reset(["#First point"] + PARAS); await caret("First point"); await key.press("Enter"); await key.type("#john 2:5-7"); await key.press("Tab"); await page.wait_for_timeout(400)
    await linked("a section right under a heading", ["John 2:5-7"], 3)
    await caret("First point"); await key.press("Enter"); await key.type("Words written afterward between the heading and the text."); await linked("then a paragraph written between the heading and the section", ["John 2:5-7"], 3)

    await reset(); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
    await caret("second paragraph"); await key.press("Enter"); await key.type("A new paragraph just above the section."); await linked("a paragraph written above the section", ["John 2:5-7", "Romans 8:28-29"], 5)

    await reset(); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
    # delete forward from the paragraph above takes the cue line out
    await caret("second paragraph"); await key.press("Delete"); await linked("Delete at the end of the paragraph above", ["John 2:5-7", "Romans 8:28-29"], 5)

    await reset(); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
    await page.evaluate("document.querySelectorAll('#editor > .pb-slide').forEach(c => c.remove()); onEdit(true)"); await linked("the cue lines gone altogether", ["John 2:5-7", "Romans 8:28-29"], 5)

    for how in ("cut", "cutcue"):
      await reset(); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
      await page.evaluate("how => { const e = document.querySelector('#editor .pb-scripture'), r = document.createRange(); r.setStartBefore(how === 'cut' ? e : e.previousElementSibling); r.setEndAfter(e); document.querySelector('#editor').focus(); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }", how)
      await key.press("Control+x"); await page.wait_for_timeout(500); await caret("last paragraph"); await key.press("Control+v"); await linked("a section cut and pasted at the end" + (", with its cue line" if how == "cutcue" else ""), ["Romans 8:28-29", "John 2:5-7"], 5)

    await reset(["#Point one", PARAS[1], "#Point two", PARAS[3], PARAS[4]]); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
    await linked("a section in each of two points", ["John 2:5-7", "Romans 8:28-29"], 5)
    await page.evaluate("document.querySelector('.side-tab[data-side=ol]') && document.querySelector('.side-tab[data-side=ol]').click(); renderOutline(); moveSection(1, -1)"); await linked("the second point moved above the first in the outline", ["Romans 8:28-29", "John 2:5-7"], 5)
    await page.evaluate("undoEdit()"); await linked("Undo", ["John 2:5-7", "Romans 8:28-29"], 5)

    await reset(); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
    await page.evaluate("document.querySelector('#editor .pb-scripture [data-act=ref]').click()"); await page.fill(".pb-sc-refin", "John 3:16-18"); await key.press("Enter"); await page.wait_for_timeout(900)
    L = await linked("the reference changed: the slides are the new verses", ["John 3:16-18", "Romans 8:28-29"], 5); check("  verse by verse", L["secs"][0]["v"] == "3:16 3:17 3:18", str(L["secs"][0]))
    t = await page.evaluate("S.slides.filter(s => s.sc).map(s => [s.sc.a, s.ref, s.text.includes('chapter ' + s.sc.a.split(':')[0]), s.pr && s.pr.book])"); check("  with the new words and reference on them", all(x[2] for x in t) and t[0][1].startswith("John 3:16") and t[0][3] == "John", str(t))
    await page.evaluate("document.querySelectorAll('#editor .pb-scripture [data-act=ref]')[0].click()"); await page.fill(".pb-sc-refin", "Romans 5:8"); await key.press("Enter"); await page.wait_for_timeout(900)
    L = await linked("changed to another book, with fewer verses", ["Romans 5:8", "Romans 8:28-29"], 3); check("  the book follows", await page.evaluate("S.slides[0].pr && S.slides[0].pr.book") == "Romans")

    await reset(); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
    await page.evaluate("() => { const e = document.querySelector('#editor .pb-scripture'), r = document.createRange(); r.setStartBefore(e); r.setEndAfter(e); document.querySelector('#editor').focus(); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }")
    await key.press("Delete"); await linked("a section deleted from the keyboard takes its slides with it", ["Romans 8:28-29"], 2)
    await page.evaluate("undoEdit()"); await linked("and Undo brings them back", ["John 2:5-7", "Romans 8:28-29"], 5)

    # the browser takes out a whole section, and the paragraph below it, for one Backspace: not here
    two = ["John 2:5-7", "Romans 8:28-29"]
    async def both(): await reset(); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph")
    async def pick(which=0): await page.evaluate("k => { const e = document.querySelectorAll('#editor .pb-scripture')[k], r = document.createRange(); r.setStartBefore(e); r.setEndAfter(e); document.querySelector('#editor').focus(); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }", which)
    TEXT = "[...document.querySelectorAll('#editor > p, #editor > h2')].map(e => e.textContent).filter(t => t.trim()).join(' | ')"
    await both(); words = await page.evaluate(TEXT); await caret("third paragraph", False)
    for _ in range(3): await key.press("Backspace")
    await linked("Backspace, over and over, at the start of the paragraph under a section", two, 5); check("  and no words are lost", await page.evaluate(TEXT) == words, await page.evaluate(TEXT))

    await reset(["#A heading"] + PARAS); await tab("john 2:5-7", "second paragraph"); await pick(); await key.press("Control+c"); await caret("A heading"); await key.press("Control+v"); await page.wait_for_timeout(300)
    L = await linked("a copy pasted at the end of a heading is a section of its own, with its own slides", ["John 2:5-7", "John 2:5-7"], 6); check("  and the heading keeps its words", await page.evaluate("document.querySelector('#editor h2').textContent") == "A heading")

    # slides of other kinds: a big idea made from the passage goes where the passage goes, and a quotation stays with its paragraph
    await both(); await page.evaluate("""() => { const th = S.slides[0].theme, e = document.querySelector('#editor .pb-scripture'), mk = t => ({ made: 'statement', title: t, text: t, body: [t], theme: th, notes: '' });
      insertMadeSlides(e, [{ ...mk('Idea'), scFrom: e.dataset.id }]); insertMadeSlides([...document.querySelectorAll('#editor > p')].find(p => p.textContent.startsWith('The third')), [mk('Quote')]); }""")
    at = "t => { const i = S.slides.findIndex(s => s.title === t), x = sections.find(s => s.how === 'marker' && i >= s.slide && i < s.slide + s.span); return x ? x.text.slice(0, 14) : null; }"   # the paragraph whose cue brings it up
    await linked("with a big idea made from the passage, and a quotation from the paragraph under it", two, 7); check("  each comes up in its place", [await page.evaluate(at, "Idea"), await page.evaluate(at, "Quote")] == ["John 2:5-7 (ES", "The third para"])
    await pick(); await key.press("Control+x"); await page.wait_for_timeout(500); await caret("last paragraph"); await key.press("Control+v")
    await linked("the passage cut and pasted at the end", two[::-1], 7); at2 = [await page.evaluate(at, "Idea"), await page.evaluate(at, "Quote")]; check("  the big idea goes with it, and the quotation does not", at2 == ["John 2:5-7 (ES", "The third para"], str(at2))

    # moved by hand, a slide stays where it is put
    await both(); moved = await page.evaluate("gMoveSlide(0, -1)"); await page.wait_for_timeout(500); await caret("second paragraph"); await key.type(" More words."); await page.wait_for_timeout(600)
    got = await page.evaluate("[S.slides[0].sc.a, S.slides[0].scFree, slideStarts().get(0), slideStarts().get(1)]"); check("the first verse brought up a paragraph early, by hand, stays there as he goes on writing", moved and got[0] == "2:5" and got[1] and got[2] == got[3] - 1, str(got))
    await page.evaluate("gMoveSlide(0, 1)"); await page.wait_for_timeout(300); check("and brought back with its other arrow, it belongs to the section again", not await page.evaluate("!!S.slides[0].scFree")); await linked("  with the rest", two, 5)
    await both(); await page.evaluate("moveSlide(0, 4)"); await page.wait_for_timeout(500); got = await page.evaluate("S.slides.map(s => s.sc.a + (s.scFree ? '*' : '')).join(' ')"); check("a verse dragged to the end of the deck stays there", got == "2:6 2:7 8:28 8:29 2:5*", got)

    # nothing is on the screen before the first passage when the deck opens with it
    await both(); got = await page.evaluate("buildSteps().slice(0, 3).map(s => s.slide)"); check("the first verse waits for its section, and is not up from the first word", got == [None, None, 0], str(got))

    # a sermon saved by an earlier version with its slides astray is put right when it is opened
    await both(); await page.evaluate("""() => { const ed = document.querySelector('#editor'), c = ed.querySelector('.pb-slide'); ed.prepend(c); const [a, b, c2, ...rest] = S.slides; S.slides = [a, rest[0], b, c2, rest[1]]; S.html = ed.innerHTML; loadEditor(); rebuild(); }""")
    await linked("a sermon whose slides had come loose is put right when it is opened", two, 5); t = await page.evaluate("[...document.querySelectorAll('.toast, #toast, #toasts *')].map(e => e.textContent).join(' ')"); check("  and it says so", "Slides put back with their Scripture" in t, t[:200])
    check("  and looking again changes nothing", await page.evaluate("!tieScripture || tieScripture() === false"))

    # as he sees it
    for w, h, scheme in ((1400, 900, "light"), (1400, 900, "dark"), (390, 800, "light")):
      await page.set_viewport_size({"width": w, "height": h}); await page.emulate_media(color_scheme=scheme)
      await reset(["#The first point"] + PARAS); await tab("john 2:5-7", "second paragraph"); await tab("romans 8:28-29", "fourth paragraph"); await caret("The first point"); await key.press("Enter"); await key.type("Words written afterward."); await page.wait_for_timeout(700)
      await page.evaluate("document.querySelector('#editor .pb-scripture').scrollIntoView({ block: 'center' })"); await page.wait_for_timeout(400); await page.screenshot(path=str(OUT / f"sclink_{w}_{scheme}.png"))
      check(f"{w} {scheme}: no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      await page.evaluate("setView('present')"); await page.wait_for_timeout(700); await page.screenshot(path=str(OUT / f"sclink_present_{w}_{scheme}.png")); await page.evaluate("setView('edit')"); await page.wait_for_timeout(300)
    check(f"no page errors {errs[:3]}", not errs)
    await b.close(); print("all good" if not bad else f"{bad} failed"); sys.exit(1 if bad else 0)
asyncio.run(main())
