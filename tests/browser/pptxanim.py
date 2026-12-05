"""Save PowerPoint with animations: a passage shown in context goes in as one picture a slide, the same size and name on each,
placed so that slide's verses sit in the middle, with the Morph transition between them. A Scripture Presenter passage also
carries its bar of books and chapters, and its first slide runs through the book: the slide before holds the column and the
stretch of the book off its edge, for Morph to bring through. PowerPoint itself is not here, so this checks the file: well
formed, the pictures where the app puts the verses and the bar, Morph where it belongs, and every other slide as the ordinary
export writes it. Open tests/out/export-animated.pptx and export-presenter.pptx in PowerPoint to see the motion itself."""
import asyncio, pathlib, base64, io, json, re, zipfile
import xml.etree.ElementTree as ET
ROOT = pathlib.Path(__file__).resolve().parents[2]
NM = ROOT / "tests" / "node" / "node_modules"
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { openPicker, slideCanvas, pptxRuns, deckEdited, setBible: v => { bibleSrc = v; } }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
JSZIP = open(NM / "jszip" / "dist" / "jszip.min.js").read()
H2C = open(NM / "html2canvas" / "dist" / "html2canvas.min.js").read()   # npm install --no-save html2canvas@1.4.1 in tests/node
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
INIT = """window.__saved = null;
window.claude = { use: async n => n === 'downloads' ? { save: async o => { const b = o.data; window.__saved = { name: o.filename, size: b.size, b64: await new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result.split(',')[1]); f.readAsDataURL(b); }) }; } } : null };"""
PICK = """(() => { const lines = ['The first line of a sample passage for the test.', 'A second line follows it, a little longer than the first one was.', 'The third line is short.', 'Here the fourth line carries the thought a step further along.', 'A fifth line comes next in order.', 'The sixth line turns toward the close of the sample.', 'Seventh, a line that is nearly the last of them.', 'And the eighth line ends the sample passage.'];
  const t = lines.map((l, i) => `{{${i + 1}}} ${l} `).join('').trim(), d = { id: 'tctx', ref: 'Sample 1:1-8', ver: 'ESV', texts: { ESV: { t, s: 'typed' } } };
  openPicker({ kind: 'scripture', d, ref: d.ref, ver: d.ver, tokens: t, text: t.replace(/\\{\\{\\d+\\}\\}\\s*/g, ''), target: document.querySelector('#editor p') }); })()"""
# A Scripture Presenter deck on a made-up Bible (not Bible text): a passage reached from the start of its book, one reached from
# the passage before in the same book, one in another book straight after it, and one set to jump.
PRES = """(() => { const th = { bg:'#1a1510', bg2:'#4a3218', fg:'#f6efe2', accent:'#e8b45a', head:'Lora', body:'Lora', tex:'lines' };
  const line = (b, c, v) => `Sample sentence ${v} of ${b} chapter ${c}, set down plainly for the test.`;
  const mk = (book, chs) => { const out = []; chs.forEach((n, ci) => { for (let v = 1; v <= n; v++) out.push([ci + 1, v, line(book, ci + 1, v)]); }); return out; };
  setBible({ name: 'Sample', ver: 'TST', books: { John: mk('John', [30, 30, 30, 40]), Jude: mk('Jude', [25]) }, order: ['John', 'Jude'], n: 155 });
  const st = t => ({ theme: th, notes: '', body: [], made: 'statement', title: t, text: t });
  const pv = (id, book, ch, v, pr) => ({ theme: th, notes: '', body: [], made: 'scripture', look: 'context', title: `${book} ${ch}:${v}`, ref: `${book} ${ch}:${v}`, ver: 'TST', sc: { id }, pr: { book, ...pr },
    text: `{{${v}}} ${line(book, ch, v)}`, ctx: { size: 4, b: [], a: [], f: [{ k: `${ch}:${v}`, t: `{{${v === 1 ? ch + ':1' : v}}} ${line(book, ch, v)}` }] } });
  S.slides = [st('Before the first passage'), pv('p1', 'John', 3, 16, {}), pv('p1', 'John', 3, 17, {}), pv('p1', 'John', 3, 18, {}), st('Between two passages'),
    pv('p2', 'John', 4, 5, { speed: 'fast' }), pv('p2', 'John', 4, 6, { speed: 'fast' }), pv('p3', 'Jude', 1, 3, {}), pv('p3', 'Jude', 1, 4, {}),
    pv('p4', 'John', 2, 2, { mode: 'jump' }), pv('p4', 'John', 2, 3, { mode: 'jump' }), st('After the last passage')];
  S.aspect = 16 / 9; deckEdited(); })()"""
# every picture on a saved slide drawn where the file places it, over the slide's background, beside the app's own picture of the
# slide; returns how far the saved one sits from the app's, up or down in the middle of the slide and left or right along the bar
COMPOSE2 = """async a => {
  const img = b64 => new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = 'data:image/png;base64,' + b64; });
  const W = 1920, H = 1080, c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d');
  x.drawImage(await img(a.bg), 0, 0, W, H); for (const p of a.pics) x.drawImage(await img(p.b64), p.x * W, p.y * H, p.w * W, p.h * H);
  const app = await slideCanvas(a.index, W);
  const lum = (cv, x0, y0, w, h, across) => { const d = cv.getContext('2d').getImageData(x0, y0, w, h).data, n = across ? w : h, out = new Float64Array(n); for (let y = 0; y < h; y++) for (let k = 0; k < w; k++) { const i = (y * w + k) * 4; out[across ? k : y] += d[i] + d[i + 1] + d[i + 2]; } return out; };
  const shift = (A, B) => { const miss = d => { let t = 0; for (let k = 40; k < A.length - 40; k++) t += Math.abs(A[k] - B[k + d]); return t; }; let best = 0; for (let d = -30; d <= 30; d++) if (miss(d) < miss(best)) best = d; return best; };
  // Along the bar, the lit book and the lit chapter are found by their color and their middles compared. (The app's picture is drawn
  // by html2canvas, which leaves out the fades, so verses show through its bar; they are not that color.)
  const lit = (cv, y0, y1) => { const x0 = Math.round(W * 0.2), w = Math.round(W * 0.6), d = cv.getContext('2d').getImageData(x0, y0, w, y1 - y0).data; let n = 0, t = 0; for (let y = 0; y < y1 - y0; y++) for (let k = 0; k < w; k++) { const i = (y * w + k) * 4; if (d[i] > 150 && d[i + 1] > 100 && d[i] - d[i + 2] > 70) { n++; t += x0 + k; } } return n > 20 ? t / n : null; };
  const rows = [[31, 68], [89, 120]].map(([y0, y1]) => [lit(app, y0, y1), lit(c, y0, y1)]), dx = Math.max(...rows.map(([p, q]) => p == null && q == null ? 0 : p == null || q == null ? 999 : Math.abs(p - q)));
  const mid = [0, Math.round(H * 0.3), W, Math.round(H * 0.4), false];
  return { dy: shift(lum(app, ...mid), lum(c, ...mid)), dx: Math.round(dx * 10) / 10, rows, made: c.toDataURL('image/jpeg', 0.85).split(',')[1], app: app.toDataURL('image/jpeg', 0.85).split(',')[1] };
}"""
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
def png_size(b): return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
def slides_of(z):
  n = len([x for x in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", x)])
  return [z.read(f"ppt/slides/slide{k}.xml").decode() for k in range(1, n + 1)]
def pics(z, k, xml):   # the pictures on slide k: name, place in fractions of the slide, and the picture file
  root = ET.fromstring(xml); rels = ET.fromstring(z.read(f"ppt/slides/_rels/slide{k}.xml.rels")); tgt = {r.get("Id"): r.get("Target") for r in rels}
  pres = ET.fromstring(z.read("ppt/presentation.xml")); sz = pres.find("p:sldSz", NS); CX, CY = int(sz.get("cx")), int(sz.get("cy")); out = []
  for pc in root.iter("{%s}pic" % NS["p"]):
    nv = pc.find("p:nvPicPr/p:cNvPr", NS); off = pc.find("p:spPr/a:xfrm/a:off", NS); ext = pc.find("p:spPr/a:xfrm/a:ext", NS); rid = pc.find("p:blipFill/a:blip", NS).get("{%s}embed" % NS["r"])
    out.append({"name": nv.get("name"), "descr": nv.get("descr") or "", "x": int(off.get("x")) / CX, "y": int(off.get("y")) / CY, "w": int(ext.get("cx")) / CX, "h": int(ext.get("cy")) / CY, "cx": int(ext.get("cx")), "cy": int(ext.get("cy")), "file": "ppt/" + tgt[rid].replace("../", "")})
  bg = root.find("p:cSld/p:bg/p:bgPr/a:blipFill/a:blip", NS)
  return out, ("ppt/" + tgt[bg.get("{%s}embed" % NS["r"])].replace("../", "") if bg is not None else None)
async def presenter(page, tag):
  await page.evaluate(PRES); await page.wait_for_timeout(500)
  runs = await page.evaluate("pptxRuns()"); n = await page.evaluate("S.slides.length")
  check(f"{tag} presenter: four passages {runs}", runs == [[1, 4], [5, 7], [7, 9], [9, 11]])
  await page.evaluate("window.__saved = null; document.querySelector('#btn-save-pptx').click()"); await page.wait_for_function("window.__saved", timeout=60000)
  plain = zipfile.ZipFile(io.BytesIO(base64.b64decode(await page.evaluate("__saved.b64"))))
  await page.evaluate("window.__saved = null; document.querySelector('#btn-save-pptx-anim').click()"); await page.wait_for_function("window.__saved", timeout=240000)
  raw = base64.b64decode(await page.evaluate("__saved.b64")); anim = zipfile.ZipFile(io.BytesIO(raw)); open(OUT / "export-presenter.pptx", "wb").write(raw)
  P, A = slides_of(plain), slides_of(anim); print("    presenter file", len(raw) // 1024, "KB")
  sound = True
  for x in A:
    try: ET.fromstring(x)
    except ET.ParseError as e: sound = False; print("    ", e)
  check(f"{tag} presenter: all {len(A)} slides are well-formed XML", sound and len(A) == len(P) == n == 12)
  pp = [pics(anim, k + 1, A[k]) for k in range(n)]; by = [{x["name"]: x for x in ps} for ps, _ in pp]
  G = lambda k, pre: [x for x in pp[k][0] if x["name"].startswith(pre + ".")]   # the pictures of one thing on slide k
  kinds = lambda k: sorted({x["name"].rsplit(".", 1)[0] for x in pp[k][0] if "." in x["name"]})
  off = lambda x: x["y"] >= 1 or x["y"] + x["h"] <= 0   # wholly off the bottom or the top of the slide
  top = lambda g: min(x["y"] for x in g); bottom = lambda g: max(x["y"] + x["h"] for x in g)
  moved = lambda k1, k2, pre: {round(by[k1][x["name"]]["y"] - x["y"], 5) for x in G(k2, pre) if x["name"] in by[k1]}   # how far each picture of it travels from slide k1 to k2
  dur = [int(m.group(1)) if (m := re.search(r'p14:dur="(\d+)"', x)) else 0 for x in A]
  # the run is as long as the app makes it: 1.4 seconds and 0.022 for each verse passed, never under 1.6, times the passage's speed
  secs = lambda verses, pace=1: round(max(0.6, max(1.6, min(4.2, 1.4 + verses * 0.022)) * pace) * 1000)
  want = [0, secs(75), 900, 900, 0, secs(17, 0.55), 900, secs(2), 900, 0, 900, 0]
  check(f"{tag} presenter: Morph into each passage lasts as long as its run in Present, and 0.9 seconds between its slides {dur}", all(abs(d - e) <= 2 for d, e in zip(dur, want)))
  # the slide before the first passage holds what the run-in starts from, all of it out of sight
  check(f"{tag} presenter: the slide before holds the column, the run, and the bar, off its edge {kinds(0)}", kinds(0) == ["!!Books", "!!Chapters 43", "!!Passage 1", "!!Run 1"] and all(off(x) for x in pp[0][0]))
  strip = lambda xml: re.sub(r'<p:pic><p:nvPicPr><p:cNvPr id="\d+" name="!![^"]*"/>.*?</p:pic>', "", xml)
  check(f"{tag} presenter: and is otherwise just as the ordinary export writes it", strip(A[0]) == P[0] and strip(A[4]) == P[4] and A[11] == P[11])
  D1 = moved(0, 1, "!!Passage 1"); D1r = moved(0, 1, "!!Run 1")
  check(f"{tag} presenter: every piece of the column and of the run travels together, up from below ({max(D1):.2f} slide heights; {len(G(1, '!!Run 1'))} pieces of run)", len(D1 | D1r) == 1 and max(D1) > 1 and top(G(0, "!!Run 1")) >= 1 and len(G(0, "!!Run 1")) == len(G(1, "!!Run 1")) > 3)
  gap = top(G(1, "!!Passage 1")) - bottom(G(1, "!!Run 1"))
  check(f"{tag} presenter: at rest the run sits out of sight above the column, a verse's space away ({gap:.4f})", all(off(x) for x in G(1, "!!Run 1")) and 0.005 < gap < 0.06)
  now = [x for x in G(1, "!!Passage 1") if x["descr"]]
  check(f"{tag} presenter: one verse is lit, and on the slide before none is, so it lights as it arrives", len(now) == 1 and "sentence 16" in now[0]["descr"] and by[0][now[0]["name"]]["file"] != now[0]["file"] and not any(x["descr"] for x in G(0, "!!Passage 1")))
  check(f"{tag} presenter: the run is gone from the passage's later slides", not G(2, "!!Run 1") and not G(3, "!!Run 1"))
  # the bar
  check(f"{tag} presenter: each slide of the passage has the bar in pieces ({len(G(1, '!!Books'))} of books, {len(G(1, '!!Chapters 43'))} of chapters), its side fades and its two marks", all(len(G(k, "!!Books")) > 8 and len(G(k, "!!Chapters 43")) >= 2 and all(q in by[k] for q in ("!!Bar left", "!!Bar right", "!!Top fade", "!!Bottom fade")) and "!!Mark 1" in A[k] and "!!Mark 2" in A[k] for k in (1, 2, 3)))
  check(f"{tag} presenter: within a chapter the bar stays put", moved(1, 2, "!!Books") == {0} and moved(2, 3, "!!Chapters 43") == {0} and len({round(by[k]["!!Books.1"]["x"], 5) for k in (1, 2, 3)}) == 1)
  across = lambda k1, k2, pre: {round(by[k1][x["name"]]["x"] - x["x"], 4) for x in G(k2, pre)}
  check(f"{tag} presenter: into chapter 4 every piece of the chapters moves along by one place {across(4, 5, '!!Chapters 43')}, the books not at all", all(abs(v - 0.032) < 0.002 for v in across(4, 5, "!!Chapters 43")) and across(4, 5, "!!Books") == {0} and all(off(x) for x in G(4, "!!Books") + G(4, "!!Chapters 43")))
  far = across(0, 1, "!!Books")
  check(f"{tag} presenter: to the first passage the books travel from Genesis ({max(far):.2f} slide widths), the chapters from chapter 1", len(far) == 1 and max(far) > 2 and all(abs(v - 2 * 0.032) < 0.003 for v in across(0, 1, "!!Chapters 43")))
  lit_b = [x for x in G(1, "!!Books") if x["file"] != by[9][x["name"]]["file"]]   # slide 10 is in John too, so only what is lit there differs... nothing; against Jude, the piece holding John and the piece holding Jude differ
  jude = [x["name"] for x in G(7, "!!Books") if x["file"] != by[1][x["name"]]["file"]]
  check(f"{tag} presenter: only the piece of the bar holding the lit book differs from book to book {jude}", len(lit_b) == 0 and len(jude) == 2)
  # one passage straight after another, in another book
  check(f"{tag} presenter: a passage straight after another: the one before leaves as this one arrives, the same way and as far", G(6, "!!Passage 3") and all(off(x) for x in G(6, "!!Passage 3")) and G(7, "!!Passage 2") and all(off(x) and x["y"] < 0 for x in G(7, "!!Passage 2"))
        and len(moved(6, 7, "!!Passage 3") | moved(6, 7, "!!Passage 2")) == 1 and len(G(7, "!!Passage 2")) == len(G(6, "!!Passage 2")) and all(x["file"] == by[6][x["name"]]["file"] or by[6][x["name"]]["descr"] for x in G(7, "!!Passage 2")))
  check(f"{tag} presenter: its bar is already on the slide before, so no second one is parked there, and the new book has its own chapters", G(6, "!!Books") and G(6, "!!Chapters 43") and G(7, "!!Chapters 65") and not G(6, "!!Chapters 65"))
  # a passage set to jump
  check(f"{tag} presenter: a passage set to jump is simply there: no Morph into it, and nothing parked on the slide before", dur[9] == 0 and not G(8, "!!Passage 4") and G(9, "!!Passage 4") and dur[10] == 900)
  # nothing large enough to be shrunk, and what is read is drawn at double size
  media = {x["file"]: png_size(anim.read(x["file"])) for ps, _ in pp for x in ps}
  sharp = lambda x: media[x["file"]][0] >= 1.9 * x["w"] * 1920
  check(f"{tag} presenter: no picture is large enough for PowerPoint to shrink it (largest {max(d[0] for d in media.values())} x {max(d[1] for d in media.values())}), and the bar and the verses are drawn at double size", all(wd <= 4096 and ht <= 4096 for wd, ht in media.values()) and all(sharp(x) for x in G(1, "!!Books") + G(1, "!!Chapters 43") + G(1, "!!Passage 1")) and all(x["w"] <= 1 and x["h"] <= 1 for ps, _ in pp for x in ps))
  # the saved slides against the app's own
  for k in (1, 3, 5, 7, 10):
    ps, bg = pp[k]
    r = await page.evaluate(COMPOSE2, {"index": k, "bg": base64.b64encode(anim.read(bg)).decode(), "pics": [{**{q: x[q] for q in "xywh"}, "b64": base64.b64encode(anim.read(x["file"])).decode()} for x in ps]})
    open(OUT / f"pptxanim_presenter{k + 1}_saved.jpg", "wb").write(base64.b64decode(r["made"])); open(OUT / f"pptxanim_presenter{k + 1}_app.jpg", "wb").write(base64.b64decode(r["app"]))
    check(f"{tag} presenter slide {k + 1}: the verses and the bar sit where the app puts them (off by {r['dy']} down, {r['dx']} across, of 1920 by 1080; lit book and chapter at {[round(v) for v in (r['rows'][0][1] or 0, r['rows'][1][1] or 0)]})", abs(r["dy"]) <= 2 and r["dx"] <= 2 and all(q is not None and abs(q - 960) <= 6 for _, q in r["rows"]))   # the ink of a name is not quite centered on its place: its letters are spaced on the right
  kb = [anim.getinfo(x).file_size // 1024 for x in anim.namelist() if x.startswith("ppt/media/")]
  print("    pictures in the file:", len(kb), "| largest", max(kb), "KB | all", sum(kb), "KB")
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, h, scheme in [(1400, 900, "light"), (390, 780, "dark")]:
      tag = f"{w}_{scheme}"
      ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script(INIT)
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        u = r.request.url
        if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
        elif "html2canvas" in u: await r.fulfill(body=H2C, content_type="application/javascript")
        elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
      # with no passage in context there is nothing to animate, and the button says so instead of saving
      await page.evaluate("document.querySelector('#btn-save-pptx-anim').click()"); await page.wait_for_timeout(400)
      check(f"{tag} with no passage in context, nothing is saved and the app says why", await page.evaluate("!window.__saved && pptxRuns().length === 0 && /nothing to animate/.test(document.body.textContent)"))
      # a passage of eight verses, two to a slide, in context
      await page.click("#sub-edit"); await page.evaluate(PICK); await page.wait_for_timeout(300)
      await page.evaluate("[...document.querySelectorAll('.mk-kind')].find(b => /Passage/.test(b.textContent)).click()"); await page.wait_for_timeout(300)
      await page.select_option("#mk-f-look", "context"); await page.click("#mk-add"); await page.wait_for_timeout(600)
      runs = await page.evaluate("pptxRuns()"); n = await page.evaluate("S.slides.length")
      check(f"{tag} the passage is one run of slides {runs} of {n}", len(runs) == 1 and runs[0][1] - runs[0][0] == 4)
      a, z_ = runs[0]
      await page.evaluate("document.querySelector('#sub-details') && document.querySelector('#sub-details').click()"); await page.wait_for_timeout(300)
      await page.evaluate("document.querySelector('#btn-save-pptx-anim').scrollIntoView({ block: 'center' })"); await page.wait_for_timeout(200)
      await page.screenshot(path=str(OUT / f"pptxanim_button_{tag}.png"))
      check(f"{tag} the new button sits beside the ordinary one, and nothing scrolls sideways", await page.evaluate("!document.querySelector('#btn-save-pptx-anim').hidden && document.querySelector('#btn-save-pptx-anim').offsetWidth > 0 && document.documentElement.scrollWidth <= innerWidth"))
      # the ordinary export first, then the one with animations
      await page.evaluate("document.querySelector('#btn-save-pptx').click()"); await page.wait_for_function("window.__saved", timeout=60000)
      plain = zipfile.ZipFile(io.BytesIO(base64.b64decode(await page.evaluate("__saved.b64")))); await page.evaluate("window.__saved = null")
      await page.evaluate("document.querySelector('#btn-save-pptx-anim').click()"); await page.wait_for_function("window.__saved", timeout=120000)
      info = await page.evaluate("({ name: __saved.name, size: __saved.size })"); raw = base64.b64decode(await page.evaluate("__saved.b64")); anim = zipfile.ZipFile(io.BytesIO(raw))
      if w > 1000: open(OUT / "export-animated.pptx", "wb").write(raw)
      print("   ", info)
      check(f"{tag} saved under its own name {info['name']}", info["name"].endswith("-slides-animated.pptx"))
      check(f"{tag} the archive is sound", anim.testzip() is None and "[Content_Types].xml" in anim.namelist() and 'Extension="png"' in anim.read("[Content_Types].xml").decode())
      P, A = slides_of(plain), slides_of(anim)
      wellformed = True
      for x in A:
        try: ET.fromstring(x)
        except ET.ParseError as e: wellformed = False; print("    ", e)
      check(f"{tag} all {len(A)} slides are well-formed XML, as many as the ordinary export", wellformed and len(A) == len(P) == n)
      inrun = lambda k: a <= k < z_
      check(f"{tag} every slide outside the passage is written exactly as the ordinary export writes it", all(A[k] == P[k] for k in range(n) if not inrun(k)))
      morph = ["p159:morph" in x for x in A]
      check(f"{tag} Morph is on the passage's later slides and nowhere else {[k + 1 for k, m in enumerate(morph) if m]}", morph == [a < k < z_ for k in range(n)])
      check(f"{tag} with a plain fade for an older PowerPoint", all(("<mc:Fallback><p:transition" in A[k] and "<p:fade/>" in A[k]) for k in range(a + 1, z_)))
      pp = [pics(anim, k + 1, A[k]) for k in range(a, z_)]
      col = [[x for x in ps if x["name"].startswith("!!Passage 1.")] for ps, _ in pp]; fades = [[x for x in ps if x["name"] in ("!!Top fade", "!!Bottom fade")] for ps, _ in pp]
      check(f"{tag} each passage slide has the column as pictures named !!Passage 1.n, one to a verse ({len(col[0])}), and its two fades", all(len(c) == len(col[0]) >= 4 for c in col) and all(len(f) == 2 for f in fades) and [x["name"] for x in col[0]] == [f"!!Passage 1.{q + 1}" for q in range(len(col[0]))])
      check(f"{tag} they are the same sizes on every slide, so the move between slides is a pure slide", all([(x["cx"], x["cy"]) for x in c] == [(x["cx"], x["cy"]) for x in col[0]] for c in col))
      ys = [round(c[0]["y"], 4) for c in col]; steps = [[round(x["y"] - y["y"], 5) for x, y in zip(col[i], col[i + 1])] for i in range(len(col) - 1)]
      check(f"{tag} and all move up together, by steps from slide to slide {ys}", all(ys[i] > ys[i + 1] + 0.05 for i in range(len(ys) - 1)) and all(max(st) - min(st) < 1e-4 for st in steps))
      lit = [[x for x in c if x["descr"]] for c in col]
      check(f"{tag} two verses are lit on each slide, and their words are in the file {lit[1][0]['descr'][:30]!r}", all(len(l) == 2 and all("line" in x["descr"] for x in l) for l in lit) and all("!!Reference" in A[k] for k in range(a, z_)))
      files = {x["file"] for c in col for x in c}
      check(f"{tag} a verse's picture is in the file twice, lit and not, however many slides show it ({len(files)} pictures for {len(col[0])} verses on {len(col)} slides)", len(files) <= 2 * len(col[0]))
      check(f"{tag} the ordinary export's passage slides are still words, with no pictures of them", all("!!" not in P[k] and "p159" not in P[k] for k in range(n)))
      dims = {f: png_size(anim.read(f)) for f in files}
      check(f"{tag} no picture is large enough for PowerPoint to shrink it, and each is drawn at double size {max(d[0] for d in dims.values())} x {max(d[1] for d in dims.values())}", all(wd <= 4096 and ht <= 4096 for wd, ht in dims.values()) and all(dims[x["file"]][0] >= 1.9 * x["w"] * 1920 for x in col[0]))
      print("    passage pictures:", sum(len(anim.read(f)) for f in files) // 1024, "KB in all; whole file", info["size"] // 1024, "KB")
      # put each saved slide back together and hold it against the app's own slide
      for i, k in enumerate(range(a, z_)):
        ps, bg = pp[i]
        r = await page.evaluate(COMPOSE2, {"index": k, "bg": base64.b64encode(anim.read(bg)).decode(), "pics": [{**{q: x[q] for q in "xywh"}, "b64": base64.b64encode(anim.read(x["file"])).decode()} for x in ps]})
        if w > 1000: open(OUT / f"pptxanim_slide{i + 1}_saved.jpg", "wb").write(base64.b64decode(r["made"])); open(OUT / f"pptxanim_slide{i + 1}_app.jpg", "wb").write(base64.b64decode(r["app"]))
        check(f"{tag} slide {k + 1}: the verses sit where the app puts them (off by {r['dy']} of 1080 pixels)", abs(r["dy"]) <= 2 and r["dx"] == 0)
      if w > 1000: await presenter(page, tag)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
