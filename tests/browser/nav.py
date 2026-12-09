"""The menu has two modes. The binder is every sermon at once (Sermons, Overview). Everything else belongs to the one sermon
that is open (Write, Study, Present, Materials, Analysis). Covers:
  1. inside a sermon the menu holds the way back and that sermon's sections; the sermon is named, and changed, at the top
     of its own pages, never in the menu
  2. in the binder the menu holds Sermons and Overview and nothing about one sermon; Continue goes back to the screen left
  3. choosing a sermon: from inside one it keeps the screen, from the binder it goes into the sermon
  4. the sections are a tab list within their mode (arrows, Home, End)
  5. the account menu: Settings, light or dark, import, delete several, and who is signed in when the page is told
  6. the sermon menu holds only what belongs to this sermon, and one menu closes when the other opens
  7. it opens where he left off: the last screen and sermon on this device; a link to a screen wins; a sermon that is gone
     gives the binder; a first visit opens Write
  8. light, dark, a tablet, and a 390px phone: screenshots in tests/out/nav_*.png, nothing wider than the screen, and the
     phone's bottom bar holds two sections in the binder and six inside a sermon
Fixtures are generic."""
import asyncio, datetime, json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
T = datetime.date.today()

def rec(i, title, text, series=""):
    d = T - datetime.timedelta(days=7 * i)
    return {"id": "s%d" % i, "updatedAt": 1700000000000 - i, "meta": {"title": title, "text": text, "when": d.isoformat() + "T10:00", "service": "Sunday AM", "place": "A generic congregation", "speaker": "A preacher", "wpm": 140, "series": series, "more": []},
            "html": "<h2>A heading</h2><p>" + " ".join(["A generic sentence for the test manuscript, about faithfulness."] * 60) + "</p>", "slides": [], "manual": {}, "ai": None}
recs = [rec(0, "First generic sermon, with a long title to fit", "Psalm 119:105-112", "A generic series"), rec(1, "Second generic sermon", "John 3:1-8"), rec(2, "Third generic sermon", "Romans 12:1-2", "A generic series"), rec(3, "Fourth generic sermon", "Ephesians 2:8-10")]
SEED = """recs => new Promise(res => { const q = indexedDB.open('pulpit-binder', 2); q.onupgradeneeded = () => { q.result.createObjectStore('sermons', { keyPath: 'id' }); q.result.createObjectStore('kv', { keyPath: 'k' }); };
  q.onsuccess = () => { const tx = q.result.transaction('sermons', 'readwrite'); const st = tx.objectStore('sermons'); st.clear(); recs.forEach(r => st.put(r)); tx.oncomplete = () => { q.result.close(); res(); }; }; })"""
INIT = "const smp = async () => ({text:''}); smp.json = async () => ({}); window.claude = { use: async n => n === 'sample' ? smp : n === 'downloads' ? { save: async () => {} } : null };"
# the hosted site tells the page who is signed in
INIT_NAMED = INIT + "window.claude.hosted = { name: 'Pat Example', email: 'pat@example.com', images: [] };"

fails = []
def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name, "" if ok else f"\n       got  {got!r}\n       want {want!r}")
    if not ok: fails.append(name)

async def context(b, init=INIT, width=1400, dark=False):
    ctx = await b.new_context(viewport={"width": width, "height": 900}, color_scheme="dark" if dark else "light", has_touch=width < 700)
    await ctx.add_init_script(init)
    errs = []
    async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", content_type="text/html")
        else: await r.abort()
    await ctx.route("**/*", route)
    async def visit(hash=""):   # a fresh tab, as when the page is opened again
        pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("https://x.test/" + hash); await pg.wait_for_timeout(1100); return pg
    page = await visit("#build"); await page.evaluate(SEED, recs); await page.evaluate("localStorage.removeItem('pb-last')"); await page.close()
    return ctx, visit, errs

STATE = """() => ({ mode: document.body.dataset.mode, view: document.body.dataset.view, hash: location.hash,
  menu: [...document.querySelectorAll('.tabs .tab')].filter(t => !t.hidden).map(t => t.textContent.trim()),
  bar: getComputedStyle(document.querySelector('#sermon-bar')).display !== 'none', title: document.querySelector('#sb-title').textContent.trim(),
  newTop: document.querySelector('#btn-new-top').offsetParent !== null, on: (document.querySelector('.tab[aria-selected=true]') || {}).id })"""
SERMON_MENU = ["Binder", "Write", "Study", "Present", "Materials", "Analysis"]
active = lambda page: page.evaluate("document.activeElement.id")
wide = lambda page: page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

async def functional(b):
    ctx, visit, errs = await context(b)
    page = await visit("#build")
    st = await page.evaluate(STATE)
    # 1. inside a sermon
    check("a sermon's screen shows the way back and that sermon's sections", [st["mode"], st["menu"]], ["sermon", SERMON_MENU])
    check("the sermon is named at the top of its page", [st["bar"], st["title"]], [True, recs[0]["meta"]["title"]])
    check("and not in the menu", await page.evaluate("!document.querySelector('header.top #sermon-card') && !!document.querySelector('#sermon-bar #sermon-card')"))
    check("New sermon is not offered beside one sermon's sections", st["newTop"], False)
    check("the time to preach sits with the sermon's name", await page.evaluate("!!document.querySelector('#sermon-bar #est-pill') && document.querySelector('#est-pill').offsetParent !== null"))
    # 2. the binder
    await page.click("#tab-study"); await page.wait_for_timeout(250)
    await page.click("#tab-binder"); await page.wait_for_timeout(400)
    st = await page.evaluate(STATE)
    check("Binder goes to the Sermons list", [st["mode"], st["view"], st["hash"], st["on"]], ["binder", "sermons", "#sermons", "tab-sermons"])
    check("the binder's menu is Sermons and Overview", st["menu"], ["Sermons", "Overview"])
    check("nothing about one sermon shows there", [st["bar"], await page.is_visible("#sermon-card"), await page.is_visible("#btn-sermon"), await page.is_visible("#est-pill")], [False, False, False, False])
    check("New sermon is offered in the binder", st["newTop"], True)
    check("Continue names the sermon that is open", [await page.is_visible("#sv-continue"), await page.text_content("#sv-continue .continue-t")], [True, recs[0]["meta"]["title"]])
    await page.click("#tab-dash"); await page.wait_for_timeout(500)
    check("the Overview carries it too", [await page.evaluate("document.body.dataset.mode"), await page.text_content("#dash-continue .continue-t")], ["binder", recs[0]["meta"]["title"]])
    await page.click("#dash-continue"); await page.wait_for_timeout(400)
    st = await page.evaluate(STATE)
    check("Continue goes back to the screen that was left", [st["mode"], st["view"], st["menu"]], ["sermon", "study", SERMON_MENU])
    await page.click("#tab-binder"); await page.wait_for_timeout(300)
    check("Binder goes back to the binder screen that was left", await page.evaluate("document.body.dataset.view"), "dash")
    await page.click("#dash-continue"); await page.click("#tab-build"); await page.click("#sub-slides"); await page.wait_for_timeout(250)
    await page.click("#tab-binder"); await page.click("#tab-sermons"); await page.click("#sv-continue"); await page.wait_for_timeout(350)
    check("a part of Write is remembered as well", [await page.evaluate("document.body.dataset.view"), await page.evaluate("location.hash"), await page.get_attribute("#sub-slides", "aria-selected")], ["build", "#slides", "true"])
    # 3. choosing a sermon
    await page.click("#tab-study"); await page.wait_for_timeout(250)
    await page.click("#sermon-card"); await page.wait_for_timeout(250)
    check("the sermon's name opens the list of sermons", await page.is_visible("#sp-modal"))
    await page.click("#sp-modal .sp-item:has-text('Third generic sermon')"); await page.wait_for_timeout(500)
    st = await page.evaluate(STATE)
    check("choosing another from inside a sermon keeps the screen", [st["view"], st["title"]], ["study", "Third generic sermon"])
    await page.click("#tab-binder"); await page.wait_for_timeout(300)
    await page.keyboard.press("Control+k"); await page.wait_for_timeout(250)
    check("Ctrl+K opens the list from the binder", await page.is_visible("#sp-modal"))
    await page.click("#sp-modal .sp-item:has-text('Second generic sermon')"); await page.wait_for_timeout(600)
    st = await page.evaluate(STATE)
    check("choosing one from the binder goes into it, at its manuscript", [st["mode"], st["view"], st["title"]], ["sermon", "edit", "Second generic sermon"])
    await page.click("#tab-materials"); await page.click("#tab-binder"); await page.keyboard.press("Control+k"); await page.wait_for_timeout(250)
    await page.click("#sp-modal .sp-item:has-text('Second generic sermon')"); await page.wait_for_timeout(500)
    check("choosing the sermon already open goes back to where it was left", await page.evaluate("document.body.dataset.view"), "materials")
    await page.click("#sermon-card"); await page.wait_for_timeout(200); await page.keyboard.press("Escape"); await page.wait_for_timeout(150)
    check("closing the list gives the keyboard back to the sermon's name", await active(page), "sermon-card")
    # 4. the sections from the keyboard
    await page.focus("#tab-materials"); await page.keyboard.press("Home"); await page.wait_for_timeout(200)
    on = lambda: page.evaluate("document.querySelector('.tab[aria-selected=true]').id")
    check("Home goes to the first of this sermon's sections", [await on(), await active(page)], ["tab-build", "tab-build"])
    await page.keyboard.press("End"); await page.wait_for_timeout(200)
    check("End goes to the last", [await page.evaluate("document.body.dataset.view"), await active(page)], ["analysis", "tab-analysis"])
    await page.keyboard.press("ArrowRight"); await page.wait_for_timeout(200)
    check("and the arrows wrap within the sermon", await on(), "tab-build")
    check("only the open section is in the tab order", await page.evaluate("[...document.querySelectorAll('.tab[role=tab]')].filter(t => !t.hidden).map(t => t.tabIndex).join()"), "0,-1,-1,-1,-1")
    await page.click("#tab-binder"); await page.focus("#tab-sermons"); await page.keyboard.press("ArrowRight"); await page.wait_for_timeout(300)
    check("in the binder the arrows move between its two", [await page.evaluate("document.body.dataset.view"), await active(page)], ["dash", "tab-dash"])
    await page.keyboard.press("ArrowRight"); await page.wait_for_timeout(300)
    check("and wrap", await page.evaluate("document.body.dataset.view"), "sermons")
    check("the sections are a tab list, and the way back is a plain button", await page.evaluate("[document.querySelector('.tabs-in').getAttribute('role'), document.querySelector('#tab-binder').getAttribute('role'), [...document.querySelectorAll('.tabs-in > *')].every(t => t.getAttribute('role') === 'tab')]"), ["tablist", None, True])
    # 5. the account menu
    check("with no name known, the account is Your binder", await page.text_content("#acct-name"), "Your binder")
    check("the saved mark sits with it", await page.evaluate("!!document.querySelector('#acct #sync') && document.querySelector('#sync').offsetParent !== null"))
    await page.click("#btn-acct"); await page.wait_for_timeout(150)
    check("the account button opens its menu", [await page.is_visible("#acct-menu"), await page.get_attribute("#btn-acct", "aria-expanded")], [True, "true"])
    check("Settings, light or dark, import, and delete several", await page.evaluate("[...document.querySelectorAll('#acct-menu .menu-item')].map(b => b.textContent.trim())"), ["Settings", "Switch to dark", "Import sermons", "Delete several…"])
    check("the menu stays on the screen", await page.evaluate("(() => { const r = document.querySelector('#acct-menu').getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })()"))
    check("focus lands on Settings", await active(page), "btn-settings")
    await page.keyboard.press("ArrowDown"); check("the arrows move through it", await active(page), "btn-theme")
    await page.keyboard.press("End"); check("End goes to the last", await active(page), "btn-del-many")
    await page.keyboard.press("Escape")
    check("Escape closes it and gives the button the focus back", [await page.is_visible("#acct-menu"), await active(page)], [False, "btn-acct"])
    await page.click("#btn-acct"); await page.click("#btn-settings"); await page.wait_for_timeout(300)
    check("Settings opens from it", [await page.is_visible("#settings"), await page.is_visible("#acct-menu")], [True, False])
    await page.keyboard.press("Escape"); await page.wait_for_timeout(200)
    await page.click("#btn-acct"); await page.click("#btn-theme"); await page.wait_for_timeout(150)
    check("light or dark changes the page", await page.evaluate("document.documentElement.dataset.theme"), "dark")
    await page.click("#btn-acct"); check("and says what it will do next", await page.inner_text("#btn-theme"), "Switch to light"); await page.click("#btn-theme")
    await page.click("#btn-acct"); await page.click("#btn-import"); await page.wait_for_timeout(250)
    check("Import sermons opens the import dialog", await page.is_visible("#import-modal")); await page.keyboard.press("Escape"); await page.wait_for_timeout(150)
    check("and closing it gives the keyboard back to the account button", await active(page), "btn-acct")
    # 6. the sermon's own menu
    await page.click("#sv-continue"); await page.wait_for_timeout(300)
    await page.click("#btn-sermon"); await page.wait_for_timeout(150)
    check("the sermon's menu holds what belongs to this sermon", await page.evaluate("[...document.querySelectorAll('#sermon-menu .menu-item')].filter(b => b.offsetParent !== null && b.id !== 'btn-blog').map(b => b.textContent.trim())"), ["Versions…", "New blank sermon", "Delete this sermon"])
    await page.click("#btn-acct"); await page.wait_for_timeout(150)
    check("opening one menu closes the other", [await page.is_visible("#sermon-menu"), await page.is_visible("#acct-menu")], [False, True])
    await page.keyboard.press("Escape")
    check("no errors on the page", errs, [])
    await ctx.close()

    # who is signed in, when the page is told
    ctx, visit, errs = await context(b, INIT_NAMED)
    page = await visit("#sermons")
    check("the account button carries the name and its initial", [await page.text_content("#acct-name"), await page.text_content("#acct-av")], ["Pat Example", "P"])
    await page.click("#btn-acct"); await page.wait_for_timeout(150)
    check("and the menu says who is signed in", [await page.is_visible("#acct-who"), await page.evaluate("[...document.querySelector('#acct-who').children].map(e => e.textContent)")], [True, ["Pat Example", "pat@example.com"]])
    check("no errors with a name", errs, [])
    await ctx.close()

async def left_off(b):
    # 7. where he left off
    ctx, visit, errs = await context(b)
    page = await visit()
    st = await page.evaluate(STATE)
    check("a first visit opens the newest sermon in Write", [st["mode"], st["view"], st["title"]], ["sermon", "build", recs[0]["meta"]["title"]])
    await page.click("#sermon-card"); await page.click("#sp-modal .sp-item:has-text('Third generic sermon')"); await page.wait_for_timeout(400)
    await page.click("#tab-study"); await page.wait_for_timeout(300); await page.close()
    page = await visit()
    st = await page.evaluate(STATE)
    check("opened again, it is on the screen and sermon he left", [st["mode"], st["view"], st["title"], st["on"]], ["sermon", "study", "Third generic sermon", "tab-study"])
    await page.click("#tab-build"); await page.click("#sub-edit"); await page.wait_for_timeout(300); await page.close()
    page = await visit()
    check("the manuscript, if that is where he was", [await page.evaluate("document.body.dataset.view"), await page.text_content("#sb-title")], ["edit", "Third generic sermon"])
    await page.click("#tab-binder"); await page.click("#tab-dash"); await page.wait_for_timeout(400); await page.close()
    page = await visit()
    st = await page.evaluate(STATE)
    check("the Overview, if he left from the binder", [st["mode"], st["view"], st["menu"]], ["binder", "dash", ["Sermons", "Overview"]])
    check("with the same sermon waiting behind Continue", await page.text_content("#dash-continue .continue-t"), "Third generic sermon")
    await page.click("#dash-continue"); await page.wait_for_timeout(400)
    check("and Continue opens its manuscript", [await page.evaluate("document.body.dataset.view"), await page.text_content("#sb-title")], ["edit", "Third generic sermon"])
    await page.close()
    page = await visit("#materials")
    st = await page.evaluate(STATE)
    check("a link to a screen wins, for the sermon he was in", [st["view"], st["title"]], ["materials", "Third generic sermon"])
    # the sermon he was in has since been deleted (here, the note of it names one that does not exist)
    await page.evaluate("localStorage.setItem('pb-last', JSON.stringify({ view: 'study', id: 'gone' }))"); await page.close()
    page = await visit()
    st = await page.evaluate(STATE)
    check("a sermon that is gone gives the binder, not another sermon's Study", [st["mode"], st["view"]], ["binder", "sermons"])
    check("no errors opening where he left off", errs, [])
    await ctx.close()

async def shots(b):
    # 8. every width
    for tag, width, dark in (("light", 1400, False), ("dark", 1400, True), ("tablet", 820, False), ("phone", 390, False), ("phone_dark", 390, True)):
        ctx, visit, errs = await context(b, INIT_NAMED if tag == "light" else INIT, width, dark)
        page = await visit("#sermons")
        await page.screenshot(path=str(OUT / f"nav_binder_{tag}.png")); check(f"{tag}: the binder is no wider than the screen", await wide(page))
        if width < 700:
            bar = await page.evaluate("[...document.querySelectorAll('.tabs .tab')].filter(t => !t.hidden).map(t => { const r = t.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), Math.round(innerHeight - r.bottom)]; })")
            check(f"{tag}: two sections in the bottom bar, each a full touch target", [len(bar), all(w >= 44 and h >= 44 and gap < 20 for w, h, gap in bar)], [2, True])
        await page.click("#btn-acct"); await page.wait_for_timeout(150)
        check(f"{tag}: the account menu stays on the screen", await page.evaluate("(() => { const r = document.querySelector('#acct-menu').getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })()"))
        await page.screenshot(path=str(OUT / f"nav_account_{tag}.png")); await page.keyboard.press("Escape")
        await page.click("#tab-dash"); await page.wait_for_timeout(500)
        await page.screenshot(path=str(OUT / f"nav_overview_{tag}.png")); check(f"{tag}: the Overview is no wider than the screen", await wide(page))
        await page.click("#dash-continue"); await page.wait_for_timeout(500)
        await page.screenshot(path=str(OUT / f"nav_sermon_{tag}.png")); check(f"{tag}: a sermon is no wider than the screen", await wide(page))
        check(f"{tag}: the sermon's name, the time, and its menu sit on one row", await page.evaluate("(() => { const t = s => document.querySelector(s).getBoundingClientRect(); const a = t('#sermon-card'), m = t('#btn-sermon'); return m.top < a.bottom && m.right <= innerWidth && a.left >= 0; })()"))
        if width < 700:
            bar = await page.evaluate("[...document.querySelectorAll('.tabs .tab')].filter(t => !t.hidden).map(t => { const r = t.getBoundingClientRect(), x = t.querySelector('.tab-tx'); return [Math.round(r.width), Math.round(r.height), x.scrollWidth <= t.clientWidth + 1]; })")
            check(f"{tag}: six in the bottom bar inside a sermon, none cut off", [len(bar), all(w >= 44 and h >= 44 and fits for w, h, fits in bar)], [6, True])
        await page.click("#btn-sermon"); await page.wait_for_timeout(150)
        check(f"{tag}: the sermon's menu stays on the screen", await page.evaluate("(() => { const r = document.querySelector('#sermon-menu').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; })()"))
        await page.screenshot(path=str(OUT / f"nav_sermon_menu_{tag}.png")); await page.keyboard.press("Escape")
        await page.click("#tab-build"); await page.click("#sub-details"); await page.wait_for_timeout(300); await page.screenshot(path=str(OUT / f"nav_details_{tag}.png"))
        await page.click("#tab-present"); await page.wait_for_timeout(500)
        await page.screenshot(path=str(OUT / f"nav_present_{tag}.png")); check(f"{tag}: Present is no wider than the screen", await wide(page))
        check(f"{tag}: Present keeps the way back to the binder", await page.is_visible("#tab-binder"))
        check(f"{tag}: no errors", errs, [])
        await ctx.close()

async def main():
    only = sys.argv[1:]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        if not only or "functional" in only: await functional(b)
        if not only or "left" in only: await left_off(b)
        if not only or "shots" in only: await shots(b)
        await b.close()
    print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    sys.exit(1 if fails else 0)
asyncio.run(main())
