"""The Sermons tab: every sermon by month (a year of Sundays), by series, by topic, by book, and as one list, and Planning.
Covers:
  1. each way of seeing the sermons draws from the seeded library, and a sermon opens from any of them
  2. searching narrows every view
  3. Planning: an open service is planned from its place in the weeks ahead, an idea is kept with no date and given one
     later, a series is laid out a week at a time (with Claude drafting the weeks), a plan whose date has passed is moved,
     and Start writing turns a plan into a sermon dated for its service
  4. Claude's ideas from the Overview can be kept as ideas
  5. the plan syncs through the account: made on one machine it shows on another, removed there it goes here, and a plan
     made before the account was reachable is merged in rather than replacing what the account holds
  7. the List view: every sermon as a row, filtered by year, service, series, book, and what it has; sorted by a heading;
     opened out to show the rest; with links into each part of the sermon and each of its materials
  6. light, dark, and a 390px phone: screenshots of every view in tests/out/sermons_*.png, and nothing wider than the screen
Dates are worked out from today, so the weeks ahead are always ahead."""
import asyncio, datetime, json, pathlib, random, sys, time
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
random.seed(7)

TODAY = datetime.date.today()
LAST_SUN = TODAY - datetime.timedelta(days=(TODAY.weekday() + 1) % 7 or 7)   # the most recent Sunday before today
NEXT_SUN = LAST_SUN + datetime.timedelta(days=7) if (TODAY.weekday() + 1) % 7 else TODAY + datetime.timedelta(days=7)
texts = ["Psalm 119:105-112", "John 3:16-21", "Romans 12:1-2", "Ephesians 2:8-10", "Acts 2:36-41", "Matthew 5:3-12", "James 1:22-25", "Hebrews 11:1-6", "Genesis 12:1-3", "Isaiah 40:27-31", "1 Corinthians 13:4-7", "Philippians 4:4-9", "Luke 15:11-32", "Exodus 20:1-17", "2 Timothy 3:14-17", "Galatians 5:22-26", "Mark 10:42-45", "1 Peter 2:9-12", "Revelation 21:1-4", "Micah 6:6-8", "John 15:1-8", "Proverbs 3:5-6", "Romans 6:1-7", "Romans 8:1-11", "Acts 8:26-39"]
themes = ["grace", "faith", "obedience", "prayer", "the church", "baptism", "hope", "discipleship", "love", "worship", "suffering", "holiness", "evangelism", "family"]
docs = ["salvation by grace", "the Lordship of Christ", "the church", "baptism", "resurrection", "the Holy Spirit", "sin", "scripture"]
appr = ["Expository", "Expository", "Topical", "Textual", "Narrative", "Doctrinal"]

def sermon(i, day, hhmm, service, series=""):
    t = texts[i % len(texts)]
    body = " ".join(["We read in %s that God is faithful and you can trust Him. Do we believe it? Consider also %s." % (t, random.choice(texts))] * random.randint(30, 70))
    ai = None if i % 9 == 4 else {"bigIdea": "God gives enough light for the next faithful step in " + t + ".", "approach": random.choice(appr), "tone": random.sample(["hopeful", "urgent", "pastoral", "challenging", "warm"], 2), "themes": random.sample(themes, 3), "doctrines": random.sample(docs, 2), "gaps": [], "scriptures": [{"ref": t, "use": "main text"}], "at": 1}
    return {"id": "s%02d" % i, "updatedAt": 1700000000000 + i, "meta": {"title": "Sermon %d on %s" % (i + 1, t.rsplit(" ", 1)[0]), "text": t, "when": "%sT%s" % (day.isoformat(), hhmm), "service": service, "place": "Bridge Creek church of Christ", "speaker": "Jarred Pettijohn", "wpm": 140, "series": series, "more": []}, "html": "<p>" + body + "</p>", "slides": [], "manual": {}, "ai": ai}

recs = []
for w in range(30):   # thirty Sundays back from the last one: every morning, most evenings, and some Wednesdays
    sun = LAST_SUN - datetime.timedelta(days=7 * w)
    recs.append(sermon(len(recs), sun, "10:00", "Sunday AM", "Walking in the Light" if w < 5 else "Letters to the Churches" if 12 <= w < 18 else ""))
    if w % 3 != 2: recs.append(sermon(len(recs), sun, "18:00", "Sunday PM", "Questions People Ask" if 6 <= w < 10 else ""))
    if w % 4 == 1: recs.append(sermon(len(recs), sun + datetime.timedelta(days=3), "19:00", "Wednesday Bible Study"))
recs.append({**sermon(len(recs), NEXT_SUN, "10:00", "Sunday AM", "Walking in the Light"), "html": "<p><br></p>"})   # next Sunday morning is already started
recs[-1]["meta"]["title"] = "Next Sunday, already started"
NEXT_ID = recs[-1]["id"]

SAMPLE = """const smp = async () => ({text:''}); smp.json = async (p) => { window.__p = p; await new Promise(r => setTimeout(r, 200));
  if (p.includes('lay out a sermon series')) return { weeks: [{ title: 'Blessed Are the Poor in Spirit', text: 'Matt 5:1-6', aim: 'See that the kingdom begins with knowing our need.' }, { title: 'Blessed Are the Merciful', text: 'Matthew 5:7-12', aim: 'Show mercy as those who received it.' }, { title: 'Salt and Light', text: 'Matthew 5:13-16', aim: 'Live so that others glorify the Father.' }, { title: 'Not to Abolish but to Fulfill', text: 'Matthew 5:17-20', aim: 'Honor all that God has said.' }] };
  if (p.includes('whole body of preaching')) return { overview: 'Mostly expository and strongly New Testament.', patterns: ['Applications land on personal obedience'], wellCovered: ['Grace'], underrepresented: ['Minor prophets'], recurringGaps: [], ideas: [{ title: 'Do This in Remembrance', text: '1 Corinthians 11:23-26', why: 'Teaches the Supper.' }, { title: 'What Does the Lord Require?', text: 'Micah 6:6-8', why: 'Brings the prophets back into view.' }] };
  return {}; };"""
INIT_LOCAL = SAMPLE + "window.claude = { use: async n => n === 'sample' ? smp : null };"
INIT_ACCOUNT = SAMPLE + """
const wait = ms => new Promise(r => setTimeout(r, ms));
const call = async (op, path, v) => (await fetch('/__db', { method: 'POST', body: JSON.stringify({ who: WHO, op, path, v }) })).json();
const snap = (path, text) => ({ id: path.split('/').pop(), exists: text != null, data: () => text != null ? JSON.parse(text) : undefined, metadata: { hasPendingWrites: false } });
const doc = path => ({ async get() { return snap(path, (await call('get', path)).v); }, async set(v) { await call('set', path, JSON.stringify(v)); }, async delete() { await call('del', path); },
  onSnapshot(cb) { let last, on = true; (async () => { while (on) { try { const v = (await call('get', path)).v; if (v !== last) { last = v; cb(snap(path, v)); } } catch {} await wait(150); } })(); return () => { on = false; }; } });
const collection = path => ({ doc: id => doc(path + '/' + id), orderBy() { return this; }, limit() { return this; },
  async get() { const r = (await call('list', path)).v; return { docs: r.map(([k, v]) => snap(k, v)) }; },
  onSnapshot(cb) { let sent = new Map(), on = true, first = true; (async () => { while (on) { try { const now = new Map((await call('list', path)).v);
      const ch = [...now].filter(([k, v]) => sent.get(k) !== v).map(([k, v]) => ({ type: sent.has(k) ? 'modified' : 'added', doc: snap(k, v) })).concat([...sent.keys()].filter(k => !now.has(k)).map(k => ({ type: 'removed', doc: snap(k, null) })));
      sent = now; if (ch.length || first) { first = false; cb({ docChanges: () => ch }); } } catch {} await wait(150); } })(); return () => { on = false; }; } });
window.claude = { use: async n => n === 'sample' ? smp : n === 'db' ? { doc, collection } : n === 'user' ? { id: async () => 'u1' } : n === 'assets' ? { async upload(b) { return { id: WHO + 'a', url: '/_blob/a', sizeBytes: b.size }; } } : null };
"""
SEED = """recs => new Promise(res => { const q = indexedDB.open('pulpit-binder', 2); q.onupgradeneeded = () => { q.result.createObjectStore('sermons', { keyPath: 'id' }); q.result.createObjectStore('kv', { keyPath: 'k' }); };
  q.onsuccess = () => { const tx = q.result.transaction('sermons', 'readwrite'); const st = tx.objectStore('sermons'); st.clear(); recs.forEach(r => st.put(r)); tx.oncomplete = () => { q.result.close(); res(); }; }; })"""
DB = {}
fails = []
def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name, "" if ok else f"got {got!r} want {want!r}")
    if not ok: fails.append(name)
async def until(page, js, timeout=8):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if await page.evaluate(js): return True
        await page.wait_for_timeout(100)
    return False

async def new_page(b, errs, init, width=1400, dark=False):
    ctx = await b.new_context(viewport={"width": width, "height": 900}, color_scheme="dark" if dark else "light", has_touch=width < 700)
    await ctx.add_init_script(init)
    page = await ctx.new_page()
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: m.type == "error" and "ERR_FAILED" not in m.text and errs.append(m.text))
    async def route(r):
        u = r.request.url
        if u.endswith("/__db"):
            q = json.loads(r.request.post_data); op, path = q["op"], q["path"]
            if op == "get": v = DB.get(path)
            elif op == "list": n = path.count("/") + 1; v = [[k, DB[k]] for k in list(DB) if k.startswith(path + "/") and k.count("/") == n]
            else:
                v = True
                if op == "set": DB[path] = q["v"]
                else: DB.pop(path, None)
            await r.fulfill(body=json.dumps({"v": v}), content_type="application/json")
        elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", content_type="text/html")
        else: await r.abort()
    await page.route("**/*", route)
    return ctx, page
async def start(page, seed, hash="#sermons"):
    await page.goto("https://x.test/#build"); await page.wait_for_timeout(500)
    await page.evaluate(SEED, seed)
    await page.goto("https://x.test/" + hash); await page.reload(); await page.wait_for_timeout(1200)
async def tab(page, name):
    await page.click("#svt-" + name); await page.wait_for_timeout(250)
async def to(page, v):   # to a binder section from wherever: inside a sermon the way there is Binder
    if not await page.is_visible("#tab-" + v): await page.click("#tab-binder")
    await page.click("#tab-" + v)
async def wide(page): return await page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
iso = lambda d: d.isoformat()

async def functional(b):
    errs = []
    ctx, page = await new_page(b, errs, INIT_LOCAL)
    await start(page, recs)
    # 1. by month
    check("Sermons tab is selected", await page.get_attribute("#tab-sermons", "aria-selected"), "true")
    check("the sermon bar is out of the way", await page.evaluate("getComputedStyle(document.querySelector('#sermon-bar')).display"), "none")
    check("the list is the first view", await page.get_attribute("#svt-list", "aria-selected"), "true")
    await page.click("#svt-month"); await page.wait_for_timeout(300)
    check("By month is a view of its own", await page.get_attribute("#svt-month", "aria-selected"), "true")
    check("twelve months", await page.locator(".sm-month").count(), 12)
    check("the year is this year", await page.input_value(".sv-year select"), str(TODAY.year))
    n_this_year = sum(1 for r in recs if r["meta"]["when"].startswith(str(TODAY.year)))
    check("every sermon dated this year is on the grid", await page.evaluate("document.querySelectorAll('.sm-sun .sm-e:not(.plan)').length + document.querySelectorAll('.sm-other button:not(.plan)').length"), n_this_year)
    check("a month counts its Sundays", await page.evaluate("[...document.querySelectorAll('.sm-month')].every(m => { const n = m.querySelectorAll('.sm-sun:not(.none)').length; return (n === 4 || n === 5) && m.querySelector('.sm-head').textContent.includes(n + ' Sundays'); })"))
    check("the summary counts Sundays with a sermon", "a sermon on" in await page.text_content(".sv-bar .hint"))
    check("Sundays ahead can be planned from the grid", await page.locator(".sm-sun.ahead .sm-add").count() > 0 or TODAY.month == 12 and TODAY.day > 24)
    had_earlier = any(r["meta"]["when"].startswith(str(TODAY.year - 1)) for r in recs)
    check("the year before is offered only when it holds sermons", await page.is_enabled(".sv-year .icon-btn >> nth=0"), had_earlier)
    if had_earlier:
        await page.click(".sv-year .icon-btn >> nth=0"); await page.wait_for_timeout(200)
        check("the year steps back", await page.input_value(".sv-year select"), str(TODAY.year - 1))
    await page.select_option(".sv-year select", str(TODAY.year + 1)); await page.wait_for_timeout(200)
    check("next year is there to plan in, every Sunday of it", await page.locator(".sm-sun.ahead .sm-add").count() >= 52)
    await page.select_option(".sv-year select", str(TODAY.year)); await page.wait_for_timeout(200)
    # open a sermon from the grid
    title = await page.text_content(".sm-sun .sm-e:not(.plan) .t >> nth=0")
    await page.click(".sm-sun .sm-e:not(.plan) >> nth=0"); await page.wait_for_timeout(700)
    check("a sermon opens from the grid, in the manuscript", [await page.evaluate("document.body.dataset.view"), await page.input_value("#m-title")], ["edit", title])
    await to(page, "sermons"); await page.wait_for_timeout(500)
    # by series
    await tab(page, "series")
    names = await page.evaluate("[...document.querySelectorAll('.sv-g .g-t b')].map(b => b.textContent)")
    check("series, most recent first, then the rest", names, ["Walking in the Light", "Questions People Ask", "Letters to the Churches", "Not in a series"])
    check("a series lists its sermons in the order preached", await page.evaluate("[...document.querySelector('.sv-g').querySelectorAll('.sv-row .sv-n')].map(n => n.textContent)"), ["1", "2", "3", "4", "5", "6"])
    check("the series counts its sermons", await page.text_content(".sv-g .g-n >> nth=0"), "6")
    # by topic
    await tab(page, "topic")
    check("themes are groups, most preached first", await page.evaluate("(() => { const n = [...document.querySelectorAll('.sv-g .g-n')].slice(0, -1).map(e => +e.textContent); return n.length > 5 && n.every((x, i) => !i || n[i - 1] >= x); })()"))
    check("sermons not analyzed have their own group", await page.evaluate("[...document.querySelectorAll('.sv-g .g-t b')].pop().textContent"), "Not analyzed yet")
    await page.click(".sv-seg .chip >> text=Doctrines"); await page.wait_for_timeout(200)
    check("doctrines are groups too", await page.evaluate("[...document.querySelectorAll('.sv-g .g-t b')].some(b => b.textContent === 'Baptism')"))
    await page.click(".sv-seg .chip >> text=Themes"); await page.wait_for_timeout(200)
    # by book
    await tab(page, "book")
    check("Old Testament and New Testament", await page.evaluate("[...document.querySelectorAll('.sv-h')].map(h => h.firstChild.textContent)"), ["Old Testament", "New Testament"])
    check("books in the Bible's order", await page.evaluate("[...document.querySelectorAll('.sv-g .g-t b')].map(b => b.textContent).slice(0, 4)"), ["Genesis", "Exodus", "Psalms", "Proverbs"])
    check("Romans in order of chapter", await page.evaluate("(() => { const g = [...document.querySelectorAll('.sv-g')].find(g => g.querySelector('.g-t b').textContent === 'Romans'); const ch = [...g.querySelectorAll('.sv-x')].map(x => +x.textContent.match(/Romans (\\d+)/)[1]); return ch.length > 2 && ch.every((x, i) => !i || ch[i - 1] <= x); })()"))
    # 2. search
    await page.fill("#sv-q", "Romans"); await page.wait_for_timeout(250)
    check("search narrows the books", await page.evaluate("[...document.querySelectorAll('.sv-g .g-t b')].map(b => b.textContent)"), ["Romans"])
    check("and says how many match", "match “Romans”" in await page.text_content("#sv-sub"))
    await tab(page, "month")
    check("search narrows the grid", await page.evaluate("[...document.querySelectorAll('.sm-e .x')].every(x => x.textContent.includes('Romans'))"))
    await page.fill("#sv-q", ""); await page.wait_for_timeout(250)

    # 3. planning
    await tab(page, "plan")
    check("search is put away on the plan", await page.is_hidden("#sv-q"))
    check("twelve weeks of Sundays ahead", await page.locator(".pl-day").count() >= 12)
    check("next Sunday morning is already a sermon", await page.evaluate("(() => { const s = [...document.querySelectorAll('.pl-slot')].find(s => s.textContent.includes('Next Sunday, already started')); return !!s && s.querySelector('.chip').textContent === 'Sermon' && s.textContent.includes('not written yet'); })()"))
    check("only Sunday services have a place until he says otherwise", await page.evaluate("[...document.querySelectorAll('.sv-seg .chip')].map(c => c.textContent + ':' + c.getAttribute('aria-pressed'))"), ["Sunday AM:true", "Sunday PM:true", "Wednesday Bible Study:false"])
    check("a series still being preached is at the side", await page.evaluate("[...document.querySelectorAll('.pl-side .panel')].some(p => p.querySelector('h2').textContent === 'Series under way' && p.textContent.includes('Walking in the Light'))"))
    await page.click(".pl-slot.open .btn >> nth=0"); await page.wait_for_timeout(200)
    check("the dialog knows the date and service", [await page.input_value("#pl-date"), await page.input_value("#pl-svc")], [iso(NEXT_SUN), "Sunday PM"])
    await page.fill("#pl-name", "A Living Sacrifice"); await page.fill("#pl-text", "rom 12:1-2"); await page.fill("#pl-series", "Walking in the Light"); await page.fill("#pl-note", "Tie it to the congregation's work day.")
    check("a typed text sets the book, chapter, and verses", await page.evaluate("[...['#pl-book','#pl-ch','#pl-v1','#pl-v2']].map(id => { const e = document.querySelector(id); return e.selectedOptions[0] ? e.selectedOptions[0].textContent : ''; })"), ["Romans", "12", "1", "2"])
    await page.screenshot(path=str(OUT / "sermons_plan_dialog.png"))
    vp = page.viewport_size
    for w, scheme in [(vp["width"], "dark"), (390, "light")]:
        await page.set_viewport_size({"width": w, "height": vp["height"] if w > 600 else 844}); await page.emulate_media(color_scheme=scheme); await page.wait_for_timeout(250)
        await page.screenshot(path=str(OUT / f"sermons_plan_dialog_{w}_{scheme}.png"))
        check(f"the plan dialog fits at {w}px", await page.evaluate("document.querySelector('#pl-modal .modal-card').scrollWidth <= document.querySelector('#pl-modal .modal-card').clientWidth"))
    await page.set_viewport_size(vp); await page.emulate_media(color_scheme="light"); await page.wait_for_timeout(200)
    await page.click("#pl-save"); await page.wait_for_timeout(300)
    check("the service is now planned, with its text written out", await page.evaluate("(() => { const s = document.querySelector('.pl-slot.planned'); return [s.querySelector('.t').textContent, s.querySelector('.x').textContent, s.querySelector('.note').textContent]; })()"), ["A Living Sacrifice", "Romans 12:1-2 · Walking in the Light", "Tie it to the congregation's work day."])
    await tab(page, "month")
    if NEXT_SUN.year != TODAY.year: await page.select_option(".sv-year select", str(NEXT_SUN.year)); await page.wait_for_timeout(200)
    check("the plan shows on the year's grid", await page.evaluate("[...document.querySelectorAll('.sm-e.plan .t')].map(t => t.textContent)"), ["A Living Sacrifice"])
    await page.select_option(".sv-year select", str(TODAY.year)); await tab(page, "series")
    check("and under its series", await page.evaluate("[...document.querySelector('.sv-g').querySelectorAll('.sv-row.plan b')].map(b => b.textContent)"), ["A Living Sacrifice"])
    await tab(page, "plan")
    # an idea with no date, then a date
    await page.click("#pl-idea"); await page.wait_for_timeout(200)
    check("an idea starts with no date", [await page.input_value("#pl-date"), await page.text_content("#pl-title")], ["", "Add an idea"])
    await page.click("#pl-save"); await page.wait_for_timeout(100)
    check("an empty plan is not kept", await page.text_content("#pl-msg"), "Give it a title, a text, or a note.")
    check("with nothing chosen yet", [await page.input_value("#pl-book"), await page.is_disabled("#pl-ch")], ["", True])
    await page.select_option("#pl-book", label="John"); await page.wait_for_timeout(50)
    check("choosing a book writes it and offers its chapters", [await page.input_value("#pl-text"), await page.locator("#pl-ch option").count()], ["John", 22])
    await page.select_option("#pl-ch", "6"); await page.wait_for_timeout(50)
    check("a chapter writes the whole chapter, with its verses offered", [await page.input_value("#pl-text"), await page.locator("#pl-v1 option").count()], ["John 6", 72])
    await page.select_option("#pl-v1", "48"); await page.select_option("#pl-v2", "58"); await page.wait_for_timeout(50)
    check("verses write the passage", await page.input_value("#pl-text"), "John 6:48-58")
    check("the last verse starts at the first", await page.evaluate("document.querySelector('#pl-v2').options[1].value"), "48")
    await page.select_option("#pl-v1", "50"); await page.wait_for_timeout(50)
    check("a new first verse clears the last", await page.input_value("#pl-text"), "John 6:50")
    await page.select_option("#pl-v2", "51")
    await page.fill("#pl-text", "Psalm 23"); await page.wait_for_timeout(50)
    check("typing again resets the choices", await page.evaluate("[...['#pl-book','#pl-ch','#pl-v1','#pl-v2']].map(id => { const e = document.querySelector(id); return e.selectedOptions[0] ? e.selectedOptions[0].textContent : ''; })"), ["Psalms", "23", "All", "–"])
    await page.select_option("#pl-v1", "4"); await page.wait_for_timeout(50)
    check("a psalm is written as Psalm", await page.input_value("#pl-text"), "Psalm 23:4")
    await page.fill("#pl-text", "not a reference"); await page.wait_for_timeout(50)
    check("something that is not a reference clears them", [await page.input_value("#pl-book"), await page.is_disabled("#pl-ch")], ["", True])
    await page.select_option("#pl-book", label="John"); await page.select_option("#pl-ch", "6"); await page.select_option("#pl-v1", "50"); await page.select_option("#pl-v2", "51")
    await page.fill("#pl-name", "The Lord's Supper"); await page.click("#pl-save"); await page.wait_for_timeout(300)
    check("the idea waits at the side", await page.evaluate("[...document.querySelectorAll('.pl-side .pl-item b')].map(b => b.textContent).includes(\"The Lord's Supper\")"))
    await page.click(".pl-side .pl-item:has-text(\"The Lord's Supper\") >> text=Give it a date"); await page.wait_for_timeout(200)
    after = NEXT_SUN + datetime.timedelta(days=7)
    check("it is offered the next open service", [await page.input_value("#pl-date"), await page.input_value("#pl-svc")], [iso(after), "Sunday AM"])
    await page.click("#pl-save"); await page.wait_for_timeout(300)
    check("and takes its place in the weeks ahead", await page.evaluate("[...document.querySelectorAll('.pl-main .pl-slot.planned .t')].map(t => t.textContent)"), ["A Living Sacrifice", "The Lord's Supper"])
    # lay out a series, with Claude drafting the weeks
    await page.click("#pl-series-btn"); await page.wait_for_timeout(200)
    await page.fill("#ps-name", "The Sermon on the Mount"); await page.fill("#ps-about", "Matthew 5, the beatitudes through the law"); await page.fill("#ps-n", "4")
    await page.click("#ps-draft"); await until(page, "document.querySelector('#ps-lines').value.split('\\n').length === 4")
    check("Claude is asked as a preacher in the churches of Christ", await page.evaluate("window.__p.includes('preacher in the churches of Christ') && window.__p.includes('The Sermon on the Mount') && window.__p.includes('Number of sermons: 4')"))
    check("the draft fills the lines", (await page.input_value("#ps-lines")).split("\n")[0], "Blessed Are the Poor in Spirit | Matt 5:1-6")
    check("the run of weeks is spelled out", "4 sermons, one a week" in await page.text_content("#ps-run"))
    check("a series starts on the first service of the week, at its next open date", [await page.input_value("#ps-svc"), await page.input_value("#ps-date")], ["Sunday AM", iso(after + datetime.timedelta(days=7))])
    await page.select_option("#ps-svc", "Sunday PM"); await page.wait_for_timeout(100)
    check("and follows the service until a date is chosen", await page.input_value("#ps-date"), iso(after))
    await page.select_option("#ps-svc", "Sunday AM"); await page.fill("#ps-date", iso(after)); await page.wait_for_timeout(100)
    await page.click("#ps-go"); await page.wait_for_timeout(400)
    plan = await page.evaluate("Object.values(JSON.parse(localStorage.getItem('pb-plan'))).filter(p => p.series === 'The Sermon on the Mount').sort((a, b) => a.date.localeCompare(b.date)).map(p => [p.date, p.service, p.title, p.text, p.note])")
    weeks = [iso(after + datetime.timedelta(days=7 * k)) for k in range(1, 5)]   # the first week is taken by The Lord's Supper, so the series starts the week after
    check("four weeks are planned, passing over the one already filled", [p[0] for p in plan], weeks)
    check("each with its title, text written out, and Claude's aim as the note", plan[0][1:], ["Sunday AM", "Blessed Are the Poor in Spirit", "Matthew 5:1-6", "See that the kingdom begins with knowing our need."])
    await page.screenshot(path=str(OUT / "sermons_plan_filled.png"), full_page=True)
    # a plan whose date has passed
    await page.evaluate("d => { const p = JSON.parse(localStorage.getItem('pb-plan')); p.late1 = { id: 'late1', u: Date.now(), date: d, service: 'Sunday PM', title: 'Never Started', text: '', series: '', note: '' }; localStorage.setItem('pb-plan', JSON.stringify(p)); }", iso(LAST_SUN - datetime.timedelta(days=7)))
    await page.reload(); await page.wait_for_timeout(1200)
    check("the plan is still there after a reload", await page.locator(".pl-main .pl-slot.planned").count(), 6)
    check("a passed date is called out", await page.evaluate("[...document.querySelectorAll('.pl-side .panel h2')].map(h => h.textContent)[0]"), "Planned dates that have passed")
    await page.click(".pl-item.late >> text=Move to the next open date"); await page.wait_for_timeout(300)
    check("and moves to the next open Sunday evening", await page.evaluate("JSON.parse(localStorage.getItem('pb-plan')).late1.date"), iso(after))
    # start writing
    await page.click(".pl-slot.planned:has-text('A Living Sacrifice') >> text=Start writing"); await page.wait_for_timeout(900)
    check("Start writing opens a new sermon in the manuscript", [await page.evaluate("document.body.dataset.view"), await page.input_value("#m-title"), await page.input_value("#m-text"), await page.input_value("#m-when"), await page.input_value("#m-service")], ["edit", "A Living Sacrifice", "Romans 12:1-2", iso(NEXT_SUN) + "T18:00", "Sunday PM"])
    check("in its series, with the passage as a Scripture section", [await page.evaluate("[...document.querySelectorAll('#tagbar .chip')].some(c => c.textContent.includes('Walking in the Light'))"), await page.evaluate("document.querySelector('#editor .pb-scripture').dataset.ref")], [True, "Romans 12:1-2"])
    await page.click("#tab-study"); await page.wait_for_timeout(400)
    check("the planning note is in the study notes", "From the plan: Tie it to the congregation's work day." in await page.evaluate("[...document.querySelectorAll('#st-notes textarea')].map(t => t.value).join('|')"))
    await to(page, "sermons"); await page.wait_for_timeout(1800)
    check("the plan gave way to the sermon", await page.evaluate("(() => { const s = [...document.querySelectorAll('.pl-slot')].filter(s => s.textContent.includes('A Living Sacrifice')); return s.length === 1 && s[0].querySelector('.chip').textContent === 'Sermon'; })()"))
    # change and remove
    await page.click(".pl-slot.planned:has-text('Salt and Light') >> text=Change"); await page.wait_for_timeout(200)
    check("Change opens the plan as it stands", [await page.text_content("#pl-title"), await page.input_value("#pl-text")], ["Change the plan", "Matthew 5:13-16"])
    check("and its text in the choices", await page.evaluate("[...['#pl-book','#pl-ch','#pl-v1','#pl-v2']].map(id => { const e = document.querySelector(id); return e.selectedOptions[0] ? e.selectedOptions[0].textContent : ''; })"), ["Matthew", "5", "13", "16"])
    await page.click("#pl-del"); await page.wait_for_timeout(200); await page.click(".modal-card >> text=Remove >> nth=-1"); await page.wait_for_timeout(300)
    check("Remove takes it off the plan", await page.locator(".pl-slot.planned:has-text('Salt and Light')").count(), 0)
    # a mid-week service joins the plan
    await page.click(".sv-seg .chip >> text=Wednesday Bible Study"); await page.wait_for_timeout(250)
    check("a mid-week service can be given a place", await page.evaluate("[...document.querySelectorAll('.pl-slot.open .k')].some(k => k.textContent.startsWith('Wednesday Bible Study'))"))
    await page.click(".sv-seg .chip >> text=Wednesday Bible Study"); await page.wait_for_timeout(250)
    # 4. Claude's ideas from the Overview
    await to(page, "dash"); await page.wait_for_timeout(900); await page.click("#btn-dash-ai"); await until(page, "!!document.querySelector('#dash-ai-out .idea')")
    await to(page, "sermons"); await page.wait_for_timeout(1800)
    check("Claude's ideas from the Overview are offered", await page.evaluate("[...document.querySelectorAll('.pl-side .panel')].filter(p => p.querySelector('h2').textContent.startsWith('From Claude')).flatMap(p => [...p.querySelectorAll('.pl-item b')].map(b => b.textContent))"), ["Do This in Remembrance", "What Does the Lord Require?"])
    await page.click(".pl-item:has-text('Do This in Remembrance') >> text=Keep this idea"); await page.wait_for_timeout(300)
    check("a kept idea moves to Ideas for later", await page.evaluate("(() => { const p = [...document.querySelectorAll('.pl-side .panel')].find(p => p.querySelector('h2').textContent === 'Ideas for later'); return [...p.querySelectorAll('.pl-item b')].map(b => b.textContent); })()"), ["Do This in Remembrance"])
    # keyboard: the views are a tab list
    await page.focus("#svt-plan"); await page.keyboard.press("Home"); await page.wait_for_timeout(200)
    check("Home goes to the list", [await page.get_attribute("#svt-list", "aria-selected"), await page.evaluate("document.activeElement.id")], ["true", "svt-list"])
    await page.keyboard.press("ArrowRight"); await page.wait_for_timeout(200)
    check("Arrow right goes to By month", await page.get_attribute("#svt-month", "aria-selected"), "true")
    await page.reload(); await page.wait_for_timeout(1200)
    check("the view is remembered", await page.get_attribute("#svt-month", "aria-selected"), "true")
    check("no errors on the page", errs, [])
    await ctx.close()

async def account(b):
    """Two machines on one account, then a third that planned before it could reach the account."""
    errs = []
    two = [r for r in recs if r["id"] in ("s00", NEXT_ID)]
    ctxA, A = await new_page(b, errs, "const WHO = 'A';" + INIT_ACCOUNT)
    await A.goto("https://x.test/#build"); await A.wait_for_timeout(400); await A.evaluate("localStorage.setItem('pb-sermons-sub', 'plan')")
    await start(A, two); await until(A, "document.querySelector('#sync').dataset.state === 'synced'", 20)
    await A.click(".pl-slot.open .btn >> nth=0"); await A.fill("#pl-name", "Planned on the first machine"); await A.click("#pl-save")
    async def in_account(title):
        t0 = time.time()
        while time.time() - t0 < 8:
            j = json.loads(DB.get("data/users/u1/_plan", "{}"))
            if any(p.get("title") == title and not p.get("x") for p in j.get("items", {}).values()): return True
            await A.wait_for_timeout(100)
        return False
    check("a plan goes up to the account", await in_account("Planned on the first machine"))
    ctxB, B = await new_page(b, errs, "const WHO = 'B';" + INIT_ACCOUNT)
    await B.goto("https://x.test/#build"); await B.wait_for_timeout(400); await B.evaluate("localStorage.setItem('pb-sermons-sub', 'plan')")
    await B.goto("https://x.test/#sermons"); await B.reload()
    check("and shows on another machine", await until(B, "[...document.querySelectorAll('.pl-slot.planned .t')].some(t => t.textContent === 'Planned on the first machine')", 15))
    await B.click(".pl-slot.planned >> text=Change"); await B.click("#pl-del"); await B.wait_for_timeout(200); await B.click(".modal-card >> text=Remove >> nth=-1")
    check("removed there, it goes here", await until(A, "!document.querySelector('.pl-slot.planned')", 10))
    await A.click("#pl-idea"); await A.fill("#pl-name", "An idea in the account"); await A.click("#pl-save"); check("an idea goes up", await in_account("An idea in the account"))
    # a third machine planned something before it ever reached the account
    ctxC, C = await new_page(b, errs, "const WHO = 'C';" + INIT_ACCOUNT)
    await C.goto("https://x.test/#build"); await C.wait_for_timeout(300)
    await C.evaluate("localStorage.setItem('pb-sermons-sub', 'plan'); localStorage.setItem('pb-plan', JSON.stringify({ early1: { id: 'early1', u: Date.now(), date: '', service: '', title: 'Planned before the account', text: '', series: '', note: '' } }))")
    await C.goto("https://x.test/#sermons"); await C.reload()
    check("a plan made before the account was reached is merged in", await in_account("Planned before the account") and await in_account("An idea in the account"))
    check("and both show there", await until(C, "['Planned before the account', 'An idea in the account'].every(t => [...document.querySelectorAll('.pl-side .pl-item b')].some(b => b.textContent === t))", 10))
    check("and reach the first machine", await until(A, "[...document.querySelectorAll('.pl-side .pl-item b')].some(b => b.textContent === 'Planned before the account')", 10))
    check("no errors with the account", errs, [])
    for c in (ctxA, ctxB, ctxC): await c.close()

async def listview(b):
    """The List view: every sermon as a row, filters, sorting, more about a sermon, and links into its parts and materials."""
    import copy
    seed = copy.deepcopy(recs)
    slide = {"made": "statement", "text": "One thing to remember", "notes": "", "body": []}
    seed[3]["slides"] = [dict(slide) for _ in range(4)]; seed[10]["slides"] = [dict(slide) for _ in range(9)]
    again = seed[6]; again["meta"]["more"] = [{"id": "d1", "when": "%sT18:00" % (LAST_SUN - datetime.timedelta(days=400)).isoformat(), "service": "Gospel Meeting", "place": "A sister congregation"}]
    seed.append({**sermon(len(seed), TODAY, "10:00", "Sunday AM"), "html": "<p><br></p>", "ai": None}); seed[-1]["meta"].update(title="An idea with no date or text", when="", text="")
    N = len(seed)
    errs = []
    ctx, page = await new_page(b, errs, INIT_LOCAL)
    await start(page, seed)
    await tab(page, "list")
    rows = lambda: page.locator(".sl tr.sl-r").count()
    count = lambda: page.text_content("#sl-count")
    titles = lambda n=3: page.evaluate("n => [...document.querySelectorAll('.sl .sl-title')].slice(0, n).map(b => b.textContent)", n)
    async def pick(id, value): await page.select_option("#sl-" + id, value); await page.wait_for_timeout(200)
    check("List is a view of its own", await page.get_attribute("#svt-list", "aria-selected"), "true")
    check("every sermon is a row", await rows(), N)
    check("the newest comes first", (await titles(1))[0], "Next Sunday, already started")
    check("a sermon with no date is last, whichever way the dates run", await page.evaluate("[...document.querySelectorAll('.sl .sl-title')].pop().textContent"), "An idea with no date or text")
    check("a row carries its date, text, service, and length", await page.evaluate("(() => { const r = document.querySelectorAll('.sl tr.sl-r')[1]; return ['.sl-d', '.sl-ref', '.sl-svc', '.sl-len'].every(c => r.querySelector(c).textContent.trim()); })()"))
    check("and three ways in", await page.evaluate("[...document.querySelector('.sl tr.sl-r .sl-go').children].map(b => b.textContent)"), ["Manuscript", "Slides", "Materials"])
    # filters
    n_pm = sum(1 for r in seed if r["meta"]["service"] == "Sunday PM")
    await pick("svc", "sunday pm")
    check("the service filter narrows the list", [await rows(), await count()], [n_pm, f"{n_pm} of {N} sermons shown"])
    check("and leaves the keyboard where it was", await page.evaluate("document.activeElement.id"), "sl-svc")
    await pick("series", "walking in the light")
    check("filters that leave nothing say so", [await rows(), await page.text_content("#sv-body .empty")], [0, "No sermon matches these filters."])
    await page.click("#sl-clear"); await page.wait_for_timeout(200)
    check("Clear filters brings every sermon back", [await rows(), await page.input_value("#sl-svc"), await page.input_value("#sl-series"), await page.is_visible("#sl-clear")], [N, "all", "all", False])
    await pick("svc", "gospel meeting")
    check("a sermon is found by any time it was preached", await titles(), [again["meta"]["title"]])
    check("and shows that time's date", str((LAST_SUN - datetime.timedelta(days=400)).year) in await page.text_content(".sl tr.sl-r .sl-d"))
    await pick("svc", "all")
    n_walk = sum(1 for r in seed if r["meta"]["series"] == "Walking in the Light")
    await page.click(".sl-tags button:has-text('Walking in the Light') >> nth=0"); await page.wait_for_timeout(200)
    check("a series name on a row filters to that series", [await rows(), await page.input_value("#sl-series")], [n_walk, "walking in the light"])
    await pick("series", "none")
    check("Not in a series", await rows(), sum(1 for r in seed if not r["meta"]["series"]))
    await pick("series", "all")
    n_rom = sum(1 for r in seed if r["meta"]["text"].startswith("Romans"))
    await page.select_option("#sl-book", label="Romans"); await page.wait_for_timeout(200)
    check("the book filter", [await rows(), await page.evaluate("[...document.querySelectorAll('.sl .sl-ref')].every(c => c.textContent.startsWith('Romans'))")], [n_rom, True])
    await pick("book", "none"); check("No primary text", await titles(), ["An idea with no date or text"]); await pick("book", "all")
    for value, want, name in (("slides", 2, "With slides"), ("noslides", N - 2, "Without slides"), ("noai", sum(1 for r in seed if not r["ai"]), "Not read by Claude yet"), ("again", 1, "Preached more than once"), ("undated", 1, "No date yet")):
        await pick("show", value); check("Show: " + name, await rows(), want)
    await pick("show", "all")
    n_year = sum(1 for r in seed if any(d["when"].startswith(str(TODAY.year)) for d in [r["meta"], *r["meta"].get("more", [])]))
    await pick("year", str(TODAY.year)); check("the year filter", await rows(), n_year); await pick("year", "all")
    await page.fill("#sv-q", "romans"); await page.wait_for_timeout(250)
    check("the search box narrows the list too", [await rows() > 0, await rows() < N, await page.is_visible("#sl-clear")], [True, True, True])
    await page.click("#sl-clear"); await page.wait_for_timeout(200)
    check("and Clear filters empties it", [await page.input_value("#sv-q"), await rows()], ["", N])
    # sorting
    by_title = sorted((r["meta"]["title"] for r in seed), key=str.lower)
    await page.click(".sl th button[data-k='title']"); await page.wait_for_timeout(200)
    check("a heading sorts by its column", [(await titles(1))[0], await page.get_attribute(".sl th:has(button[data-k='title'])", "aria-sort"), await page.input_value("#sl-sort")], [by_title[0], "ascending", "title:1"])
    check("and keeps the keyboard on the heading", await page.evaluate("document.activeElement.dataset.k"), "title")
    await page.click(".sl th button[data-k='title']"); await page.wait_for_timeout(200)
    check("choosing it again turns the order round", [(await titles(1))[0], await page.get_attribute(".sl th:has(button[data-k='title'])", "aria-sort")], [by_title[-1], "descending"])
    await pick("sort", "text:1")
    check("Bible order starts at Genesis", (await page.text_content(".sl tr.sl-r .sl-ref")).startswith("Genesis"))
    await pick("sort", "slides:-1")
    check("Most slides first", await page.evaluate("[...document.querySelectorAll('.sl .sl-sl')].slice(0, 3).map(c => c.textContent)"), ["9", "4", ""])
    await pick("sort", "when:-1")
    # more about a sermon
    await pick("svc", "gospel meeting")
    await page.click(".sl-tog"); await page.wait_for_timeout(150)
    more = await page.evaluate("""(() => { const m = document.querySelector('.sl tr.sl-more:not([hidden]) .sl-m'); if (!m) return null;
      const dl = Object.fromEntries([...m.querySelectorAll('dt')].map(d => [d.textContent, d.nextElementSibling.textContent]));
      return { heads: [...m.querySelectorAll('h3')].map(h => h.textContent), links: [...m.querySelectorAll('.sl-links')].map(l => [...l.children].map(b => b.textContent)), preached: dl.Preached.split('\\n').length, keys: Object.keys(dl) }; })()""")
    check("the arrow opens the rest of what is known", more and more["heads"], ["Big idea", "Open", "Materials", "About this sermon"])
    check("each time it was preached is listed", more and more["preached"], 2)
    check("with its text, length, slides, and what Claude found", more and [k for k in ("Preached", "Text", "Length", "Slides", "Scripture", "Themes", "Doctrines") if k in more["keys"]], ["Preached", "Text", "Length", "Slides", "Scripture", "Themes", "Doctrines"])
    check("links to every part of the sermon", more and more["links"][0], ["Details", "Manuscript", "Study", "Slides", "Present", "Analysis", "Listen"])
    check("and to each of its materials", more and more["links"][1], ["Slide theme", "PowerPoint", "Bulletin", "Scripture reading", "Social media invitations", "Quotes to share"])
    check("the arrow says it is open", await page.get_attribute(".sl-tog", "aria-expanded"), "true")
    await page.click(".sl-m .sl-a:has-text('Bulletin')"); await page.wait_for_timeout(700)
    check("a materials link opens that sermon's Materials", [await page.evaluate("document.body.dataset.view"), await page.input_value("#m-title")], ["materials", again["meta"]["title"]])
    check("at that part of the page", await page.evaluate("(() => { const r = document.querySelector('#mat-bulletin').getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight * 0.6; })()"))
    await to(page, "sermons"); await page.wait_for_timeout(900)
    check("coming back, the list is as it was left", [await page.get_attribute("#svt-list", "aria-selected"), await page.input_value("#sl-svc"), await page.get_attribute(".sl-tog", "aria-expanded")], ["true", "gospel meeting", "true"])
    await page.click(".sl-tog"); await page.wait_for_timeout(100)
    check("the arrow closes it again", [await page.get_attribute(".sl-tog", "aria-expanded"), await page.locator(".sl tr.sl-more:not([hidden])").count()], ["false", 0])
    await page.click(".sl tr.sl-r .sl-go .sl-a:has-text('Slides')"); await page.wait_for_timeout(600)
    check("Slides on a row opens that sermon's slides", [await page.evaluate("document.body.dataset.view"), await page.get_attribute("#sub-slides", "aria-selected"), await page.input_value("#m-title")], ["build", "true", again["meta"]["title"]])
    await to(page, "sermons"); await page.wait_for_timeout(900)
    await page.click(".sl .sl-title"); await page.wait_for_timeout(600)
    check("the title opens the manuscript", await page.evaluate("document.body.dataset.view"), "edit")
    check("no errors on the page", errs, [])
    await ctx.close()
    # a long binder is shown a hundred at a time
    errs = []
    ctx, page = await new_page(b, errs, INIT_LOCAL)
    big = seed + [sermon(200 + k, LAST_SUN - datetime.timedelta(days=7 * (40 + k)), "10:00", "Sunday AM") for k in range(75)]
    await page.goto("https://x.test/#build"); await page.wait_for_timeout(300); await page.evaluate("localStorage.setItem('pb-sermons-sub', 'list')")
    await start(page, big)
    check("a long binder shows a hundred sermons first", [await page.locator(".sl tr.sl-r").count(), await page.text_content("#sl-more-btn")], [100, f"Show {len(big) - 100} more"])
    await page.click("#sl-more-btn"); await page.wait_for_timeout(250)
    check("and the rest when asked", [await page.locator(".sl tr.sl-r").count(), await page.locator("#sl-more-btn").count()], [len(big), 0])
    check("no errors with a long binder", errs, [])
    await ctx.close()

async def shots(b):
    """Every view in light, dark, and on a phone, with a plan in place."""
    plan = {}
    def put(id, day, service, title, text, series="", note=""): plan[id] = {"id": id, "u": 1, "date": iso(day) if day else "", "service": service, "title": title, "text": text, "series": series, "note": note}
    put("p1", NEXT_SUN, "Sunday PM", "A Living Sacrifice", "Romans 12:1-2", "Walking in the Light", "Tie it to the congregation's work day.")
    for k, (t, x) in enumerate([("Blessed Are the Poor in Spirit", "Matthew 5:1-6"), ("Blessed Are the Merciful", "Matthew 5:7-12"), ("Salt and Light", "Matthew 5:13-16")]): put("q%d" % k, NEXT_SUN + datetime.timedelta(days=7 * (k + 1)), "Sunday AM", t, x, "The Sermon on the Mount")
    put("i1", None, "", "The Lord's Supper", "1 Corinthians 11:23-26", "", "For a Sunday evening.")
    put("l1", LAST_SUN - datetime.timedelta(days=7), "Sunday PM", "Never Started", "James 1:22-25")
    for tag, width, dark in (("light", 1400, False), ("dark", 1400, True), ("phone", 390, False), ("phone_dark", 390, True), ("tablet", 820, False)):
        errs = []
        ctx, page = await new_page(b, errs, INIT_LOCAL, width, dark)
        await page.goto("https://x.test/#build"); await page.wait_for_timeout(300)
        await page.evaluate("p => { localStorage.setItem('pb-plan', JSON.stringify(p)); localStorage.setItem('pb-sermons-sub', 'month'); }", plan)
        await start(page, recs)
        for name in ("month", "series", "topic", "book", "list", "plan"):
            await tab(page, name)
            if name == "list": await page.click(".sl-tog >> nth=1"); await page.wait_for_timeout(150)   # one sermon opened, to see the rest of it
            await page.screenshot(path=str(OUT / f"sermons_{name}_{tag}.png"), full_page=tag != "tablet")
            check(f"{tag}: {name} is no wider than the screen", await wide(page))
        await page.click("#pl-add"); await page.wait_for_timeout(250); await page.screenshot(path=str(OUT / f"sermons_dialog_{tag}.png")); await page.click("#pl-cancel")
        if tag in ("light", "phone"):
            await page.click("#pl-series-btn"); await page.wait_for_timeout(250); await page.screenshot(path=str(OUT / f"sermons_series_dialog_{tag}.png")); await page.click("#ps-cancel")
        check(f"{tag}: the binder's two sections, none cut off", await page.evaluate("(() => { const t = [...document.querySelectorAll('.tabs .tab')].filter(b => !b.hidden); return t.length === 2 && t.every(b => { const r = b.getBoundingClientRect(), x = b.querySelector('.tab-tx'); return r.width > 0 && x.scrollWidth <= b.clientWidth + 1; }); })()"))
        check(f"{tag}: no errors", errs, [])
        await ctx.close()

async def main():
    only = [a for a in sys.argv[1:]]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        if not only or "functional" in only: await functional(b)
        if not only or "list" in only: await listview(b)
        if not only or "account" in only: await account(b)
        if not only or "shots" in only: await shots(b)
        await b.close()
    print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    sys.exit(1 if fails else 0)
asyncio.run(main())
