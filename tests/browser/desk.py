"""The Desk: the wide-screen layout. A rail of sections at the left, the open sermon in a bar across the top, and writing as
three panes (outline, manuscript, dock). Covers:
  1. the rail is narrow and every section still has its name under its icon
  2. the binder opens on the list, with one sermon shown in full beside it; a click on a row changes it, and its buttons open that sermon
  3. writing: the outline has its own column and is not a tab in the dock; a heading in it goes to that heading
  4. the dock's Slides tab shows the deck beside the text, and the Slides section of Write still shows it as a page
  5. the bar across the top finds another sermon, and the line along the foot says how long the sermon is
  6. Present lists the sermon's headings, marks the one being preached, and goes to one that is clicked
  7. at 1180px the outline is a tab in the dock again; on a tablet and a phone none of the wide-screen parts show
  8. nothing is wider than the screen, and no errors; screenshots in tests/out/desk_*.png
Fixtures are generic."""
import asyncio, datetime, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
T = datetime.date.today()
para = lambda n, w: "<p>" + " ".join([f"A generic sentence about {w} for the test manuscript, written to fill the page."] * n) + "</p>"
made = lambda kind, title, body=None: {"made": kind, "title": title, "kicker": "", "ref": "", "notes": "", "body": body or [], "theme": {}}
def rec(i, title, text, series="", rich=False):
    d = T - datetime.timedelta(days=7 * i)
    html, slides = "<h2>A heading</h2>" + para(30, "faithfulness"), []
    if rich:
        html = "<h1>Introduction</h1>" + para(6, "light") + "<h2>The first point</h2>" + para(8, "lamps") + "<h3>A sub-point</h3>" + para(7, "walking") + "<h2>The second point</h2>" + para(9, "carrying") + "<h2>The third point</h2>" + para(8, "keeping on") + "<h1>Invitation</h1>" + para(3, "coming")
        slides = [made("title", title), made("statement", "The first point"), made("quote", "A generic quotation."), made("points", "Three generic points", ["One", "Two", "Three"]), made("question", "A generic question?")]
    return {"id": "s%d" % i, "updatedAt": 1700000000000 - i, "meta": {"title": title, "text": text, "when": d.isoformat() + "T10:00", "service": "Sunday AM", "place": "A generic congregation", "speaker": "A preacher", "wpm": 140, "series": series, "more": []},
            "html": html, "slides": slides, "manual": {}, "ai": None}
recs = [rec(0, "First generic sermon", "Psalm 119:105-112", "A generic series", True), rec(1, "Second generic sermon", "John 3:1-8"), rec(2, "Third generic sermon", "Romans 12:1-2", "A generic series"), rec(3, "Fourth generic sermon", "Ephesians 2:8-10")]
SEED = """recs => new Promise(res => { const q = indexedDB.open('pulpit-binder', 2); q.onupgradeneeded = () => { q.result.createObjectStore('sermons', { keyPath: 'id' }); q.result.createObjectStore('kv', { keyPath: 'k' }); };
  q.onsuccess = () => { const tx = q.result.transaction('sermons', 'readwrite'); const st = tx.objectStore('sermons'); st.clear(); recs.forEach(r => st.put(r)); tx.oncomplete = () => { q.result.close(); res(); }; }; })"""
INIT = "const smp = async () => ({text:''}); smp.json = async () => ({}); window.claude = { use: async n => n === 'sample' ? smp : n === 'downloads' ? { save: async () => {} } : null };"

fails = []
def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name, "" if ok else f"\n       got  {got!r}\n       want {want!r}")
    if not ok: fails.append(name)

async def open_at(b, width, dark=False):
    ctx = await b.new_context(viewport={"width": width, "height": 900}, color_scheme="dark" if dark else "light", has_touch=width < 700)
    await ctx.add_init_script(INIT); errs = []
    async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", content_type="text/html")
        else: await r.abort()
    await ctx.route("**/*", route)
    pg = await ctx.new_page(); await pg.goto("https://x.test/#build"); await pg.wait_for_timeout(1100); await pg.evaluate(SEED, recs); await pg.evaluate("localStorage.clear()"); await pg.close()
    pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); await pg.goto("https://x.test/#sermons"); await pg.wait_for_timeout(1600)
    return ctx, pg, errs

shown = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'; }", sel)
wide = lambda pg: pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

async def desk(b, dark):
    tag = "dark" if dark else "light"
    ctx, pg, errs = await open_at(b, 1400, dark)
    # 1
    check(f"{tag}: the rail is narrow", await pg.evaluate("document.querySelector('header.top').getBoundingClientRect().width <= 84"))
    check(f"{tag}: each section in the rail keeps its name", await pg.evaluate("[...document.querySelectorAll('.tab[role=tab]')].filter(t => !t.hidden).every(t => { const x = t.querySelector('.tab-tx').getBoundingClientRect(); return x.width > 10 && x.height > 6; })"))
    # 2
    check(f"{tag}: the binder opens on the list", await pg.get_attribute("#svt-list", "aria-selected"), "true")
    check(f"{tag}: one sermon is shown in full beside the list", (await pg.text_content(".sl-peek-t") or "").strip(), "First generic sermon")
    await pg.screenshot(path=str(OUT / f"desk_list_{tag}.png"))
    await pg.click(".sl-r[data-id=s2] .sl-ref"); await pg.wait_for_timeout(150)
    check(f"{tag}: a click on a row shows that sermon", (await pg.text_content(".sl-peek-t") or "").strip(), "Third generic sermon")
    check(f"{tag}: the row is marked", await pg.evaluate("document.querySelector('.sl-r.sel').dataset.id"), "s2")
    await pg.click(".sl-r[data-id=s0] .sl-ref"); await pg.click(".sl-peek-acts .btn.primary"); await pg.wait_for_timeout(1200)
    check(f"{tag}: Write opens that sermon's manuscript", await pg.evaluate("[document.body.dataset.view, document.querySelector('#sc-title').textContent.trim()]"), ["edit", "First generic sermon"])
    # 3
    check(f"{tag}: the outline has its own column", await shown(pg, "#ol-col #ol-list .ol-item"))
    check(f"{tag}: the outline is not also a tab in the dock", await shown(pg, "#side-tab-ol"), False)
    check(f"{tag}: the outline lists the headings", await pg.evaluate("document.querySelectorAll('#ol-list .ol-item').length"), 6)
    await pg.click("#ol-list .ol-item >> nth=3 >> .ol-link"); await pg.wait_for_timeout(700)
    check(f"{tag}: a heading in the outline goes to it", await pg.evaluate("(() => { const h = [...document.querySelectorAll('#editor h2')][1].getBoundingClientRect(); return scrollY > 200 && h.top > 0 && h.top < innerHeight; })()"))
    check(f"{tag}: the outline and the dock stay in view while the text scrolls", await pg.evaluate("['#ol-col', '.sg-col'].every(s => { const r = document.querySelector(s).getBoundingClientRect(); return r.top >= 0 && r.top < 260 && r.bottom <= innerHeight + 1; })"))
    await pg.evaluate("scrollTo(0, 0)"); await pg.wait_for_timeout(200)
    await pg.screenshot(path=str(OUT / f"desk_write_{tag}.png"))
    # 4
    await pg.click("#side-tab-sl"); await pg.wait_for_timeout(300)
    check(f"{tag}: the dock's Slides tab shows the deck beside the text", await pg.evaluate("document.querySelectorAll('#side-sl #sl-grid .sl-card').length"), 5)
    await pg.screenshot(path=str(OUT / f"desk_write_slides_{tag}.png"))
    await pg.click("#sub-slides"); await pg.wait_for_timeout(300)
    check(f"{tag}: the Slides section of Write still shows the deck as a page", await pg.evaluate("document.querySelectorAll('#build-slides #sl-grid .sl-card').length"), 5)
    await pg.click("#sub-edit"); await pg.wait_for_timeout(300)
    check(f"{tag}: and the dock has it again on the way back", await pg.evaluate("document.querySelectorAll('#side-sl #sl-grid .sl-card').length"), 5)
    await pg.click("#side-tab-sg")
    # 5
    check(f"{tag}: the line along the foot says how long the sermon is", "words" in (await pg.text_content("#stb-words") or "") and await shown(pg, "#statusbar"))
    check(f"{tag}: and how many slides it has", (await pg.text_content("#stb-slides") or "").strip(), "5 slides")
    await pg.click("#btn-cmd"); await pg.wait_for_timeout(300)
    check(f"{tag}: the bar across the top finds another sermon", await pg.evaluate("!document.querySelector('#sp-modal').hidden"))
    await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)
    check(f"{tag}: writing is no wider than the screen", await wide(pg))
    # 6
    await pg.click("#tab-present"); await pg.wait_for_timeout(700)
    check(f"{tag}: Present lists the headings", await pg.evaluate("[...document.querySelectorAll('.pv-ol-i')].map(b => b.textContent)"), ["Introduction", "The first point", "A sub-point", "The second point", "The third point", "Invitation"])
    check(f"{tag}: the first is marked", await pg.evaluate("document.querySelector('.pv-ol-i.on').textContent"), "Introduction")
    await pg.click(".pv-ol-i >> nth=3"); await pg.wait_for_timeout(900)
    check(f"{tag}: a click goes to that part", await pg.evaluate("[document.querySelector('.pv-ol-i.on').textContent, document.querySelector('.sec.on h2').textContent, document.querySelectorAll('.pv-ol-i.done').length]"), ["The second point", "The second point", 3])
    await pg.click("#btn-next"); await pg.wait_for_timeout(600)
    check(f"{tag}: Next moves the mark with the text", await pg.evaluate("document.querySelector('.pv-ol-i.on').textContent"), "The third point")
    await pg.screenshot(path=str(OUT / f"desk_present_{tag}.png"))
    check(f"{tag}: Present is no wider than the screen", await wide(pg))
    check(f"{tag}: the line along the foot stays out of Present", await shown(pg, "#statusbar"), False)
    check(f"{tag}: no errors", errs, [])
    await ctx.close()

async def narrower(b):
    ctx, pg, errs = await open_at(b, 1180)
    check("1180: the list has no pane beside it", await pg.evaluate("!document.querySelector('.sl-peek')"))
    await pg.click(".sl-title >> nth=0"); await pg.wait_for_timeout(1000); await pg.click("#tab-build"); await pg.click("#sub-edit"); await pg.wait_for_timeout(400)
    check("1180: the outline is a tab in the dock", [await shown(pg, "#side-tab-ol"), await shown(pg, "#ol-col")], [True, False])
    await pg.click("#side-tab-ol"); await pg.wait_for_timeout(300)
    check("1180: and it lists the headings there", await pg.evaluate("document.querySelectorAll('.sg-col #ol-list .ol-item').length"), 6)
    check("1180: the rail and the line along the foot are there", [await pg.evaluate("document.querySelector('header.top').getBoundingClientRect().width <= 84"), await shown(pg, "#statusbar")], [True, True])
    await pg.screenshot(path=str(OUT / "desk_write_1180.png"))
    await pg.set_viewport_size({"width": 1400, "height": 900}); await pg.wait_for_timeout(400)
    check("made wider, the outline moves to its own column", [await shown(pg, "#ol-col #ol-list .ol-item"), await shown(pg, "#side-tab-ol"), await pg.get_attribute("#side-tab-sg", "aria-selected")], [True, False, "true"])
    await pg.set_viewport_size({"width": 1180, "height": 900}); await pg.wait_for_timeout(400)
    check("made narrower, it goes back to the dock", [await shown(pg, "#ol-col"), await shown(pg, "#side-tab-ol")], [False, True])
    check("1180: no wider than the screen, no errors", [await wide(pg), errs], [True, []])
    await ctx.close()
    for width in (900, 390):
        ctx, pg, errs = await open_at(b, width)
        await pg.click(".sl-title >> nth=0"); await pg.wait_for_timeout(1000); await pg.click("#tab-build"); await pg.click("#sub-edit"); await pg.wait_for_timeout(400)
        check(f"{width}: none of the wide-screen parts show", [await shown(pg, s) for s in ("#statusbar", "#btn-cmd", "#side-tab-sl", "#ol-col")], [False] * 4)
        check(f"{width}: the outline is still a tab", await shown(pg, "#side-tab-ol"))
        await pg.screenshot(path=str(OUT / f"desk_write_{width}.png"))
        check(f"{width}: no wider than the screen, no errors", [await wide(pg), errs], [True, []])
        await ctx.close()

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        await desk(b, False); await desk(b, True); await narrower(b)
        await b.close()
    print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    sys.exit(1 if fails else 0)
asyncio.run(main())
