"""Versions, and two machines that never make a second sermon. The mock account lives in this script (the page reaches it
with fetch), so two browser contexts, each with its own storage and device id like two real machines, share one account.
Covers:
  1. opening a sermon on another machine, with the Study side tab showing and a recording attached, writes nothing
  2. a machine that starts with an older copy takes the account's copy, and the first change after a new sitting keeps
     the earlier wording as a version
  3. versions come from changes only: opening makes none, a new sitting on another machine makes one, quick back and
     forth makes no more; the deck is stored once and borrowed after that
  4. the manuscript changed on one machine and the study notes on the other: merged, nothing to choose between
  5. the manuscript changed on both: still one sermon, the other wording kept as a version
  6. the Versions panel: list, read, compare, name, restore, open as a new sermon, delete; thinning; deleting a sermon
     takes its versions
  7. with no account, versions are kept in the browser, and go up when the account can be reached"""
import asyncio, json, pathlib, sys, time
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
JSZIP = open(ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read()
OUT = ROOT / "tests" / "out"

DB, LOG = {}, []   # the account: path -> JSON text; and every write as (who, op, path)

INIT = """
const wait = ms => new Promise(r => setTimeout(r, ms));
const call = async (op, path, v) => { if (window.__fail) { const e = new Error('offline ' + op); e.code = 'unavailable'; throw e; }
  return (await fetch('/__db', { method: 'POST', body: JSON.stringify({ who: WHO, op, path, v }) })).json(); };
const snap = (path, text) => ({ id: path.split('/').pop(), exists: text != null, data: () => text != null ? JSON.parse(text) : undefined, metadata: { hasPendingWrites: false } });
const doc = path => ({
  async get() { return snap(path, (await call('get', path)).v); },
  async set(v) { await call('set', path, JSON.stringify(v)); },
  async delete() { await call('del', path); },
  onSnapshot(cb) { let last, on = true; (async () => { while (on) { try { const v = (await call('get', path)).v; if (v !== last) { last = v; cb(snap(path, v)); } } catch {} await wait(150); } })(); return () => { on = false; }; } });
const collection = path => ({ doc: id => doc(path + '/' + id), orderBy() { return this; }, limit() { return this; },
  async get() { const r = (await call('list', path)).v; return { docs: r.map(([k, v]) => snap(k, v)).sort((a, b) => (b.data().at || 0) - (a.data().at || 0)) }; },
  onSnapshot(cb) { let sent = new Map(), on = true, first = true; (async () => { while (on) { try { const now = new Map((await call('list', path)).v);
      const ch = [...now].filter(([k, v]) => sent.get(k) !== v).map(([k, v]) => ({ type: sent.has(k) ? 'modified' : 'added', doc: snap(k, v) })).concat([...sent.keys()].filter(k => !now.has(k)).map(k => ({ type: 'removed', doc: snap(k, null) })));
      sent = now; if (ch.length || first) { first = false; cb({ docChanges: () => ch }); } } catch {} await wait(150); } })(); return () => { on = false; }; } });
let aid = 0;
const assets = { async upload(b) { await wait(20); const id = WHO + 'a' + (++aid); return { id, url: '/_blob/' + id, sizeBytes: b.size }; } };
const nodb = () => !!localStorage.getItem('__nodb');
window.claude = { use: async n => n === 'db' ? (nodb() ? null : { doc, collection }) : n === 'user' ? { id: async () => 'u1' } : n === 'assets' ? assets : null };
"""

fails = []
def check(name, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name, "" if ok else f"got {got!r} want {want!r}")
    if not ok: fails.append(name)

def account_html(id):
    m = json.loads(DB.get(f"data/users/u1/{id}", "null"))
    if not m: return ""
    return "".join(json.loads(DB.get(f"data/users/u1/{id}/parts/html.{k}", '{"s":""}'))["s"] for k in range(m["chunks"].get("html", 0)))
def account_core(id):
    m = json.loads(DB[f"data/users/u1/{id}"])
    return json.loads("".join(json.loads(DB[f"data/users/u1/{id}/parts/core.{k}"])["s"] for k in range(m["chunks"].get("core", 0))))
def sermons(): return sorted(json.loads(v)["title"] for k, v in DB.items() if k.count("/") == 3 and not k.split("/")[3].startswith("_"))
def version_docs(id): return sorted((json.loads(v) for k, v in DB.items() if k.startswith(f"data/users/u1/{id}/versions/") and k.count("/") == 5), key=lambda d: d["at"])
def writes(who, id): return [w for w in LOG if w[0] == who and w[2].startswith(f"data/users/u1/{id}")]
UNPACK = """async docs => { const out = []; for (const m of docs) { const text = m.enc === 'gz' ? await new Response(new Blob([Uint8Array.from(atob(m.z), c => c.charCodeAt(0))]).stream().pipeThrough(new DecompressionStream('gzip'))).text() : m.z; out.push(JSON.parse(text)); } return out; }"""

SEED = """async recs => { const wav = () => { const n = 8000, b = new ArrayBuffer(44 + n), v = new DataView(b), w = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
    w(0, 'RIFF'); v.setUint32(4, 36 + n, true); w(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 8000, true); v.setUint32(28, 8000, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true); w(36, 'data'); v.setUint32(40, n, true); return new Blob([b], { type: 'audio/wav' }); };
  await new Promise(res => { const q = indexedDB.open('pulpit-binder', 2); q.onupgradeneeded = () => { q.result.createObjectStore('sermons', { keyPath: 'id' }); q.result.createObjectStore('kv', { keyPath: 'k' }); };
  q.onsuccess = () => { const tx = q.result.transaction('sermons', 'readwrite'); tx.objectStore('sermons').clear(); recs.forEach(r => tx.objectStore('sermons').put({ updatedAt: Date.now() - 7200000, manual: {}, ai: null, ...r, media: r.rec ? { link: '', preached: '', file: { name: 'sunday.wav', type: 'audio/wav', blob: wav(), duration: null } } : undefined })); tx.oncomplete = () => { q.result.close(); res(); }; }; }); }"""
LOCAL = """id => new Promise(res => { const q = indexedDB.open('pulpit-binder'); q.onsuccess = () => { const g = q.result.transaction('sermons').objectStore('sermons').get(id);
  g.onsuccess = () => { const r = g.result; res(r ? { duration: (r.media && r.media.file && r.media.file.duration) || 0, notes: (r.study && r.study.notes) || '', slides: (r.slides || []).length } : null); q.result.close(); }; }; })"""
LOCAL_VERSIONS = """() => new Promise(res => { const q = indexedDB.open('pulpit-binder'); q.onsuccess = () => { const g = q.result.transaction('kv').objectStore('kv').getAll();
  g.onsuccess = () => { res(g.result.filter(r => String(r.k).startsWith('ver-')).length); q.result.close(); }; }; })"""
async def open_sermon(page, id):
    await page.evaluate("id => { const s = document.querySelector('#library'); s.value = id; s.dispatchEvent(new Event('change')); }", id); await page.wait_for_timeout(700)
def rec(id, title, paras, **more):
    return {"id": id, "meta": {"title": title, "text": "", "when": "", "service": "", "place": "", "speaker": "", "wpm": 140, "series": ""}, "html": "".join(f"<p>{p}</p>" for p in paras), "deckVer": 0, "slides": [], **more}
ORIGINAL = ["Opening words of the generic sermon.", "A second paragraph that stays as it is.", "A closing paragraph for the generic sermon."]

async def until(page, fn, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if await fn(): return True
        await page.wait_for_timeout(100)
    return False
async def synced(page, timeout=30): return await until(page, lambda: page.evaluate("document.querySelector('#sync').dataset.state === 'synced'"), timeout)
async def saved(page):
    await until(page, lambda: page.evaluate("document.querySelector('#sync').dataset.state !== 'synced'"), 6)
    return await synced(page)
async def type_end(page, words):
    await page.click("#editor p"); await page.keyboard.press("Control+End"); await page.keyboard.type(words)
async def has(page, id, words, timeout=20):
    async def f(): return words in account_html(id)
    return await until(page, f, timeout)
async def text(page): return await page.evaluate("document.querySelector('#editor').textContent")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        errs = []
        async def route(r):
            u = r.request.url
            if u.endswith("/__db"):
                q = json.loads(r.request.post_data); op, path = q["op"], q["path"]
                if op == "get": v = DB.get(path)
                elif op == "list": n = path.count("/") + 1; v = [[k, DB[k]] for k in list(DB) if k.startswith(path + "/") and k.count("/") == n]
                else:
                    LOG.append((q["who"], op, path)); v = True
                    if op == "set": DB[path] = q["v"]
                    else: DB.pop(path, None)
                await r.fulfill(body=json.dumps({"v": v}), content_type="application/json")
            elif "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
            elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'></head><body>" + HTML + "</body></html>", content_type="text/html")
            else: await r.abort()
        async def machine(who, **kw):
            ctx = await b.new_context(viewport={"width": 1300, "height": 850}, **kw)
            await ctx.add_init_script("const WHO = %s;" % json.dumps(who) + INIT); await ctx.route("**/*", route)
            async def tab(hash="#edit"):
                pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(who + ": " + str(e)))
                if "--console" in sys.argv: pg.on("console", lambda m: print("   console", who, str(m)[:300]))
                await pg.goto("https://x.test/" + hash); return pg
            return tab
        tabA, tabB = await machine("A"), await machine("B")

        # machine A starts with the sermon and sends it to the account
        a = await tabA("#build")
        await a.evaluate("localStorage.setItem('pb-device-name', 'Office desktop')")
        await a.evaluate(SEED, [rec("one", "Generic sermon", ORIGINAL, rec=True, deckVer=1, slides=[{"title": "First slide", "body": ["A line"], "notes": ""}], study={"ref": "John 3:16", "vers": ["ESV"], "base": "", "questions": [], "notes": "", "ioa": {"obs": "", "int": "", "app": ""}})])
        await a.goto("https://x.test/#edit"); await a.reload(); await synced(a)
        check("the sermon reaches the account", sermons(), ["Generic sermon"])
        first_at = json.loads(DB["data/users/u1/one"])["updatedAt"]

        # 1. machine B opens it with the Study side tab showing; then machine A is opened again the same way
        bpg = await tabB("#build"); await bpg.evaluate("localStorage.setItem('pb-side', 'st'); localStorage.setItem('pb-device-name', 'Study laptop')")
        await bpg.goto("https://x.test/#edit"); await bpg.reload(); await synced(bpg)
        await until(bpg, lambda: bpg.evaluate("document.querySelector('#st-ref').value === 'John 3:16'"), 15); await bpg.wait_for_timeout(3000)
        check("1. machine B shows the sermon", "Opening words of the generic sermon." in await text(bpg), True)
        check("1. with the study passage loaded", await bpg.evaluate("document.querySelector('#st-ref').value"), "John 3:16")
        check("1. opening it on machine B writes nothing to the sermon", writes("B", "one"), [])
        await a.evaluate("localStorage.setItem('pb-side', 'st')"); await a.reload(); await synced(a); await a.wait_for_timeout(3000)
        n_a = len(writes("A", "one"))
        check("1. the recording's length was read on machine A", (await a.evaluate(LOCAL, "one"))["duration"] > 0, True)
        await a.reload(); await synced(a); await a.wait_for_timeout(2500)
        check("1. opening it again on machine A writes nothing either", len(writes("A", "one")), n_a)
        check("1. the account's copy keeps its time", json.loads(DB["data/users/u1/one"])["updatedAt"], first_at)
        check("1. no version was made", len(version_docs("one")), 0)
        check("1. and there is still one sermon", sermons(), ["Generic sermon"])

        # 2. machine B is closed; A changes the sermon; B starts again from its older copy
        await bpg.close()
        await type_end(a, " Edited on A."); await saved(a); await a.evaluate("document.activeElement.blur()")
        check("2. machine A's change reaches the account", await has(a, "one", "Edited on A."), True)
        vs = version_docs("one")
        check("2. the wording before A's new sitting is kept as a version", [v["kind"] for v in vs], ["auto"])
        packs = await a.evaluate(UNPACK, vs)
        check("2. it holds the earlier words only", "Opening words" in packs[0]["html"] and "Edited on A." not in packs[0]["html"], True)
        check("2. and the deck, once", [vs[0]["hasDeck"], len(packs[0]["deck"]["slides"])], [True, 1])
        n_b = len(writes("B", "one"))
        bpg = await tabB(); await synced(bpg)
        ok = await until(bpg, lambda: bpg.evaluate("document.querySelector('#editor').textContent.includes('Edited on A.')"), 15)
        check("2. machine B takes the account's copy over its older one", ok, True)
        await bpg.wait_for_timeout(2500)
        check("2. and writes nothing", len(writes("B", "one")), n_b)
        check("2. still one sermon", sermons(), ["Generic sermon"])

        # 3. opening made no version; B's first change keeps A's wording; a quick reply from A keeps nothing more
        check("3. opening on machine B made no version", len(version_docs("one")), 1)
        await type_end(bpg, " Edited on B."); await saved(bpg); await bpg.evaluate("document.activeElement.blur()")
        vs = version_docs("one"); packs = await a.evaluate(UNPACK, vs)
        check("3. B's change keeps A's wording as a second version", len(vs) == 2 and "Edited on A." in packs[1]["html"] and "Edited on B." not in packs[1]["html"], True)
        check("3. named for the machine that wrote it", vs[-1]["deviceName"], "Office desktop")
        check("3. the unchanged deck is borrowed, not stored again", [vs[-1]["hasDeck"], vs[-1]["deckFrom"]], [False, vs[0]["id"]])
        ok = await until(a, lambda: a.evaluate("document.querySelector('#editor').textContent.includes('Edited on B.')"), 20)
        check("3. machine A follows B's change", ok, True)
        await type_end(a, " A again."); await saved(a); await a.evaluate("document.activeElement.blur()")
        check("3. a quick reply makes no further version", len(version_docs("one")), 2)
        ok = await until(bpg, lambda: bpg.evaluate("document.querySelector('#editor').textContent.includes('A again.')"), 20)
        check("3. machine B follows", ok, True)

        # 4. apart: A changes the manuscript, B the study notes; both are kept without choosing
        await a.evaluate("window.__fail = true")
        await type_end(a, " Manuscript line from A."); await until(a, lambda: a.evaluate("document.querySelector('#sync').dataset.state === 'error'"))
        await bpg.fill("#st-notes textarea[aria-label='Notes']", "Study note from B."); await saved(bpg)
        check("4. B's note reaches the account", account_core("one")["study"]["notes"], "Study note from B.")
        await a.evaluate("document.activeElement.blur(); window.__fail = false; dispatchEvent(new Event('online'))"); await synced(a)
        check("4. the account has A's manuscript line", await has(a, "one", "Manuscript line from A."), True)
        check("4. and B's study note", account_core("one")["study"]["notes"], "Study note from B.")
        check("4. machine A has the note too", (await a.evaluate(LOCAL, "one"))["notes"], "Study note from B.")
        check("4. nothing had to be set aside", [v["kind"] for v in version_docs("one")].count("conflict"), 0)
        ok = await until(bpg, lambda: bpg.evaluate("document.querySelector('#editor').textContent.includes('Manuscript line from A.')"), 20)
        check("4. machine B follows", ok, True)

        # 5. apart: both change the manuscript
        await bpg.evaluate("window.__fail = true")
        await type_end(bpg, " Clash line from B."); await until(bpg, lambda: bpg.evaluate("document.querySelector('#sync').dataset.state === 'error'"))
        await type_end(a, " Clash line from A."); await saved(a); await a.evaluate("document.activeElement.blur()")
        check("5. A's line reaches the account", await has(a, "one", "Clash line from A."), True)
        await bpg.evaluate("document.activeElement.blur(); window.__fail = false; dispatchEvent(new Event('online'))"); await synced(bpg); await bpg.wait_for_timeout(600)
        await bpg.screenshot(path=str(OUT / "versions-conflict-toast.png"))
        check("5. still one sermon", sermons(), ["Generic sermon"])
        check("5. the sermon has B's line", "Clash line from B." in account_html("one") and "Clash line from A." not in account_html("one"), True)
        vs = version_docs("one"); kept = [v for v in vs if v["kind"] == "conflict"]; packs = await a.evaluate(UNPACK, kept)
        check("5. A's wording is kept as a version of it", len(kept) == 1 and "Clash line from A." in packs[0]["html"] and "Clash line from B." not in packs[0]["html"], True)
        check("5. the notice says where it went", "saved under Versions" in await bpg.evaluate("document.querySelector('#toast').textContent"), True)

        # 6. the panel on machine B
        await bpg.wait_for_timeout(2500)
        await bpg.click("#btn-sermon"); await bpg.click("#btn-versions")
        await until(bpg, lambda: bpg.evaluate("document.querySelectorAll('#ver-list .ver-row').length > 1"))
        n_rows = await bpg.evaluate("document.querySelectorAll('#ver-list .ver-row').length")
        check("6. the list shows now and every version", n_rows, 1 + len(version_docs("one")))
        await bpg.screenshot(path=str(OUT / "versions-light.png"))
        await bpg.click("#ver-list .ver-row:has-text('Changed on Office desktop')"); await bpg.wait_for_timeout(400)
        check("6. a version can be read", "Clash line from A." in await bpg.evaluate("document.querySelector('#ver-doc').textContent"), True)
        await bpg.check("#ver-diff"); await bpg.wait_for_timeout(400)
        diff = await bpg.evaluate("[[...document.querySelectorAll('#ver-doc p:not(.ver-key) ins')].map(x => x.textContent).join(''), [...document.querySelectorAll('#ver-doc p:not(.ver-key) del')].map(x => x.textContent).join('')]")
        check("6. the comparison marks what was added and removed since", ["B." in diff[0], "A." in diff[1]], [True, True])
        await bpg.screenshot(path=str(OUT / "versions-diff.png"))
        await bpg.click("#ver-rename"); await bpg.fill("#ver-name-in", "The other wording"); await bpg.click("#ver-name-save"); await bpg.wait_for_timeout(700)
        check("6. a version can be named", [(v["kind"], v["label"]) for v in version_docs("one") if v["label"]], [("named", "The other wording")])
        await bpg.evaluate("document.documentElement.dataset.theme = 'dark'"); await bpg.wait_for_timeout(200); await bpg.screenshot(path=str(OUT / "versions-dark.png"))
        await bpg.set_viewport_size({"width": 390, "height": 800}); await bpg.wait_for_timeout(300); await bpg.screenshot(path=str(OUT / "versions-phone.png"))
        check("6. nothing runs off a phone screen", await bpg.evaluate("document.documentElement.scrollWidth <= 390 && [...document.querySelectorAll('#ver-modal .modal-card *')].every(e => e.getBoundingClientRect().right <= 391)"), True)
        await bpg.set_viewport_size({"width": 1300, "height": 850}); await bpg.evaluate("document.documentElement.dataset.theme = 'light'")
        # restore the very first version
        before = len(version_docs("one"))
        await bpg.evaluate("document.querySelectorAll('#ver-list .ver-row')[document.querySelectorAll('#ver-list .ver-row').length - 1].click()"); await bpg.wait_for_timeout(400)
        await bpg.click("#ver-restore"); await until(bpg, lambda: bpg.evaluate("document.querySelector('#ver-modal').hidden"))
        check("6. restoring brings the first wording back", (await text(bpg)).strip().endswith("A closing paragraph for the generic sermon."), True)
        await saved(bpg)
        check("6. and it reaches the account", "Edited on A." not in account_html("one") and "Opening words" in account_html("one"), True)
        vs = version_docs("one"); packs = await a.evaluate(UNPACK, [v for v in vs if v["kind"] == "before"])
        check("6. what was replaced is kept first", len(vs) == before + 1 and len(packs) == 1 and "Clash line from B." in packs[0]["html"], True)
        check("6. the slide is still there", (await bpg.evaluate(LOCAL, "one"))["slides"], 1)
        ok = await until(a, lambda: a.evaluate("!document.querySelector('#editor').textContent.includes('Edited on A.')"), 20)
        check("6. machine A follows the restore", ok, True)
        # open a version as a new sermon
        await bpg.click("#btn-sermon"); await bpg.click("#btn-versions"); await until(bpg, lambda: bpg.evaluate("document.querySelectorAll('#ver-list .ver-row').length > 1"))
        await bpg.click("#ver-list .ver-row:has-text('The other wording')"); await bpg.wait_for_timeout(300); await bpg.click("#ver-copy")
        await until(bpg, lambda: bpg.evaluate("document.querySelector('#ver-modal').hidden")); await saved(bpg)
        check("6. a version can be opened as a new sermon, when that is wanted", len(sermons()), 2)
        # deleting that new sermon takes its versions; the first sermon's stay
        tmpl = [v for v in version_docs("one") if v["kind"] == "auto" and not v["hasDeck"]][0]
        other = [k.split("/")[3] for k in DB if k.count("/") == 3 and k.split("/")[3] != "one" and not k.split("/")[3].startswith("_")][0]
        DB[f"data/users/u1/{other}/versions/x1"] = json.dumps(dict(tmpl, id="x1"))
        await bpg.click("#btn-sermon"); await bpg.click("#btn-del"); await bpg.click("#del-go"); await bpg.click("#del-go"); await bpg.wait_for_timeout(1500)
        check("6. deleting a sermon removes its versions", [k for k in DB if k.startswith(f"data/users/u1/{other}")], [])
        check("6. and leaves the other sermon's", len(version_docs("one")) > 0, True)
        await open_sermon(bpg, "one")
        # delete one, with a second press
        await bpg.click("#btn-sermon"); await bpg.click("#btn-versions"); await until(bpg, lambda: bpg.evaluate("document.querySelectorAll('#ver-list .ver-row').length > 1"))
        before = len(version_docs("one"))
        await bpg.click("#ver-list .ver-row:has-text('Before a restore')"); await bpg.wait_for_timeout(300); await bpg.click("#ver-del")
        check("6. deleting asks for a second press", len(version_docs("one")), before)
        await bpg.click("#ver-del"); await bpg.wait_for_timeout(700)
        check("6. then removes that version", len(version_docs("one")), before - 1)
        await bpg.click("#ver-close")
        # thinning: forty more, an hour apart, going back from two days ago
        for i in range(40):
            d = dict(tmpl, id=f"old{i:02d}", at=int(time.time() * 1000) - 2 * 86400000 - i * 3600000); DB[f"data/users/u1/one/versions/{d['id']}"] = json.dumps(d)
        await bpg.click("#btn-sermon"); await bpg.click("#btn-versions")   # a long list is thinned when the panel opens
        async def thinned(): return len([v for v in version_docs("one") if v["id"].startswith("old")]) <= 3
        await until(bpg, thinned, 25); await bpg.wait_for_timeout(500)
        vs = version_docs("one"); old = [v for v in vs if v["id"].startswith("old")]
        check("6. old versions thin to one a day", len(old), len({v["at"] // 86400000 for v in old}))
        check("6. a named version and the one holding the deck stay", [any(v["label"] == "The other wording" for v in vs), any(v["hasDeck"] for v in vs)], [True, True])
        await bpg.click("#ver-close")

        # 7. a machine with no account
        tabC = await machine("C"); c = await tabC("#build"); await c.evaluate("localStorage.setItem('__nodb', '1')")
        await c.evaluate(SEED, [rec("solo", "Solo sermon", ORIGINAL)]); await c.goto("https://x.test/#edit"); await c.reload(); await c.wait_for_timeout(1200)
        check("7. with no account the sermon is saved on the device", await c.evaluate("document.querySelector('#sync').dataset.state"), "off")
        await type_end(c, " Written with no account."); await c.wait_for_timeout(1500)
        await c.click("#btn-sermon"); await c.click("#btn-versions"); await until(c, lambda: c.evaluate("document.querySelectorAll('#ver-list .ver-row').length > 1"), 8)
        check("7. the earlier wording is kept in the browser", await c.evaluate("document.querySelectorAll('#ver-list .ver-row').length"), 2)
        await c.click("#ver-list .ver-row:has-text('Saved while writing')"); await c.wait_for_timeout(400)
        check("7. and can be read", "Written with no account." not in await c.evaluate("document.querySelector('#ver-doc').textContent") and "Opening words" in await c.evaluate("document.querySelector('#ver-doc').textContent"), True)
        await c.screenshot(path=str(OUT / "versions-local.png")); await c.click("#ver-close")
        await c.evaluate("localStorage.removeItem('__nodb')"); await c.reload(); await synced(c)
        async def up(): return len(version_docs("solo")) == 1
        ok = await until(c, up, 15)
        check("7. once the account is reachable the version goes up", ok, True)
        check("7. and leaves the browser", await c.evaluate(LOCAL_VERSIONS), 0)

        print("errors", errs); check("no page errors", errs, [])
        await b.close()
    print("FAILED: " + ", ".join(fails) if fails else "all passed")
    sys.exit(1 if fails else 0)
asyncio.run(main())
