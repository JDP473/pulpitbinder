"""Export all sermons, then bring the file into sermon.freely.church.
1. On a page set up like Claude's (a mock account in localStorage, files served at /_blob/<id>), the binder holds a
   sermon only in the account (with a slide picture in the account's files), one only on this device (with a slide
   picture and a recording kept in the browser), Settings, and a planned sermon. Export all sermons saves one .zip.
2. The real hosted server (saas/): a new account chooses that .zip under Import sermons. Both sermons, their pictures,
   the recording, Settings, and the plan arrive in that account; choosing the file again changes nothing.
Screenshots: tests/out/backup_*."""
import asyncio, base64, io, json, os, pathlib, socket, sqlite3, subprocess, sys, tempfile, time, urllib.request, zipfile
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
HTML = (ROOT / "pulpit-binder.html").read_text()
JSZIP = (ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read_text()
ART = (ROOT / "tests" / "fixtures" / "art.png").read_bytes()

fails = []
def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name, "" if ok else f"got {got!r} want {want!r}")
    if not ok: fails.append(name)

NOW = int(time.time() * 1000)
CLOUD_META = {"id": "c1", "updatedAt": NOW - 86400000, "device": "other", "tab": "other", "title": "Walking in the Light", "when": "2026-11-01T10:00",
              "meta": {"title": "Walking in the Light", "text": "1 John 1:5-7", "when": "2026-11-01T10:00", "service": "Sunday Morning", "place": "", "speaker": "", "wpm": 140, "series": "Light", "more": []},
              "pptxName": "light.pptx", "deckVer": 5, "slideCount": 1, "chunks": {"core": 1, "html": 1, "preached": 1, "s0": 1}, "hashes": {}, "fileLocal": False}
SEED = {
    "data/users/u1/c1": json.dumps(CLOUD_META),
    "data/users/u1/c1/parts/core.0": json.dumps({"s": json.dumps({"manual": {}, "ai": None, "suggestions": [], "dismissed": [], "study": {"notes": "Light and fellowship"}, "mat": None, "media": {"link": "", "file": None}})}),
    "data/users/u1/c1/parts/html.0": json.dumps({"s": "<p>God is light, and in him is no darkness at all. We walk in the light together.</p>"}),
    "data/users/u1/c1/parts/preached.0": json.dumps({"s": ""}),
    "data/users/u1/c1/parts/s0.0": json.dumps({"s": json.dumps({"title": "God is light", "body": ["1 John 1:5"], "notes": "", "bg": {"asset": "seed1"}})}),
    "data/users/u1/_prefs": json.dumps({"speaker": "Brother Tester", "defVer": "ESV", "updatedAt": NOW, "live": {"code": "bridge-creek", "secret": "0123456789abcdef0123"}}),
    "data/users/u1/_plan": json.dumps({"items": {"p1": {"id": "p1", "u": NOW, "date": "2027-01-03", "service": "Sunday Morning", "title": "A New Year's Walk", "text": "Psalm 1", "series": "", "note": ""}}, "updatedAt": NOW}),
}

INIT = """
const wait = ms => new Promise(r => setTimeout(r, ms));
if (!localStorage.getItem('__db')) localStorage.setItem('__db', JSON.stringify(%s));
const all = () => JSON.parse(localStorage.getItem('__db') || '{}');
const put = (k, v) => { const d = all(); if (v === undefined) delete d[k]; else d[k] = v; localStorage.setItem('__db', JSON.stringify(d)); };
const subs = new Set();
const notify = () => setTimeout(() => subs.forEach(f => f()), 0);
const snap = path => { const d = all(); return { id: path.split('/').pop(), exists: path in d, data: () => path in d ? JSON.parse(d[path]) : undefined, metadata: { hasPendingWrites: false } }; };
const doc = path => ({
  async get() { await wait(10); return snap(path); },
  async set(v) { await wait(10); put(path, JSON.stringify(v)); notify(); },
  async delete() { await wait(10); put(path); notify(); },
  onSnapshot(cb) { let last = null; const f = () => { const v = all()[path] || null; if (v !== last) { last = v; cb(snap(path)); } }; subs.add(f); setTimeout(f, 0); return () => subs.delete(f); } });
const collection = path => ({ doc: id => doc(path + '/' + id), orderBy() { return this; }, limit() { return this; },
  async get() { const n = path.split('/').length + 1, d = all(); return { docs: Object.keys(d).filter(k => k.startsWith(path + '/') && k.split('/').length === n).map(snap) }; },
  onSnapshot(cb) { let sent = new Map(); const f = () => { const n = path.split('/').length + 1, d = all();
    const now = Object.keys(d).filter(k => k.startsWith(path + '/') && k.split('/').length === n);
    const ch = now.filter(k => sent.get(k) !== d[k]).map(k => ({ type: sent.has(k) ? 'modified' : 'added', doc: snap(k) }));
    sent = new Map(now.map(k => [k, d[k]])); if (ch.length || !f.done) { f.done = true; cb({ docChanges: () => ch }); } }; subs.add(f); setTimeout(f, 30); return () => subs.delete(f); } });
let aid = 0;
const assets = { async upload(b) { await wait(10); const id = 'up' + (++aid); return { id, url: '/_blob/' + id }; } };
const downloads = { async save({ filename, data }) { const b = data instanceof Blob ? data : new Blob([data]); const u8 = new Uint8Array(await b.arrayBuffer()); let s = ''; for (let i = 0; i < u8.length; i += 32768) s += String.fromCharCode(...u8.subarray(i, i + 32768)); window.__saved = { filename, b64: btoa(s) }; return { ok: true }; } };
window.claude = { use: async n => n === 'db' ? { doc, collection } : n === 'user' ? { id: async () => 'u1' } : n === 'assets' ? assets : n === 'downloads' ? downloads : null };
""" % json.dumps(SEED)

# a sermon only on this device, with a picture and a recording kept in the browser
SEED_LOCAL = """async png => { const bytes = Uint8Array.from(atob(png), c => c.charCodeAt(0));
  const rec = { id: 'l1', updatedAt: Date.now(), example: false, deckVer: 3, manual: {}, ai: null, suggestions: [], dismissed: [], pptxName: 'local.pptx',
    meta: { title: "Psalm 23: The Lord's Table", text: 'Psalm 23', when: '2026-12-06T10:00', service: 'Sunday Morning', place: '', speaker: '', wpm: 140, series: '', more: [] },
    html: '<p>The Lord is my shepherd. He prepares a table before me.</p>', transcript: '',
    slides: [{ title: 'A table prepared', body: [], notes: '', bg: new Blob([bytes], { type: 'image/png' }) }],
    media: { link: '', preached: '', file: { name: 'psalm23.mp3', type: 'audio/mpeg', duration: 3, added: Date.now(), blob: new Blob([new Uint8Array(4096).fill(7)], { type: 'audio/mpeg' }) } } };
  await new Promise(res => { const q = indexedDB.open('pulpit-binder', 2); q.onupgradeneeded = () => { q.result.createObjectStore('sermons', { keyPath: 'id' }); q.result.createObjectStore('kv', { keyPath: 'k' }); };
    q.onsuccess = () => { const tx = q.result.transaction('sermons', 'readwrite'); tx.objectStore('sermons').put(rec); tx.oncomplete = () => { q.result.close(); res(); }; }; }); }"""

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

async def until(page, js, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if await page.evaluate(js): return True
        await page.wait_for_timeout(150)
    return False

async def export_phase(b):
    async def route(r):
        u = r.request.url
        if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
        elif u.startswith("https://x.test/_blob/"): await r.fulfill(body=ART, content_type="image/png")
        elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", content_type="text/html")
        else: await r.abort()
    ctx = await b.new_context(viewport={"width": 1400, "height": 900}); await ctx.add_init_script(INIT)
    pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.route("**/*", route)
    await pg.goto("https://x.test/"); await pg.wait_for_timeout(300)
    await pg.evaluate(SEED_LOCAL, base64.b64encode(ART).decode())
    await pg.reload(); await pg.wait_for_timeout(2500)
    await pg.click("#btn-acct"); await pg.wait_for_timeout(200)
    check("export: in the account menu", await pg.is_visible("#btn-export-all"))
    await pg.click("#btn-export-all"); await pg.wait_for_timeout(200)
    await pg.screenshot(path=str(OUT / "backup_export_1400_light.png"))
    check("export: says where to take it", "sermon.freely.church" in await pg.text_content("#exp-where"))
    await pg.click("#exp-go")
    check("export: finishes", await until(pg, "!document.querySelector('#exp-done').hidden", 30))
    await pg.screenshot(path=str(OUT / "backup_exported_1400_light.png"))
    print("  ", (await pg.text_content("#exp-done")).strip()[:200])
    saved = await pg.evaluate("window.__saved")
    check("export: a file was saved", bool(saved))
    data = base64.b64decode(saved["b64"]); (OUT / "backup.zip").write_bytes(data)
    check("export: file name", saved["filename"].startswith("pulpit-binder-backup-") and saved["filename"].endswith(".zip"))
    z = zipfile.ZipFile(io.BytesIO(data)); names = z.namelist()
    bk = json.loads(z.read("pulpit-binder-backup.json"))
    check("export: both sermons", sorted(s["id"] for s in bk["sermons"]), ["c1", "l1"])
    check("export: readable manuscripts", sorted(n for n in names if n.startswith("Sermons/") and n.endswith(".md")), ["Sermons/2026-11-01 Walking in the Light.md", "Sermons/2026-12-06 Psalm 23 The Lord's Table.md"])
    check("export: manuscript text in Markdown", "God is light" in z.read("Sermons/2026-11-01 Walking in the Light.md").decode())
    c1 = next(s for s in bk["sermons"] if s["id"] == "c1"); l1 = next(s for s in bk["sermons"] if s["id"] == "l1")
    check("export: the account's picture is in the file", z.read(c1["slides"][0]["bg"]["pbFile"]) == ART)
    check("export: this device's picture is in the file", z.read(l1["slides"][0]["bg"]["pbFile"]) == ART)
    check("export: the recording is in the file", len(z.read(l1["media"]["file"]["blob"]["pbFile"])), 4096)
    check("export: the study came along", c1.get("study"), {"notes": "Light and fellowship"})
    check("export: settings", bk["settings"].get("speaker"), "Brother Tester")
    check("export: the Pulpit Live key stays behind", "live" in bk["settings"], False)
    check("export: the plan", bk["plan"]["p1"]["title"], "A New Year's Walk")
    check("export: no page errors", errs, [])
    # dark, and a phone
    for w, scheme in [(1400, "dark"), (390, "light")]:
        c2 = await b.new_context(viewport={"width": w, "height": 900 if w > 600 else 844}, color_scheme=scheme); await c2.add_init_script(INIT)
        p2 = await c2.new_page(); await p2.route("**/*", route); await p2.goto("https://x.test/"); await p2.wait_for_timeout(1500)
        await p2.evaluate("document.querySelector('#btn-export-all').click()"); await p2.wait_for_timeout(300)
        await p2.screenshot(path=str(OUT / f"backup_export_{w}_{scheme}.png"))
        print(f"   {w} {scheme}: scrollW", await p2.evaluate("[document.documentElement.scrollWidth, innerWidth]"))
        await c2.close()
    await ctx.close()
    return OUT / "backup.zip"

async def hosted_phase(b, zpath):
    data = tempfile.mkdtemp(prefix="pb-backup-")
    port = free_port(); base = f"http://127.0.0.1:{port}"
    env = {**os.environ, "PORT": str(port), "DATA_DIR": data, "APP_URL": base, "PLATFORM_OWNER_EMAIL": "owner@example.com", "SMTP_HOST": "", "STRIPE_SECRET_KEY": "", "ANTHROPIC_API_KEY": ""}
    srv = subprocess.Popen(["node", "server/index.js"], cwd=ROOT / "saas", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for _ in range(100):
        try: urllib.request.urlopen(base + "/api/health"); break
        except Exception: time.sleep(0.1)
    try:
        async def route(r):
            u = r.request.url
            if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
            elif u.startswith(base): await r.continue_()
            else: await r.abort()
        ctx = await b.new_context(viewport={"width": 1400, "height": 900}); pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e))); await pg.route("**/*", route)
        await pg.goto(base + "/register"); await pg.wait_for_selector("form")
        await pg.fill("input[name=name]", "Pat Preacher"); await pg.fill("input[name=email]", "pat@example.com"); await pg.fill("input[name=password]", "correct horse battery")
        await pg.click("button[type=submit]"); await pg.wait_for_url(base + "/app"); await pg.wait_for_timeout(2500)
        uid = await pg.evaluate("window.__PB__.id")
        db = lambda: sqlite3.connect(os.path.join(data, "pulpit.db"))
        await pg.click("#btn-acct"); await pg.wait_for_timeout(200)
        await pg.click("#btn-import"); await pg.wait_for_timeout(200)
        await pg.set_input_files("#imp-in-files", str(zpath))
        check("hosted: restore finishes", await until(pg, "!document.querySelector('#imp-done').hidden", 60))
        summary = (await pg.text_content("#imp-done")).strip()
        print("  ", summary[:300])
        check("hosted: says two were restored", "2 sermons restored from the backup" in summary)
        await pg.screenshot(path=str(OUT / "backup_restored_1400_light.png"))
        check("hosted: synced", await until(pg, "document.querySelector('#sync').dataset.state === 'synced'", 60))
        def sermon(id):
            r = db().execute("SELECT data FROM docs WHERE user_id = ? AND path = ? AND data IS NOT NULL", (uid, f"data/users/{uid}/{id}")).fetchone()
            return json.loads(r[0]) if r else None
        def part(id, name):
            m = sermon(id); n = (m or {}).get("chunks", {}).get(name, 0)
            return "".join(json.loads(db().execute("SELECT data FROM docs WHERE user_id = ? AND path = ?", (uid, f"data/users/{uid}/{id}/parts/{name}.{k}")).fetchone()[0])["s"] for k in range(n))
        def asset_bytes(aid):
            r = db().execute("SELECT id FROM assets WHERE user_id = ? AND id = ?", (uid, aid)).fetchone()
            return pathlib.Path(data, "assets", uid, aid).read_bytes() if r else None
        check("hosted: account has the account-only sermon", (sermon("c1") or {}).get("title"), "Walking in the Light")
        check("hosted: account has the device-only sermon", (sermon("l1") or {}).get("title"), "Psalm 23: The Lord's Table")
        check("hosted: manuscript", "in him is no darkness" in part("c1", "html"))
        s0 = json.loads(part("c1", "s0") or "{}"); s1 = json.loads(part("l1", "s0") or "{}")
        check("hosted: the account's picture is in this account's files", asset_bytes((s0.get("bg") or {}).get("asset", "")) == ART)
        check("hosted: the device's picture is in this account's files", asset_bytes((s1.get("bg") or {}).get("asset", "")) == ART)
        core = json.loads(part("l1", "core") or "{}")
        rec_id = (((core.get("media") or {}).get("file") or {}).get("blob") or {}).get("asset", "")
        check("hosted: the recording is in this account's files", len(asset_bytes(rec_id) or b""), 4096)
        check("hosted: study", json.loads(part("c1", "core") or "{}").get("study"), {"notes": "Light and fellowship"})
        prefs = db().execute("SELECT data FROM docs WHERE user_id = ? AND path = ?", (uid, f"data/users/{uid}/_prefs")).fetchone()
        check("hosted: settings", json.loads(prefs[0]).get("speaker") if prefs else None, "Brother Tester")
        check("hosted: plan on this device", await until(pg, "JSON.parse(localStorage.getItem('pb-plan') || '{}').p1?.title === \"A New Year's Walk\"", 5))
        plan = None
        for _ in range(40):
            plan = db().execute("SELECT data FROM docs WHERE user_id = ? AND path = ?", (uid, f"data/users/{uid}/_plan")).fetchone()
            if plan and "New Year" in plan[0]: break
            await pg.wait_for_timeout(250)
        check("hosted: plan in the account", bool(plan and "New Year" in plan[0]))
        await pg.click("#imp-ok"); await pg.wait_for_timeout(200)
        await pg.click("#sc-title"); await pg.wait_for_timeout(300)
        check("hosted: both in the sermon list", await pg.evaluate("['Walking in the Light', \"Psalm 23: The Lord's Table\"].every(t => [...document.querySelectorAll('#sp-modal .sp-item')].some(e => e.textContent.includes(t)))"))
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)
        # the same file again changes nothing
        before = db().execute("SELECT MAX(seq) FROM docs WHERE user_id = ? AND path NOT LIKE '%/_prefs' AND path NOT LIKE '%/_plan'", (uid,)).fetchone()[0]
        await pg.click("#btn-acct"); await pg.click("#btn-import"); await pg.wait_for_timeout(200)
        await pg.set_input_files("#imp-in-files", str(zpath))
        await until(pg, "!document.querySelector('#imp-done').hidden && !document.querySelector('#imp-done').textContent.includes('restored from the backup') || document.querySelector('#imp-done').textContent.includes('already here')", 30)
        check("hosted: a second time, all already here", "Every sermon in the backup is already here" in await pg.text_content("#imp-done"))
        await pg.wait_for_timeout(2000)
        after = db().execute("SELECT MAX(seq) FROM docs WHERE user_id = ? AND path NOT LIKE '%/_prefs' AND path NOT LIKE '%/_plan'", (uid,)).fetchone()[0]
        check("hosted: nothing written the second time", after, before)
        # dark and a phone, for the summary
        for w, scheme in [(1400, "dark"), (390, "light")]:
            await pg.set_viewport_size({"width": w, "height": 900 if w > 600 else 844}); await pg.emulate_media(color_scheme=scheme); await pg.wait_for_timeout(300)
            await pg.screenshot(path=str(OUT / f"backup_again_{w}_{scheme}.png"))
        check("hosted: no page errors", errs, [])
        await ctx.close()
    finally:
        srv.terminate()

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        z = await export_phase(b)
        await hosted_phase(b, z)
        await b.close()
    print("FAILED:" if fails else "ALL PASSED", fails if fails else "")
    sys.exit(1 if fails else 0)

asyncio.run(main())
