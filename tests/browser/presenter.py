"""Scripture Presenter: a Bible from a Markdown file, #references in the manuscript, and slides that run through the book to the verses."""
import asyncio, pathlib, json, subprocess, tempfile, base64
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { readSc, setView, openSettings, liveDyn, parseBibleMd, bibleFind, ctxLayout, biblePathHint, renderSlide }); Object.defineProperty(window, 'S', { get: () => S }); Object.defineProperty(window, 'bibleSrc', { get: () => bibleSrc });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as td:
  (pathlib.Path(td) / "w.mjs").write_text(open(ROOT / "live" / "worker.js").read() + "\nexport { VIEWER };\n")
  VIEWER = subprocess.run(["node", "-e", f"import({json.dumps(str(pathlib.Path(td) / 'w.mjs'))}).then(m => process.stdout.write(m.VIEWER))"], capture_output=True, text=True, check=True).stdout
assert "\\" not in VIEWER and "${" not in VIEWER
# a made-up Bible, not Bible text, in the layouts a Markdown Bible comes in
def line(b, c, v): return f"Sample sentence {v} of {b} chapter {c}, set down plainly for the test."
MD = ["# The Sample Bible", "", "Some front matter that is not a verse.", "", "# John", "", "## Chapter 1", ""]
MD += [f"{v} {line('John', 1, v)}" for v in range(1, 31)]
MD += ["", "## Chapter 2", "", "### A section title", ""]
MD += [" ".join(f"**{v}** {line('John', 2, v)}" for v in range(1, 16)), "", " ".join(f"<sup>{v}</sup> {line('John', 2, v)}" for v in range(16, 31))]
MD += ["", "## John 3", ""] + [f"{v}. {line('John', 3, v)}" for v in range(1, 31)]
MD += ["", "## Chapter 4", ""] + [f"[{v}] {line('John', 4, v)}" for v in range(1, 201)]
MD += ["", "# The First Epistle of John", ""] + [f"1 John 1:{v} {line('First John', 1, v)}" for v in range(1, 11)] + [f"1 John 2:{v} {line('First John', 2, v)}" for v in range(1, 6)]
MD += ["", "# Jude", ""] + [f"{v} {line('Jude', 1, v)}" for v in range(1, 26)]
BIBLE = "\n".join(MD)
STAGE = """(() => { const box = document.querySelector('#cur-slide .slide'), col = box && box.querySelector('.ctx-col'); if (!col) return null;
  const a = box.getBoundingClientRect(), mid = a.top + a.height / 2, kids = [...col.children], on = kids.filter(e => e.classList.contains('on'));
  const near = kids.reduce((best, e) => { const r = e.getBoundingClientRect(), d = Math.abs((r.top + r.bottom) / 2 - mid); return d < best[1] ? [e.dataset.k, d] : best; }, ['', 1e9])[0];
  const off = on.length ? ((on[0].getBoundingClientRect().top + on[on.length - 1].getBoundingClientRect().bottom) / 2 - mid) / a.height : null;
  return { n: kids.length, first: kids[0].dataset.k, on: on.map(e => e.dataset.k).join(','), near, off: off == null ? null : Math.round(off * 1000) / 1000, run: box._run || null, moving: !!box._ctxAnim }; })()"""
VSTATE = """(() => { const box = document.querySelector('#dy .sl'), col = box && box.querySelector('.col'); if (!col || document.querySelector('#dy').hidden) return null;
  const a = box.getBoundingClientRect(), mid = a.top + a.height / 2, kids = [...col.children], on = kids.filter(e => e.classList.contains('on'));
  const near = kids.reduce((best, e) => { const r = e.getBoundingClientRect(), d = Math.abs((r.top + r.bottom) / 2 - mid); return d < best[1] ? [e.dataset.k, d] : best; }, ['', 1e9])[0];
  const off = on.length ? ((on[0].getBoundingClientRect().top + on[on.length - 1].getBoundingClientRect().bottom) / 2 - mid) / a.height : null;
  return { n: kids.length, on: on.map(e => e.dataset.k).join(','), near, off: off == null ? null : Math.round(off * 1000) / 1000 }; })()"""
CHROW = "q => { const r = document.querySelector(q + (q.includes('#dy') ? ' .row.r1' : ' .pr-chs')); return r ? Math.round(+getComputedStyle(r).opacity * 100) / 100 : null; }"
NAV = """(q => { const box = document.querySelector(q), rows = box ? [...box.querySelectorAll(q.includes('#dy') ? '.strip' : '.pr-strip')] : []; if (rows.length < 2) return null;
  const a = box.getBoundingClientRect(), mid = a.left + a.width / 2;
  return rows.map(st => { const kids = [...st.children], on = kids.find(e => e.classList.contains('on')); const near = kids.reduce((b2, e) => { const r = e.getBoundingClientRect(), d = Math.abs((r.left + r.right) / 2 - mid); return d < b2[1] ? [e.textContent, d] : b2; }, ['', 1e9]); return { n: kids.length, on: on ? on.textContent : '', near: near[0], off: Math.round(near[1]) }; }); })"""
JPEG = base64.b64decode("/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=")
TYPE_AT = """i => { const ps = [...document.querySelectorAll('#editor > p')].filter(p => p.textContent.trim().length > 40), p = ps[i]; p.scrollIntoView({ block: 'center' }); const r = document.createRange(); r.selectNodeContents(p); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.querySelector('#editor').focus(); }"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch(); sent = None
    for w, h, scheme in [(1400, 850, "light"), (1400, 850, "dark"), (390, 780, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script("window.claude = { use: async n => null };")
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
      # before a file is chosen, # says where to add one
      await page.click("#sub-edit"); await page.wait_for_timeout(300)
      await page.evaluate(TYPE_AT, 1); await page.keyboard.type(" #john 2:5-8"); await page.keyboard.press("Tab"); await page.wait_for_timeout(500)
      check(f"{tag} with no Bible file, # asks for one and leaves the text", await page.evaluate("!document.querySelector('#editor .pb-scripture')") and "#john 2:5-8" in await page.evaluate("document.querySelector('#editor').textContent"))
      for _ in range(12): await page.keyboard.press("Backspace")
      # Settings: choose the file
      await page.evaluate("openSettings()"); await page.wait_for_timeout(400)
      await page.evaluate("document.querySelector('#set-tab-scripture') && document.querySelector('#set-tab-scripture').click()"); await page.wait_for_timeout(200)
      await page.evaluate("document.querySelector('#set-bible').scrollIntoView({ block: 'center' })")
      # first as a folder of files by chapter and by book, the way some Markdown Bibles come
      hints = await page.evaluate("['Bible/43 - John/John 03.md', 'John/3.md', 'John 3.md', 'NT/62 1 John/1 John 2.md', '1John2.md', 'Psalms/Psalm 119.md', 'Jude.md', '65_Jude/Jude_1.md', 'Genesis/Ch 12.md', 'README.md'].map(p => { const h = biblePathHint(p); return (h.book || '-') + ' ' + (h.ch || '-'); })")
      check(f"{tag} a file's place says what it holds {hints}", hints == ["John 3", "John 3", "John 3", "1 John 2", "1 John 2", "Psalm 119", "Jude -", "Jude 1", "Genesis 12", "- -"])
      with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td) / "Sample Bible"; (root / "43 - John").mkdir(parents=True); (root / "62 - 1 John").mkdir(); (root / "65 - Jude").mkdir()
        (root / "README.md").write_text("# About\n\nThis folder holds a sample.\n")
        (root / "43 - John" / "John 01.md").write_text("---\ntitle: John 1\n---\n\n# The Gospel of John\n\n" + "\n".join(f"{v} {line('John', 1, v)}" for v in range(1, 31)))
        (root / "43 - John" / "John 02.md").write_text("# A title that is not a book\n\n" + " ".join(f"**{v}** {line('John', 2, v)}" for v in range(1, 31)))
        (root / "43 - John" / "John 03.md").write_text("\n\n".join(f"###### {v}\n{line('John', 3, v)}" for v in range(1, 31)))
        (root / "43 - John" / "John 10.md").write_text("\n".join(f"{v} {line('John', 10, v)}" for v in range(1, 6)))
        (root / "62 - 1 John" / "1 John 1.md").write_text("\n".join(f"{v} {line('First John', 1, v)}" for v in range(1, 11)))
        (root / "65 - Jude" / "Jude.md").write_text("\n".join(f"{v} {line('Jude', 1, v)}" for v in range(1, 26)))
        fold = False
        try: await page.set_input_files("#set-bible-dir", str(root)); fold = True
        except Exception as e: print("    folder upload not available here:", str(e)[:80])
        if fold:
          await page.wait_for_timeout(900); st = await page.evaluate("document.querySelector('#set-bible-status').textContent")
          gf = await page.evaluate("({ order: bibleSrc.order, per: bibleSrc.order.map(b => bibleSrc.books[b].length), chs: [...new Set(bibleSrc.books['John'].map(x => x[0]))], v3: bibleSrc.books['John'].find(x => x[0] === 3 && x[1] === 16), name: bibleSrc.name })")
          print("   ", tag, "folder:", st, gf)
          check(f"{tag} a folder of chapter files is read as one Bible", gf["order"] == ["John", "1 John", "Jude"] and gf["per"] == [95, 10, 25] and gf["chs"] == [1, 2, 3, 10] and gf["v3"] == [3, 16, line("John", 3, 16)] and "Sample Bible" in gf["name"] and "6 files" in gf["name"])
          await page.screenshot(path=str(OUT / f"presenter_folder_{tag}.png"))
      await page.set_input_files("#set-bible-file", files=[{"name": "sample-bible.md", "mimeType": "text/markdown", "buffer": BIBLE.encode()}]); await page.wait_for_timeout(800)
      st = await page.evaluate("document.querySelector('#set-bible-status').textContent")
      got = await page.evaluate("({ order: bibleSrc.order, n: bibleSrc.n, per: bibleSrc.order.map(b => bibleSrc.books[b].length), j2: bibleSrc.books['John'].filter(x => x[0] === 2).length, j4: bibleSrc.books['John'].filter(x => x[0] === 4).length, t: bibleSrc.books['John'][44], f: bibleSrc.books['1 John'][10] })")
      print("   ", tag, st, got["order"], got["per"])
      check(f"{tag} every layout of verse is read", got["order"] == ["John", "1 John", "Jude"] and got["per"] == [290, 15, 25] and got["j2"] == 30 and got["j4"] == 200 and got["t"] == [2, 15, line("John", 2, 15)] and got["f"][:2] == [2, 1])
      check(f"{tag} Settings says what was read", "3 books" in st and "330 verses" in st and "sample-bible.md" in st)
      await page.screenshot(path=str(OUT / f"presenter_settings_{tag}.png"))
      finds = await page.evaluate("['John 2:5-8', 'John 3', 'John 1:29-2:2', 'Jude 1:20-21', '1 John 2:3', 'John 9:1', 'Mark 1:1'].map(r => { const h = bibleFind(r); return h ? h.list[h.a].slice(0, 2).join(':') + '-' + h.list[h.z].slice(0, 2).join(':') : null; })")
      check(f"{tag} references are found {finds}", finds == ["2:5-2:8", "3:1-3:30", "1:29-2:2", "1:20-1:21", "2:3-2:3", None, None])
      await page.evaluate("document.querySelector('#set-cancel').click()"); await page.wait_for_timeout(500)
      await page.evaluate("setView('edit')"); await page.wait_for_timeout(400)
      # #reference and Tab
      await page.evaluate(TYPE_AT, 1); await page.keyboard.type(" #john 2:5-8"); await page.wait_for_timeout(300)
      hint = await page.evaluate("document.querySelector('#sc-hint').hidden ? '' : document.querySelector('#sc-hint').textContent")
      await page.keyboard.press("Tab"); await page.wait_for_timeout(800)
      sec = await page.evaluate("(() => { const e = document.querySelector('#editor .pb-scripture'); if (!e) return null; const id = e.dataset.id; return { kicker: e.querySelector('.pb-sc-kicker').textContent, ref: e.dataset.ref, pres: e.dataset.pres, vn: [...e.querySelectorAll('.pb-sc-body .vn')].map(v => v.textContent).join('+'), foot: e.querySelector('.pb-sc-foot').textContent, left: document.querySelector('#editor').textContent.includes('#john'), slides: S.slides.filter(s => s.sc && s.sc.id === id).map(s => [s.look, s.pr && s.pr.book, s.ctx.f.map(u => u.k).join('+')]) }; })()")
      print("   ", tag, "hint:", hint, sec)
      check(f"{tag} the hint offers Scripture Presenter", "John 2:5-8" in hint and "Presenter" in hint)
      check(f"{tag} #john 2:5-8 becomes a Scripture Presenter section from the file", sec and sec["kicker"] == "Scripture Presenter" and sec["ref"] == "John 2:5-8" and sec["pres"] == "1" and sec["vn"] == "5+6+7+8" and "your Bible file" in sec["foot"] and not sec["left"])
      check(f"{tag} with scrolling slides, one verse to a slide, marked for the presenter", sec and sec["slides"] == [["context", "John", "2:5"], ["context", "John", "2:6"], ["context", "John", "2:7"], ["context", "John", "2:8"]])
      # a second one further on, in the same book
      await page.evaluate(TYPE_AT, 4); await page.keyboard.press("Enter"); await page.keyboard.type("#john 4:150"); await page.keyboard.press("Enter"); await page.wait_for_timeout(800)
      n2 = await page.evaluate("document.querySelectorAll('#editor .pb-scripture').length")
      check(f"{tag} on a line of its own, Enter does it too", n2 == 2 and await page.evaluate("document.querySelectorAll('#editor .pb-scripture')[1].dataset.ref") == "John 4:150")
      await page.evaluate("document.querySelector('#editor .pb-scripture').scrollIntoView({ block: 'center' })"); await page.screenshot(path=str(OUT / f"presenter_section_{tag}.png"))
      idx = await page.evaluate("S.slides.map((s, i) => s.pr ? i : -1).filter(i => i >= 0)")
      # Present: the first slide runs in from the start of the book
      await page.evaluate("setView('present')"); await page.wait_for_timeout(800)
      for _ in range(60):
        if await page.evaluate("+document.querySelector('#cur-slide').dataset.idx") >= idx[0]: break
        await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(60)
      await page.wait_for_timeout(120); t0 = await page.evaluate(STAGE); n0 = await page.evaluate(NAV, "#cur-slide .slide"); c0 = await page.evaluate(CHROW, "#cur-slide .slide"); await page.screenshot(path=str(OUT / f"presenter_run_{tag}.png"))
      await page.wait_for_timeout(700); t1 = await page.evaluate(STAGE); n1 = await page.evaluate(NAV, "#cur-slide .slide"); c1 = await page.evaluate(CHROW, "#cur-slide .slide")
      trail = []
      for _ in range(14):
        await page.wait_for_timeout(120); q = await page.evaluate(NAV, "#cur-slide .slide"); trail.append((await page.evaluate(CHROW, "#cur-slide .slide"), q[1]["near"], q[0]["near"]))
      await page.wait_for_timeout(2700); t2 = await page.evaluate(STAGE); n2b = await page.evaluate(NAV, "#cur-slide .slide"); c2 = await page.evaluate(CHROW, "#cur-slide .slide")
      print("   ", tag, "chapters", c0, c1, trail, c2)
      landed = [x for x in trail if x[0] > 0.5]
      check(f"{tag} coming from another book, the chapters are away while the books travel", c0 < 0.05 and c1 < 0.05)
      check(f"{tag} on landing they fade in at chapter 1, then run along to chapter 2", landed and landed[0][1] == "1" and landed[0][2] == "John" and c2 == 1)
      shape = await page.evaluate("(() => { const r = document.querySelector('#cur-slide .slide').getBoundingClientRect(); return r.width / r.height; })()")
      check(f"{tag} the slide is 16 by 9 ({shape:.3f})", abs(shape - 16 / 9) < 0.02)
      print("   ", tag, "bar", n0, n1, n2b)
      fit = await page.evaluate("[...document.querySelectorAll('#cur-slide .pr-row')].map(r => { const a = r.getBoundingClientRect(), on = r.querySelector('span.on').getBoundingClientRect(); return [Math.round((on.top - a.top) * 10) / 10, Math.round((a.bottom - on.bottom) * 10) / 10, Math.round(a.height * 10) / 10]; })")
      check(f"{tag} the names sit inside their rows at this size, not pushed out of them {fit}", all(t >= -0.6 and b2 >= -0.6 for t, b2, _ in fit))
      check(f"{tag} the bar holds all 66 books and this book's 21 chapters", n0 and n0[0]["n"] == 66 and n0[1]["n"] == 21)
      check(f"{tag} it starts back at Genesis with nothing marked, and travels through the books", n0[0]["on"] == "" and n0[0]["near"] not in ("John",) and n1[0]["near"] != n0[0]["near"])
      check(f"{tag} and rests with John and chapter 2 marked in the middle", n2b[0]["on"] == "John" and n2b[0]["near"] == "John" and n2b[0]["off"] <= 2 and n2b[1]["on"] == "2" and n2b[1]["near"] == "2" and n2b[1]["off"] <= 2)
      print("   ", tag, "run", t0, t1, t2)
      check(f"{tag} it starts at the beginning of the book, nothing lit yet", t0 and t0["first"] == "1:1" and t0["run"] and t0["run"]["key"] == "1:1" and t0["on"] == "" and t0["moving"] and t0["near"].startswith("1:"))
      check(f"{tag} runs through the book", t1 and t1["moving"] and t1["near"] != t0["near"])
      check(f"{tag} and comes to rest on the verses, at full strength", t2 and not t2["moving"] and t2["on"] == "2:5" and abs(t2["off"]) < 0.02)
      await page.screenshot(path=str(OUT / f"presenter_rest_{tag}.png"))
      # the next slide of the passage scrolls as scrolling slides do
      await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(1500); t3 = await page.evaluate(STAGE)
      check(f"{tag} the next slide of the passage scrolls on {t3 and t3['on']}", t3 and t3["on"] == "2:6" and abs(t3["off"]) < 0.02 and not t3["run"])
      # the second passage starts from where the sermon last was in the book, and a long way is shortened
      for _ in range(60):
        if await page.evaluate("+document.querySelector('#cur-slide').dataset.idx") >= idx[4]: break
        await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(60)
      await page.wait_for_timeout(100); u0 = await page.evaluate(STAGE); m0 = await page.evaluate(NAV, "#cur-slide .slide"); await page.wait_for_timeout(5200); u1 = await page.evaluate(STAGE); m1 = await page.evaluate(NAV, "#cur-slide .slide")
      check(f"{tag} within the book the books stay put and the chapters travel from 2 to 4 {m0[1]} {m1[1]}", (await page.evaluate(CHROW, "#cur-slide .slide")) == 1 and m0[0]["on"] == "John" and m0[1]["on"] == "" and m0[1]["near"] in ("2", "3") and m1[1]["on"] == "4" and m1[1]["off"] <= 2)
      print("   ", tag, "second", u0, u1)
      check(f"{tag} the second passage starts from the last one shown", u0 and u0["run"] and u0["run"]["key"] == "2:8" and u0["first"] == "2:8")
      check(f"{tag} a long way is shown as its start and its end", u0 and u0["n"] < 160)
      check(f"{tag} and it rests on its verse", u1 and u1["on"] == "4:150" and abs(u1["off"]) < 0.02 and not u1["moving"])
      # in a deck of another shape (4 by 3), presenter slides stay 16 by 9 and the others keep the deck's shape
      shapes = await page.evaluate("(i => { const keep = S.aspect; S.aspect = 4 / 3; const f = k => { const b = renderSlide(k); document.body.append(b); b.style.width = '400px'; const r = b.getBoundingClientRect(); b.remove(); return Math.round(r.width / r.height * 100) / 100; }; const out = [f(i), f(0), liveDyn(i).aspect]; S.aspect = keep; return out; })", idx[0])
      check(f"{tag} in a 4 by 3 deck the presenter slide is still 16 by 9 {shapes}", shapes[0] == 1.78 and shapes[1] == 1.33 and abs(shapes[2] - 16 / 9) < 0.001)
      # back up from the second passage to the first: the text scrolls up from where it was, and the chapters travel back
      await page.evaluate("document.querySelector('#btn-prev').click()"); await page.wait_for_timeout(150)
      for _ in range(40):
        if await page.evaluate("+document.querySelector('#cur-slide').dataset.idx") <= idx[3]: break
        await page.evaluate("document.querySelector('#btn-prev').click()"); await page.wait_for_timeout(60)
      await page.wait_for_timeout(120); k0 = await page.evaluate(STAGE); kn0 = await page.evaluate(NAV, "#cur-slide .slide"); await page.wait_for_timeout(500); k1 = await page.evaluate(STAGE)
      await page.wait_for_timeout(4800); k2 = await page.evaluate(STAGE); kn2 = await page.evaluate(NAV, "#cur-slide .slide")
      print("   ", tag, "back", k0, k1, k2, kn0[1], kn2[1])
      check(f"{tag} going back, the text runs up from the verse it was on", k0 and k0["run"] and k0["run"]["key"] == "4:150" and k0["moving"] and k0["on"] == "" and k1["moving"] and k1["near"] != k0["near"])
      check(f"{tag} and rests on the last verse of the earlier passage", k2 and k2["on"] == "2:8" and abs(k2["off"]) < 0.02 and not k2["moving"])
      check(f"{tag} with the chapters travelling back from 4 to 2", kn0[1]["on"] == "" and kn0[1]["near"] in ("4", "3") and kn2[1]["on"] == "2" and kn2[1]["off"] <= 2)
      dyn = await page.evaluate("i => { const d = liveDyn(i); return d && { run: d.run, b: d.b.length, f: d.f.map(u => u.k), g: d.g, len: JSON.stringify(d).length }; }", idx[0])
      check(f"{tag} the live view is sent the run {dyn}", dyn and dyn["run"] and dyn["run"]["key"] == "1:1" and dyn["b"] == 34 and dyn["len"] < 90000)
      if sent is None: sent = await page.evaluate("ix => ix.map(i => liveDyn(i))", idx)
      # each passage chooses how it is reached: scroll speed, or a jump straight to it
      await page.evaluate("setView('edit')"); await page.wait_for_timeout(400)
      S1 = "document.querySelector('#editor .pb-scripture')"
      await page.evaluate(S1 + ".scrollIntoView({ block: 'center' })"); await page.evaluate(S1 + ".querySelector('.pb-sc-sl-btn').click()"); await page.wait_for_timeout(300)
      opts = await page.evaluate("[...document.querySelectorAll('#editor .pb-sc-sl-panel [data-act=prgo], #editor .pb-sc-sl-panel [data-act=prspeed]')].map(b => b.dataset.k + (b.getAttribute('aria-checked') === 'true' ? '*' : ''))")
      check(f"{tag} the passage's menu offers scroll or jump, and a speed, scrolling at the usual speed to begin {opts}", opts == ["scroll*", "jump", "slower", "slow", "normal*", "fast"])
      await page.screenshot(path=str(OUT / f"presenter_go_{tag}.png"))
      base = dyn["run"]["secs"]
      await page.evaluate(S1 + ".querySelector('[data-act=prspeed][data-k=slower]').click()"); await page.wait_for_timeout(400)
      full = await page.evaluate("i => liveDyn(i).run.secs", idx[0])   # very slow is the run's whole length; the other speeds are parts of it
      await page.evaluate(S1 + ".querySelector('[data-act=prspeed][data-k=fast]').click()"); await page.wait_for_timeout(400)
      fast = await page.evaluate("i => ({ secs: liveDyn(i).run.secs, pr: S.slides[i].pr, go: document.querySelector('#editor .pb-scripture').dataset.go })", idx[0])
      await page.evaluate(S1 + ".querySelector('[data-act=prspeed][data-k=slow]').click()"); await page.wait_for_timeout(400)
      slow = await page.evaluate("i => liveDyn(i).run.secs", idx[0])
      check(f"{tag} fast and slow change how long the run takes ({fast['secs']:.2f}s, {base:.2f}s, {slow:.2f}s)", abs(fast["secs"] - max(0.6, full * 0.18)) < 0.01 and abs(slow - full * 0.55) < 0.01 and abs(base - max(0.6, full * 0.28)) < 0.01 and fast["secs"] <= base < slow and fast["pr"]["speed"] == "fast" and fast["go"] == "scroll:fast")
      await page.evaluate(S1 + ".querySelector('[data-act=prspeed][data-k=slower]').click()"); await page.wait_for_timeout(400)
      sf = await page.evaluate("i => ({ secs: liveDyn(i).run.secs, go: document.querySelector('#editor .pb-scripture').dataset.go, on: document.querySelector('#editor .pb-sc-sl-panel [data-act=prspeed][aria-checked=true]').textContent.trim() })", idx[0])
      check(f"{tag} very slow is slower still ({sf['secs']:.2f}s against {slow:.2f}s slow) {sf['go']}", 1.6 <= full <= 4.2 and sf["secs"] == full and sf["secs"] > slow and sf["go"] == "scroll:slower" and sf["on"] == "Very slow")
      old = await page.evaluate("() => { const e = document.querySelector('#editor .pb-scripture'), was = e.dataset.go; e.dataset.go = 'scroll:superfast'; const g = readSc(e).go.speed; e.dataset.go = was; return g; }")
      check(f"{tag} a passage saved as super fast is now fast ({old})", old == "fast")
      await page.evaluate(S1 + ".querySelector('[data-act=prgo][data-k=jump]').click()"); await page.wait_for_timeout(400)
      jd = await page.evaluate("i => { const d = liveDyn(i); return { run: d.run || null, jump: d.nav.jump, pr: S.slides[i].pr.mode, go: document.querySelector('#editor .pb-scripture').dataset.go, speedRow: document.querySelectorAll('#editor .pb-sc-sl-panel [data-act=prspeed]').length, other: S.slides[" + str(idx[4]) + "].pr.mode || 'scroll' }; }", idx[0])
      check(f"{tag} jump is kept on the passage and its slides, and only on that passage {jd}", jd == {"run": None, "jump": True, "pr": "jump", "go": "jump", "speedRow": 0, "other": "scroll"})
      await page.evaluate("setView('present')"); await page.wait_for_timeout(700)
      await page.evaluate("document.querySelector('#manuscript').scrollTop = 0"); await page.wait_for_timeout(500)
      for _ in range(60):
        if await page.evaluate("+document.querySelector('#cur-slide').dataset.idx") >= idx[0]: break
        await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(60)
      await page.wait_for_timeout(150); j0 = await page.evaluate(STAGE); jn = await page.evaluate(NAV, "#cur-slide .slide")
      check(f"{tag} set to jump, the passage is simply there: verses lit, the book and chapter marked, nothing moving {j0 and j0['on']}", j0 and j0["on"] == "2:5" and not j0["moving"] and abs(j0["off"]) < 0.02 and jn[0]["on"] == "John" and jn[0]["off"] <= 2 and jn[1]["on"] == "2")
      await page.evaluate("document.querySelector('#btn-next').click()"); await page.wait_for_timeout(300); j1 = await page.evaluate(STAGE); await page.wait_for_timeout(1200); j2 = await page.evaluate(STAGE)
      check(f"{tag} its own slides still scroll from one to the next", j1 and j1["moving"] and j2["on"] == "2:6" and abs(j2["off"]) < 0.02)
      check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
    # the live viewer: the same run
    state = { "live": True, "title": "T", "cur": 0, "count": 4, "hashes": ["a", "b", "c", "d"], "dyn": [1, 2, 3], "ver": 1 }; sent = [sent[0], sent[1], sent[4]]
    ctx = await b.new_context(viewport={"width": 1280, "height": 720}); page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
    async def vr(r):
      u = r.request.url
      if u.endswith("/v/abcdefgh"): await r.fulfill(body=VIEWER, content_type="text/html")
      elif "/state" in u: await r.fulfill(body=json.dumps(state), content_type="application/json")
      elif "/data/" in u: await r.fulfill(body=json.dumps(sent[int(u.split("/data/")[1].split("?")[0]) - 1]), content_type="application/json")
      elif "/img/" in u: await r.fulfill(body=JPEG, content_type="image/jpeg")
      else: await r.abort()
    await page.route("**/*", vr)
    async def show(i):
      state.update(cur=i, ver=state["ver"] + 1)
      for _ in range(80):
        await page.wait_for_timeout(40)
        if await page.evaluate("last && last.cur") == i and await page.evaluate("!document.querySelector('#dy').hidden"): break
    await page.goto("https://live.test/v/abcdefgh"); await page.wait_for_timeout(2200)
    await show(1);
    await page.wait_for_timeout(120); v0 = await page.evaluate(VSTATE); w0 = await page.evaluate(NAV, "#dy .sl"); vc0 = await page.evaluate(CHROW, "#dy .sl"); await page.screenshot(path=str(OUT / "presenter_viewer_run.png"))
    await page.wait_for_timeout(600); v1 = await page.evaluate(VSTATE); await page.wait_for_timeout(4200); v2 = await page.evaluate(VSTATE); w2 = await page.evaluate(NAV, "#dy .sl"); await page.screenshot(path=str(OUT / "presenter_viewer_rest.png"))
    print("    viewer bar", w0, w2); vc2 = await page.evaluate(CHROW, "#dy .sl")
    check(f"viewer: the chapters are away for the journey and back on landing ({vc0} -> {vc2})", vc0 is not None and vc0 < 0.05 and vc2 == 1)
    await page.set_viewport_size({"width": 480, "height": 270}); await page.wait_for_timeout(400)
    vfit = await page.evaluate("[...document.querySelectorAll('#dy .row')].map(r => { const a = r.getBoundingClientRect(), on = r.querySelector('span.on').getBoundingClientRect(); return [Math.round((on.top - a.top) * 10) / 10, Math.round((a.bottom - on.bottom) * 10) / 10]; })")
    await page.screenshot(path=str(OUT / "presenter_viewer_small.png")); await page.set_viewport_size({"width": 1280, "height": 720}); await page.wait_for_timeout(300)
    check(f"viewer: in a small window the names still sit inside their rows {vfit}", all(t >= -0.6 and b2 >= -0.6 for t, b2 in vfit))
    check("viewer: the bar travels from Genesis and rests on John, chapter 2", w0 and w0[0]["n"] == 66 and w0[0]["on"] == "" and w0[0]["near"] != "John" and w2[0]["on"] == "John" and w2[0]["off"] <= 2 and w2[1]["on"] == "2" and w2[1]["off"] <= 2)
    print("    viewer", v0, v1, v2)
    check("viewer: starts at the beginning of the book, nothing lit", v0 and v0["on"] == "" and v0["near"].startswith("1:"))
    check("viewer: runs through the book", v1 and v1["near"] != v0["near"])
    check("viewer: rests on the verses", v2 and v2["on"] == "2:5" and abs(v2["off"]) < 0.02)
    await show(2); await page.wait_for_timeout(1500); v3 = await page.evaluate(VSTATE)
    check("viewer: the next slide scrolls on", v3 and v3["on"] == "2:6" and abs(v3["off"]) < 0.02)
    # viewer: on to the second passage, then back to the first passage's nearby verse, scrolling up
    await show(3); await page.wait_for_timeout(5200); x0 = await page.evaluate(VSTATE); xb0 = await page.evaluate(NAV, "#dy .sl")
    check(f"viewer: the second passage is reached {x0 and x0['on']}", x0 and x0["on"] == "4:150" and xb0[1]["on"] == "4")
    await show(2); await page.wait_for_timeout(150); y0 = await page.evaluate(NAV, "#dy .sl"); await page.wait_for_timeout(2500); y1 = await page.evaluate(VSTATE); y2 = await page.evaluate(NAV, "#dy .sl")
    check(f"viewer: going back, the chapters travel back from 4 to 2 {y0[1]} {y2[1]}", y0[1]["on"] == "" and y0[1]["near"] in ("4", "3") and y2[1]["on"] == "2" and y1["on"] == "2:6" and abs(y1["off"]) < 0.02)
    await show(1); await page.wait_for_timeout(120); z0 = await page.evaluate(VSTATE); await page.wait_for_timeout(1400); z1 = await page.evaluate(VSTATE)
    check(f"viewer: back a slide within the passage scrolls up {z1 and z1['on']}", z1 and z1["on"] == "2:5" and abs(z1["off"]) < 0.02)
    check(f"viewer: no page errors {errs}", not errs)
    await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
