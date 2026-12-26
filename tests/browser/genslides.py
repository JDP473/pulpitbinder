"""Generate slides, beside Expand slides in Edit manuscript: Claude reads the sermon as it stands and proposes slides in a dialog.
The ones ticked are added, each at its paragraph, and one Undo takes them all out. Proposals that do not hold up (words that are
not in the manuscript, a passage the sermon does not name, a slide the deck already has) never reach the dialog."""
import asyncio, json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.defineProperty(window, 'S', { get: () => S }); Object.assign(window, { slideStarts, groupBlocks, blockText, editSlide, onEdit, slideWords, loadEditor, quickChecks });\n})();")
JSZIP = open(ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
ANSWER = {"slides": [
  {"before": 4, "kind": "section", "title": "The gate is open", "why": "Marks the first main point"},          # the paragraph under the heading: it goes up to the heading
  {"kind": "title", "title": "Not used, the sermon has a title", "why": "Opens the sermon"},                    # no paragraph given: the first one
  {"before": 2, "kind": "bigref", "ref": "Romans 8:28", "why": "Everyone finds the place"},
  {"before": 2, "kind": "bigref", "ref": "Jude 1:3", "why": "The sermon never names this"},                     # left out
  {"before": 4, "kind": "statement", "text": "An open gate still has to be walked through.", "why": "The first point in a line"},
  {"before": 9, "kind": "quote", "text": "“Nobody drifts home; you have to turn around.”", "why": "Worth leaving on the screen"},   # it stands in another paragraph: it goes there
  {"before": 4, "kind": "quote", "text": "These words are nowhere in the sermon at all.", "why": "Invented"},    # left out
  {"before": 5, "kind": "quote", "text": "The lamp stays lit.", "why": "Someone else's words, with no name"},       # left out
  {"before": 5, "kind": "quote", "text": "All things work together.", "by": "Paul, Romans 8:28", "why": "A verse he quotes, with its reference"},
  {"before": 5, "kind": "keyverse", "verse": 13, "why": "Not a Scripture section"},                               # left out
  {"before": 6, "kind": "passage", "why": "The text, read together"},
  {"before": 6, "kind": "keyverse", "verse": "13", "why": "The verse to linger on"},
  {"before": 6, "kind": "keyverse", "verse": 99, "why": "No such verse"},                                       # left out
  {"before": 8, "kind": "contrast", "a": "Waiting to feel ready", "b": "Coming as you are", "why": "Names the choice"},
  {"before": 8, "kind": "refs", "title": "Come home", "items": [{"ref": "Luke 15:20", "note": "the father runs"}, {"ref": "Jude 1:3", "note": "not cited"}, {"ref": "Romans 8:28", "note": "all things"}], "why": "Passages from this part"},
  {"before": 9, "kind": "points", "title": "This week", "points": ["Turn around", "Take one step", "Tell one person"], "why": "What to do"},
  {"before": 9, "kind": "statement", "text": "An open gate still has to be walked through.", "why": "Said already"},    # left out
  {"before": 9, "kind": "hologram", "text": "x"}, {"before": 77, "kind": "question", "text": "Where am I?"}, None,        # left out
  {"before": 9, "kind": "question", "text": "What would turning around look like for you tonight?", "why": "To take home"},
  {"before": 9, "kind": "outline", "title": "Where we have been", "items": ["The gate is open", "The road is short"], "why": "Gathers the points"},
  {"before": 9, "kind": "infographic", "layout": "steps", "title": "Coming home", "items": [{"label": "Turn", "detail": "Admit the way is wrong"}, {"label": "Walk", "detail": "One step today"}], "why": "The way home at a glance"},
]}
INIT = """window.__ask = []; window.__mode = 'ok'; const ANSWER = %s;
const smp = async () => ({ text: '' });
smp.json = async (p, o) => { if (!p.includes('make the slides for a sermon')) return {}; window.__ask.push({ p, o }); await new Promise(r => setTimeout(r, 500));
  if (window.__mode === 'fail') throw { code: 'rate_limited' }; if (window.__mode === 'none') return { slides: [] }; return JSON.parse(JSON.stringify(ANSWER)); };
smp.limits = async () => ({});
window.claude = { use: async n => n === 'sample' && !window.__noClaude ? smp : null };""" % json.dumps(ANSWER)
VERSES = "{{12}} Placeholder words for the first verse. {{13}} Placeholder words for the second verse. {{14}} Placeholder words for the third."
SC = """<div class="pb-scripture" contenteditable="false" data-id="scA" data-ref="Mark 9:12-14" data-ver="ESV" data-texts='%s'></div>""" % json.dumps({"ESV": {"t": VERSES, "s": "typed"}})
LONG = " ".join(["He keeps the light on and he watches the road for the one who left."] * 6)
BODY = f"""<p>Good evening. Tonight we talk about coming home, and about the Father who waits. {LONG}</p>
<p>Turn with me to Romans 8:28 and keep a finger there. {LONG}</p>
<h2>The gate is open</h2>
<p>An open gate does you no good until you walk through it. {LONG}</p>
<p>Some of us have stood at that gate for years. My neighbor used to say, “The lamp stays lit.” Scripture says, “All things work together.” {LONG}</p>
{SC}
<h2>The road is short</h2>
<p>In Luke 15:20 the father sees him a long way off. {LONG}</p>
<p>So here is the word for this week. Nobody drifts home; you have to turn around. {LONG}</p>"""
SETUP = """([body, title]) => { S.slides = []; S.manual = {}; S.meta.title = title; S.meta.text = 'Luke 15'; S.html = body; loadEditor(); onEdit(true); }"""
WHERE = """() => { const g = groupBlocks([...document.querySelector('#editor').children]), st = slideStarts();
  return S.slides.map((s, i) => { const e = g[st.get(i)]; return [s.made + (s.section ? ':section' : ''), slideWords(s).replace(/\\s+/g, ' ').slice(0, 60), e ? blockText(e.els[0]).slice(0, 24) : null]; }); }"""
CUES = "[...document.querySelectorAll('#editor .pb-slide')].map(c => [+c.dataset.n, +c.dataset.k || 1])"
CARDS = "[...document.querySelectorAll('#gs-list .gs-item')].map(c => [c.querySelector('.gs-top b').textContent, c.querySelector('input').checked, c.querySelector('.gs-at').textContent, !!c.querySelector('.slide.made')])"
CLEAN = "document.querySelector('#editor').innerHTML"
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch(); bad = 0
    def check(tag, what, ok, extra=""):
      nonlocal bad; bad += not ok; print("ok  " if ok else "FAIL", tag, what, "" if ok else extra)
    async def open_page(w, h, scheme, init=INIT, touch=False):
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=touch); await ctx.add_init_script(init)
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        u = r.request.url
        if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
        elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route); await page.goto("https://x.test/#edit"); await page.wait_for_timeout(1000)
      return ctx, page, errs
    # without Claude there is no button
    ctx, page, errs = await open_page(1400, 900, "light", "window.__noClaude = true;" + INIT)
    check("none", "no button when Claude is not there", not await page.is_visible("#tb-gen") and await page.is_visible("#tb-gexp") and not errs, str(errs)); await ctx.close()
    for w, h, scheme in [(1400, 900, "light"), (1100, 760, "dark"), (390, 800, "light")]:
      tag = f"{w}{'d' if scheme == 'dark' else ''}"; phone = w < 700
      ctx, page, errs = await open_page(w, h, scheme, touch=phone)
      await page.evaluate(SETUP, ["<p>Too short.</p>", "Home"]); await page.evaluate("document.querySelector('#tb-gen').click()"); await page.wait_for_timeout(200)
      check(tag, "a few words are not enough to go on", not await page.is_visible("#gs-modal") and not await page.evaluate("__ask.length")); await page.wait_for_timeout(3500)   # its message goes away
      await page.evaluate(SETUP, [BODY, "Coming Home"]); await page.wait_for_timeout(500)
      nxt = await page.evaluate("(() => { let e = document.querySelector('#tb-gexp').nextElementSibling; return e && e.id; })()")
      check(tag, "the button is next to Expand slides", nxt == "tb-gen" and (await page.text_content("#tb-gen")) == "Generate slides", str(nxt))
      if phone: await page.evaluate("document.querySelector('#tb-gen').scrollIntoView({ block: 'nearest', inline: 'center' })")
      await page.screenshot(path=str(OUT / f"genslides_bar_{tag}.png"))
      h0 = await page.evaluate(CLEAN)
      await page.click("#tb-gen"); await page.wait_for_timeout(150)
      check(tag, "the dialog opens while Claude reads", await page.is_visible("#gs-modal") and await page.is_visible("#gs-list .spin") and await page.is_disabled("#gs-add") and not await page.is_visible("#gs-again"))
      await page.screenshot(path=str(OUT / f"genslides_wait_{tag}.png"))
      # closed and opened again while the answer is on its way: Claude is asked once
      await page.click("#gs-cancel"); await page.wait_for_timeout(50); await page.click("#tb-gen"); await page.wait_for_selector("#gs-list .gs-item"); await page.wait_for_timeout(200)
      ask = await page.evaluate("__ask"); pr = ask[0]["p"]
      check(tag, "asked once, with the sermon as it stands", len(ask) == 1 and "¶3 [heading 2] The gate is open" in pr and "¶6 [Scripture section, no slides yet] Mark 9:12-14" in pr and "Coming Home, text Luke 15" in pr and "(none)" in pr, str(len(ask)))
      cards = await page.evaluate(CARDS); names = [c[0] for c in cards]
      check(tag, "every sound proposal is shown, in the order of the sermon, all ticked", names == ["Sermon title", "Turn to", "Section header", "Big idea", "Quote", "Passage", "Key verse", "Not this, but this", "Scripture list", "Quote", "Summary points", "Reflection question", "Sermon outline", "Infographic"] and all(c[1] and c[3] for c in cards), str(names))
      check(tag, "each says where it comes up", "Good evening" in cards[0][2] and "The gate is open" in cards[2][2] and "Mark 9:12-14" in cards[5][2] and "So here is the word" in cards[9][2], str([c[2] for c in cards]))
      lst = await page.evaluate("[...document.querySelectorAll('#gs-list .gs-item')].find(c => c.textContent.includes('Scripture list')).querySelector('.slide').textContent")
      check(tag, "a passage the sermon does not name is left off the list", "Luke 15:20" in lst and "Romans 8:28" in lst and "Jude" not in lst, lst)
      qt = await page.evaluate("[...document.querySelectorAll('#gs-list .gs-item')].filter(c => c.querySelector('b').textContent === 'Quote').map(c => c.querySelector('.slide').textContent)")
      check(tag, "words he quotes carry whose they are", len(qt) == 2 and "All things work together." in qt[0] and "Romans 8:28" in qt[0], str(qt))
      check(tag, "nothing added yet", await page.evaluate("S.slides.length") == 0 and await page.evaluate(CLEAN) == h0)
      box = await page.evaluate("(() => { const a = document.querySelector('#gs-add').getBoundingClientRect(), c = document.querySelector('.gs-card').getBoundingClientRect(), l = document.querySelector('#gs-list'); return { btn: a.bottom <= innerHeight && a.right <= innerWidth && a.top > 0, fits: c.right <= innerWidth && c.bottom <= innerHeight, scrolls: l.scrollHeight > l.clientHeight, wide: l.scrollWidth <= l.clientWidth, page: document.documentElement.scrollWidth <= innerWidth }; })()")
      check(tag, "the list scrolls and the buttons stay in view", all(box.values()), str(box))
      cols = await page.evaluate("new Set([...document.querySelectorAll('#gs-list .gs-item')].map(c => Math.round(c.getBoundingClientRect().left))).size")
      check(tag, "several to a row where there is room", cols == (1 if phone else 3), str(cols))
      n0 = await page.text_content("#gs-add")
      check(tag, "the button counts every slide", n0 == "Add 15 slides", n0)   # the passage is two slides
      await page.screenshot(path=str(OUT / f"genslides_{tag}.png"))
      await page.evaluate("document.querySelector('#gs-list').scrollTop = 1e5"); await page.wait_for_timeout(100); await page.screenshot(path=str(OUT / f"genslides_end_{tag}.png")); await page.evaluate("document.querySelector('#gs-list').scrollTop = 0")
      await page.click("#gs-all"); off = [await page.text_content("#gs-all"), await page.is_disabled("#gs-add"), await page.locator("#gs-list input:checked").count()]
      await page.click("#gs-all"); on = [await page.text_content("#gs-all"), await page.locator("#gs-list input:checked").count()]
      check(tag, "Untick all, then Tick all", off == ["Tick all", True, 0] and on == ["Untick all", 14], f"{off} {on}")
      for name in ["Scripture list", "Sermon outline", "Infographic", "Not this, but this"]: await page.click(f"#gs-list .gs-item:has(b:text-is('{name}'))")
      check(tag, "ticks come off with a click anywhere on the card", await page.text_content("#gs-add") == "Add 11 slides", await page.text_content("#gs-add"))
      await page.screenshot(path=str(OUT / f"genslides_some_{tag}.png"))
      await page.click("#gs-add"); await page.wait_for_timeout(700)
      got = await page.evaluate(WHERE)
      want = [["title", "Coming Home", "Good evening."], ["bigref", "Romans 8:28", "Turn with me"], ["title:section", "The gate is open", "The gate is open"], ["statement", "An open gate still", "An open gate does"],
              ["quote", "All things work together.", "Some of us have"], ["scripture", "Placeholder words for the first", "Mark 9:12-14"], ["scripture", "Placeholder words for the third", "Mark 9:12-14"], ["keyverse", "Placeholder words for the second", "Mark 9:12-14"],
              ["quote", "Nobody drifts home; you have to turn around.", "So here is the word"], ["points", "This week", "So here is the word"], ["question", "What would turning", "So here is the word"]]
      check(tag, "the ticked ones are in the deck, each at its paragraph", len(got) == len(want) and all(g[0] == x[0] and x[1] in g[1] and (g[2] or "").startswith(x[2]) for g, x in zip(got, want)), str(got))
      check(tag, "cues cover them without a gap", await page.evaluate(CUES) == [[1, 1], [2, 1], [3, 1], [4, 1], [5, 1], [6, 3], [9, 3]], str(await page.evaluate(CUES)))
      check(tag, "the section slide carries its number, and the passage belongs to its section", await page.evaluate("[S.slides[2].kicker, S.slides[5].sc.id, S.slides[7].sc.a].join()") == "Point I,scA,9:13", str(await page.evaluate("[S.slides[2].kicker, S.slides[5].sc.id, S.slides[7].sc.a].join()")))
      check(tag, "the dialog is closed, and says how to undo", not await page.is_visible("#gs-modal") and "11 slides added" in await page.evaluate("document.body.innerText"))
      await page.screenshot(path=str(OUT / f"genslides_added_{tag}.png"))
      check(tag, "a slide's cue line is not taken for a passage the sermon cites", await page.evaluate("quickChecks().filter(q => q.type === 'insertsc').map(q => q.ref).join()") == "Romans 8:28,Luke 15:20", str(await page.evaluate("quickChecks().map(q => q.ref)")))
      await page.evaluate("editSlide(3)"); await page.wait_for_timeout(200)
      check(tag, "one of them opens in the slide picker to change", await page.is_visible("#mk-modal") and await page.input_value("#mk-f-text") == "An open gate still has to be walked through.")
      await page.keyboard.press("Escape")
      # asked again now, Claude is told what the deck has, and nothing already there is offered
      await page.evaluate("document.querySelector('#tb-gen').click()"); await page.wait_for_selector("#gs-list .gs-item"); await page.wait_for_timeout(150)
      ask = await page.evaluate("__ask"); names = [c[0] for c in await page.evaluate(CARDS)]
      check(tag, "the next time, what the deck already says is left out", len(ask) == 2 and "3. (¶3) Point I The gate is open" in ask[1]["p"] and "its verses already have slides" in ask[1]["p"] and names == ["Not this, but this", "Scripture list", "Sermon outline", "Infographic"], str(names) + ask[1]["p"][ask[1]["p"].index("Slides already"):][:700])
      await page.keyboard.press("Escape"); await page.wait_for_timeout(50)
      check(tag, "Escape closes it with nothing added", not await page.is_visible("#gs-modal") and await page.evaluate("S.slides.length") == 11)
      await page.evaluate("document.querySelector('#ed-toolbar [data-cmd=\"undo\"]').click()"); await page.wait_for_timeout(500)
      check(tag, "one Undo takes them all out", await page.evaluate("S.slides.length") == 0 and await page.evaluate("document.querySelectorAll('#editor .pb-slide').length") == 0 and [x[:40] for x in (await page.evaluate("[...document.querySelector('#editor').children].map(e => blockText(e))"))][:4] == ["Good evening. Tonight we talk about comi", "Turn with me to Romans 8:28 and keep a f", "The gate is open", "An open gate does you no good until you "])
      # the same sermon again: the saved answer, until a fresh one is asked for
      await page.evaluate("document.querySelector('#tb-gen').click()"); await page.wait_for_selector("#gs-list .gs-item"); await page.wait_for_timeout(100)
      check(tag, "the same sermon uses the saved answer", await page.evaluate("__ask.length") == 2 and "saved answer" in await page.text_content("#gs-note"), str(await page.evaluate("__ask.length")))
      await page.evaluate("__mode = 'fail'"); await page.click("#gs-again"); await page.wait_for_timeout(800)
      check(tag, "a failure is said in the dialog, and can be tried again", await page.evaluate("__ask.length") == 3 and "Too many requests" in await page.text_content("#gs-list") and await page.is_visible("#gs-again") and await page.is_disabled("#gs-add"))
      await page.screenshot(path=str(OUT / f"genslides_fail_{tag}.png"))
      await page.evaluate("__mode = 'none'"); await page.click("#gs-again"); await page.wait_for_timeout(800)
      check(tag, "nothing to add is said plainly", "nothing to add" in await page.text_content("#gs-list"))
      await page.evaluate("__mode = 'ok'"); await page.click("#gs-again"); await page.wait_for_selector("#gs-list .gs-item"); await page.keyboard.press("Escape")
      # a sermon that opens with a passage whose slides are already there: the title still comes first
      await page.evaluate(SETUP, [SC + BODY.replace(SC, "").replace("Turn with me", "Turn over"), "Coming Home"]); await page.wait_for_timeout(300)
      await page.evaluate("""() => { const e = document.querySelector('#editor .pb-scripture [data-act="slidesmenu"]'); e.click(); }"""); await page.wait_for_timeout(200)
      await page.evaluate("""() => document.querySelector('#editor .pb-scripture [data-act="slkind"][data-k="plain"]').click()"""); await page.wait_for_timeout(500)
      had = await page.evaluate("S.slides.length")
      await page.evaluate("document.querySelector('#tb-gen').click()"); await page.wait_for_selector("#gs-list .gs-item"); await page.wait_for_timeout(100)
      await page.click("#gs-all"); await page.click("#gs-list .gs-item:has(b:text-is('Sermon title'))"); await page.click("#gs-add"); await page.wait_for_timeout(600)
      got = await page.evaluate(WHERE)
      check(tag, "a title goes ahead of an opening passage's slides", had == 2 and [g[0] for g in got] == ["title", "scripture", "scripture"] and await page.evaluate(CUES) == [[1, 3]], f"{had} {got}")
      # the words on screen stay where they were when slides are added above them
      await page.evaluate(SETUP, [BODY, "Coming Home"]); await page.wait_for_timeout(300)
      await page.evaluate("window.scrollTo(0, document.querySelectorAll('#editor h2')[1].getBoundingClientRect().top + scrollY - innerHeight / 2)"); await page.wait_for_timeout(300)
      y0 = await page.evaluate("document.querySelectorAll('#editor h2')[1].getBoundingClientRect().top")
      await page.evaluate("document.querySelector('#tb-gen').click()"); await page.wait_for_selector("#gs-list .gs-item"); await page.click("#gs-add"); await page.wait_for_timeout(700)
      y1 = await page.evaluate("document.querySelectorAll('#editor h2')[1].getBoundingClientRect().top")
      check(tag, "the words on screen stay put", abs(y1 - y0) < 60, f"{y0} -> {y1}")
      check(tag, "no errors", not errs, str(errs[:3])); await ctx.close()
    await b.close()
    print("ALL OK" if not bad else f"{bad} FAILED"); sys.exit(1 if bad else 0)
asyncio.run(main())
