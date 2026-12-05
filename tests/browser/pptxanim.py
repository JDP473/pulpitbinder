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
# the saved slide put back together on a canvas (background, the column where the file places it, the two fades), beside the app's own
# picture of that slide; returns how many pixels up or down the saved one sits from the app's (of 1080), and how sharply that is known.
# (The app's picture is drawn by html2canvas, which leaves out the fade at the top and bottom, so only the middle is compared.)
COMPOSE = """async a => {
  const img = b64 => new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = 'data:image/png;base64,' + b64; });
  const W = 1920, H = 1080, draw = async dy => { const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d');
    x.drawImage(await img(a.bg), 0, 0, W, H); const col = await img(a.col.b64); x.drawImage(col, a.col.x * W, a.col.y * H + dy, a.col.w * W, a.col.h * H);
    for (const f of a.fades) x.drawImage(await img(f.b64), f.x * W, f.y * H, f.w * W, f.h * H); return c; };
  const made = await draw(0), app = await slideCanvas(a.index, W);
  // how bright each row of the middle of the slide is; the two pictures agree when one profile laid over the other fits best with no shift
  const rows = c => { const y0 = Math.round(H * 0.2), n = Math.round(H * 0.6), d = c.getContext('2d').getImageData(0, y0, W, n).data, out = new Float64Array(n); for (let y = 0; y < n; y++) { let t = 0; for (let x = 0; x < W; x += 2) { const i = (y * W + x) * 4; t += d[i] + d[i + 1] + d[i + 2]; } out[y] = t; } return out; };
  const A = rows(app), B = rows(made), miss = dy => { let t = 0, k = 0; for (let y = 40; y < A.length - 40; y++) { t += Math.abs(A[y] - B[y + dy]); k++; } return t / k; };
  let best = 0; for (let dy = -30; dy <= 30; dy++) if (miss(dy) < miss(best)) best = dy;
  return { dy: best, fit: miss(best) / miss(best + 14), made: made.toDataURL('image/jpeg', 0.85).split(',')[1], app: app.toDataURL('image/jpeg', 0.85).split(',')[1] };
}"""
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
  const mid = [0, Math.round(H * 0.3), W, Math.round(H * 0.4), false], bar = [Math.round(W * 0.3), Math.round(H * 0.02), Math.round(W * 0.4), Math.round(H * 0.11), true];
  return { dy: shift(lum(app, ...mid), lum(c, ...mid)), dx: shift(lum(app, ...bar), lum(c, ...bar)), made: c.toDataURL('image/jpeg', 0.85).split(',')[1], app: app.toDataURL('image/jpeg', 0.85).split(',')[1] };
}"""
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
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
  off = lambda x: x["y"] >= 1 or x["y"] + x["h"] <= 0   # wholly off the bottom or the top of the slide
  dur = [int(m.group(1)) if (m := re.search(r'p14:dur="(\d+)"', x)) else 0 for x in A]
  # the run is as long as the app makes it: 1.4 seconds and 0.022 for each verse passed, never under 1.6, times the passage's speed
  secs = lambda verses, pace=1: round(max(0.6, max(1.6, min(4.2, 1.4 + verses * 0.022)) * pace) * 1000)
  want = [0, secs(75), 900, 900, 0, secs(17, 0.55), 900, secs(2), 900, 0, 900, 0]
  check(f"{tag} presenter: Morph into each passage lasts as long as its run in Present, and 0.9 seconds between its slides {dur}", all(abs(d - e) <= 2 for d, e in zip(dur, want)))
  # the slide before the first passage holds what the run-in starts from, all of it out of sight
  t0 = by[0]
  check(f"{tag} presenter: the slide before holds the column, the run, and the bar, off its edge {sorted(t0)}", sorted(t0) == ["!!Books", "!!Chapters 43", "!!Passage 1", "!!Run 1"] and all(off(x) for x in t0.values()))
  strip = lambda xml: re.sub(r'<p:pic><p:nvPicPr><p:cNvPr id="\d+" name="!![^"]*"/>.*?</p:pic>', "", xml)
  check(f"{tag} presenter: and is otherwise just as the ordinary export writes it", strip(A[0]) == P[0] and strip(A[4]) == P[4] and A[11] == P[11])
  f1 = by[1]; D1 = t0["!!Passage 1"]["y"] - f1["!!Passage 1"]["y"]; D1r = t0["!!Run 1"]["y"] - f1["!!Run 1"]["y"]
  check(f"{tag} presenter: the column and the run travel together, up from below ({D1:.2f} slide heights)", abs(D1 - D1r) < 1e-4 and D1 > 1 and t0["!!Run 1"]["y"] >= 1)
  gap = f1["!!Passage 1"]["y"] - (f1["!!Run 1"]["y"] + f1["!!Run 1"]["h"])
  check(f"{tag} presenter: at rest the run sits out of sight above the column, a verse's space away ({gap:.4f})", off(f1["!!Run 1"]) and 0.005 < gap < 0.06)
  check(f"{tag} presenter: the column on the slide before is not the lit one, so the verses light as they arrive", t0["!!Passage 1"]["file"] != f1["!!Passage 1"]["file"] and (t0["!!Passage 1"]["cx"], t0["!!Passage 1"]["cy"]) == (f1["!!Passage 1"]["cx"], f1["!!Passage 1"]["cy"]))
  check(f"{tag} presenter: the run is gone from the passage's later slides", "!!Run 1" not in by[2] and "!!Run 1" not in by[3])
  # the bar
  names = ["!!Books", "!!Chapters 43", "!!Bar left", "!!Bar right", "!!Top fade", "!!Bottom fade"]
  check(f"{tag} presenter: each slide of the passage has the bar, its side fades and its two marks", all(all(q in by[k] for q in names) and "!!Mark 1" in A[k] and "!!Mark 2" in A[k] for k in (1, 2, 3)))
  check(f"{tag} presenter: within a chapter the bar stays put", len({round(by[k]["!!Books"]["x"], 5) for k in (1, 2, 3)}) == 1 and len({round(by[k]["!!Chapters 43"]["x"], 5) for k in (1, 2, 3)}) == 1)
  step = by[4]["!!Chapters 43"]["x"] - by[5]["!!Chapters 43"]["x"]
  check(f"{tag} presenter: into chapter 4 the chapters move along by one place ({step:.4f} of the width), the books not at all", abs(step - 0.032) < 0.002 and abs(by[4]["!!Books"]["x"] - by[5]["!!Books"]["x"]) < 1e-5 and off(by[4]["!!Books"]) and off(by[4]["!!Chapters 43"]))
  far = by[0]["!!Books"]["x"] - by[1]["!!Books"]["x"]
  check(f"{tag} presenter: to the first passage the books travel from Genesis ({far:.2f} slide widths), the chapters from chapter 1", far > 2 and abs((by[0]["!!Chapters 43"]["x"] - by[1]["!!Chapters 43"]["x"]) - 2 * 0.032) < 0.003)
  # one passage straight after another, in another book
  a6, a7 = by[6], by[7]
  check(f"{tag} presenter: a passage straight after another: the one before leaves as this one arrives, the same way and as far", "!!Passage 3" in a6 and off(a6["!!Passage 3"]) and "!!Passage 2" in a7 and off(a7["!!Passage 2"]) and a7["!!Passage 2"]["y"] < 0
        and abs((a6["!!Passage 3"]["y"] - a7["!!Passage 3"]["y"]) - (a6["!!Passage 2"]["y"] - a7["!!Passage 2"]["y"])) < 1e-4 and a7["!!Passage 2"]["file"] == a6["!!Passage 2"]["file"])
  check(f"{tag} presenter: its bar is already on the slide before, so no second one is parked there, and the new book has its own chapters", "!!Books" in a6 and "!!Chapters 43" in a6 and "!!Chapters 65" in a7 and "!!Chapters 65" not in a6)
  # a passage set to jump
  check(f"{tag} presenter: a passage set to jump is simply there: no Morph into it, and nothing parked on the slide before", dur[9] == 0 and "!!Passage 4" not in by[8] and "!!Passage 4" in by[9] and dur[10] == 900)
  # the saved slides against the app's own
  for k in (1, 3, 5, 7, 10):
    ps, bg = pp[k]
    r = await page.evaluate(COMPOSE2, {"index": k, "bg": base64.b64encode(anim.read(bg)).decode(), "pics": [{**{q: x[q] for q in "xywh"}, "b64": base64.b64encode(anim.read(x["file"])).decode()} for x in ps]})
    open(OUT / f"pptxanim_presenter{k + 1}_saved.jpg", "wb").write(base64.b64decode(r["made"])); open(OUT / f"pptxanim_presenter{k + 1}_app.jpg", "wb").write(base64.b64decode(r["app"]))
    check(f"{tag} presenter slide {k + 1}: the verses and the bar sit where the app puts them (off by {r['dy']} down, {r['dx']} across, of 1920 by 1080)", abs(r["dy"]) <= 2 and abs(r["dx"]) <= 2)
  sizes = {x: anim.getinfo(x).file_size // 1024 for x in anim.namelist() if x.startswith("ppt/media/") and anim.getinfo(x).file_size > 150000}
  print("    larger pictures (KB):", sizes)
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
      col = []; fades = []; bgs = []
      for k in range(a, z_):
        ps, bg = pics(anim, k + 1, A[k]); bgs.append(bg)
        col.append([x for x in ps if x["name"] == "!!Passage 1"]); fades.append([x for x in ps if x["name"] in ("!!Top fade", "!!Bottom fade")])
      check(f"{tag} each passage slide has one picture named !!Passage 1, and its two fades", all(len(c) == 1 for c in col) and all(len(f) == 2 for f in fades))
      col = [c[0] for c in col]
      check(f"{tag} the picture is the same size on every slide {col[0]['cx']} x {col[0]['cy']}", len({(c['cx'], c['cy']) for c in col}) == 1 and col[0]["h"] > 1)
      ys = [round(c["y"], 4) for c in col]
      check(f"{tag} and moves up by steps from slide to slide {ys}", all(ys[i] > ys[i + 1] + 0.05 for i in range(len(ys) - 1)))
      check(f"{tag} the verses are still in the file as words {col[1]['descr'][:40]!r}", all("line" in c["descr"] for c in col) and all("!!Reference" in A[k] for k in range(a, z_)))
      check(f"{tag} the ordinary export's passage slides are still words, with no pictures of them", all("!!" not in P[k] and "p159" not in P[k] for k in range(n)))
      print("    passage pictures:", [len(anim.read(c["file"])) // 1024 for c in col], "KB; whole file", info["size"] // 1024, "KB")
      # put each saved slide back together and hold it against the app's own slide
      for i, k in enumerate(range(a, z_)):
        arg = {"index": k, "bg": base64.b64encode(anim.read(bgs[i])).decode(), "col": {**{q: col[i][q] for q in "xywh"}, "b64": base64.b64encode(anim.read(col[i]["file"])).decode()},
               "fades": [{**{q: f[q] for q in "xywh"}, "b64": base64.b64encode(anim.read(f["file"])).decode()} for f in fades[i]]}
        r = await page.evaluate(COMPOSE, arg)
        if w > 1000: open(OUT / f"pptxanim_slide{i + 1}_saved.jpg", "wb").write(base64.b64decode(r["made"])); open(OUT / f"pptxanim_slide{i + 1}_app.jpg", "wb").write(base64.b64decode(r["app"]))
        check(f"{tag} slide {k + 1}: the verses sit where the app puts them (off by {r['dy']} of 1080 pixels; fit {r['fit']:.2f})", abs(r["dy"]) <= 2 and r["fit"] < 0.5)
      if w > 1000: await presenter(page, tag)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
