"""The live view draws a passage slide in context itself and scrolls from one slide's verses to the next.
The viewer page comes out of live/worker.js and runs here against a pretend relay."""
import asyncio, pathlib, json, subprocess, tempfile, base64
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { openPicker, liveDyn, liveSig }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as td:
  (pathlib.Path(td) / "w.mjs").write_text(open(ROOT / "live" / "worker.js").read() + "\nexport { VIEWER };\n")
  VIEWER = subprocess.run(["node", "-e", f"import({json.dumps(str(pathlib.Path(td) / 'w.mjs'))}).then(m => process.stdout.write(m.VIEWER))"], capture_output=True, text=True, check=True).stdout
assert "\\" not in VIEWER and "${" not in VIEWER and 'id="dy"' in VIEWER
PICK = """(() => { const lines = ['The first line of a sample passage for the test.', 'A second line follows it, a little longer than the first one was.', 'The third line is short.', 'Here the fourth line carries the thought a step further along.', 'A fifth line comes next in order.', 'The sixth line turns toward the close of the sample.', 'Seventh, a line that is nearly the last of them.', 'And the eighth line ends the sample passage.'];
  const t = lines.map((l, i) => `{{${i + 1}}} ${l} `).join('').trim(), d = { id: 'tctx', ref: 'Sample 1:1-8', ver: 'ESV', texts: { ESV: { t, s: 'typed' } } };
  openPicker({ kind: 'scripture', d, ref: d.ref, ver: d.ver, tokens: t, text: t.replace(/\\{\\{\\d+\\}\\}\\s*/g, ''), target: document.querySelector('#editor p') }); })()"""
STATE = """(() => { const box = document.querySelector('#dy .sl'), col = box && box.querySelector('.col'); if (!col || document.querySelector('#dy').hidden) return null;
  const a = box.getBoundingClientRect(), on = [...col.querySelectorAll('.cu.on')], top = on[0].getBoundingClientRect().top, bot = on[on.length - 1].getBoundingClientRect().bottom;
  return { keys: on.map(e => e.dataset.k).join(','), off: Math.round(((top + bot) / 2 - (a.top + a.height / 2)) / a.height * 1000) / 1000, anim: col.classList.contains('anim'), w: Math.round(a.width), h: Math.round(a.height),
    dim: +getComputedStyle(col.querySelector('.cu:not(.on)')).opacity, img: !document.querySelector('#im').hidden }; })()"""
JPEG = base64.b64decode("/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=")
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    # the app: what it sends for a context slide
    ctx = await b.new_context(viewport={"width": 1400, "height": 850}); await ctx.add_init_script("window.claude = { use: async n => null };")
    page = await ctx.new_page()
    async def route(r):
      if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
      else: await r.abort()
    await page.route("**/*", route)
    await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200); await page.click("#sub-edit")
    await page.evaluate(PICK); await page.wait_for_timeout(300)
    await page.evaluate("[...document.querySelectorAll('.mk-kind')].find(b => /Passage/.test(b.textContent)).click()"); await page.wait_for_timeout(300)
    await page.select_option("#mk-f-look", "context"); await page.click("#mk-add"); await page.wait_for_timeout(500)
    sent = await page.evaluate("S.slides.map((s, i) => liveDyn(i))")
    dyn = [d for d in sent if d]
    check(f"app sends words and colors for the {len(dyn)} context slides only", len(dyn) == 4 and sum(1 for d in sent if not d) >= 1 and all(d["kind"] == "ctx" and d["f"] and d["bg"] and d["family"] for d in dyn) and len(json.dumps(dyn[1])) < 90000)
    await ctx.close()
    # a slide with something in it that must never run or load
    evil = json.loads(json.dumps(dyn[2])); evil["f"][0]["h"] += '<img src="https://evil.test/x.png" onerror="window.__x=1"><script>window.__x=2</script><b onclick="window.__x=3" style="color:red">bold</b>'; evil["bg"] = "url(https://evil.test/bg.png)"
    data = { 1: dyn[0], 2: dyn[1], 3: evil }; state = { "live": True, "title": "T", "cur": 0, "count": 5, "hashes": ["a", "b", "c", "d", "e"], "dyn": [1, 2, 3], "ver": 1 }
    for w, h in [(1280, 720), (390, 700)]:
      tag = f"{w}x{h}"; state.update(cur=0, ver=state["ver"] + 1); asked = []
      ctx = await b.new_context(viewport={"width": w, "height": h}); page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def vr(r):
        u = r.request.url; asked.append(u)
        if u.endswith("/v/abcdefgh"): await r.fulfill(body=VIEWER, content_type="text/html")
        elif "/state" in u: await r.fulfill(body=json.dumps(state), content_type="application/json")
        elif "/data/" in u:
          i = int(u.split("/data/")[1].split("?")[0])
          await (r.fulfill(body=json.dumps(data[i]), content_type="application/json") if i in data else r.fulfill(status=404, body="no"))
        elif "/img/" in u: await r.fulfill(body=JPEG, content_type="image/jpeg")
        else: await r.abort()
      await page.route("**/*", vr)
      async def show(i, wait):
        state.update(cur=i, ver=state["ver"] + 1)
        for _ in range(60):
          await page.wait_for_timeout(50)
          if await page.evaluate("last && last.cur") == i: break
        await page.wait_for_timeout(wait)
      await page.goto("https://live.test/v/abcdefgh"); await page.wait_for_timeout(2200)
      st = await page.evaluate(STATE)
      check(f"{tag} a plain slide shows as its picture", st is None and not await page.evaluate("document.querySelector('#im').hidden"))
      await show(1, 600); st = await page.evaluate(STATE)
      check(f"{tag} a context slide is drawn, verses centered, filling the screen {st}", st and st["keys"] == "1:1,1:2" and abs(st["off"]) < 0.02 and not st["anim"] and not st["img"] and st["dim"] < 0.5 and (st["w"] == w or st["h"] == h) and st["w"] <= w and st["h"] <= h)
      await page.screenshot(path=str(OUT / f"livectx_first_{tag}.png"))
      await show(2, 300); mid = await page.evaluate(STATE)
      await page.screenshot(path=str(OUT / f"livectx_mid_{tag}.png"))
      await page.wait_for_timeout(1300); end = await page.evaluate(STATE)
      check(f"{tag} the next slide scrolls in mid={mid and mid['off']}", mid and mid["anim"] and abs(mid["off"]) > 0.01)
      check(f"{tag} and settles on its verses {end}", end and end["keys"] == "1:3,1:4" and abs(end["off"]) < 0.02 and not end["anim"])
      state.update(ver=state["ver"] + 1); await page.wait_for_timeout(1800)   # a relay update that changes nothing must not restart it
      check(f"{tag} an unrelated update leaves it alone", (await page.evaluate(STATE)) == end)
      await show(3, 1500); st = await page.evaluate(STATE)
      bad = await page.evaluate("({ x: window.__x || 0, tags: [...document.querySelectorAll('#dy img, #dy script, #dy [onclick], #dy [style*=red]')].length, b: !!document.querySelector('#dy .cu b'), bg: document.querySelector('#dy .sl').style.background })")
      check(f"{tag} unsafe markup is dropped {bad}", st and st["keys"] == "1:5,1:6" and bad["x"] == 0 and bad["tags"] == 0 and bad["b"] and "url" not in bad["bg"] and not any("evil.test" in u for u in asked))
      # a second change before the scroll has finished carries on from where it is
      POS = "(() => { const b = document.querySelector('#dy .sl'), u = b.querySelector('.cu[data-k=\"1:3\"]'); return (u.getBoundingClientRect().top - b.getBoundingClientRect().top) / b.getBoundingClientRect().height; })()"
      await show(2, 250); before = await page.evaluate(POS)
      nxt = dict(state, cur=1, ver=state["ver"] + 1); state.update(nxt)
      after = await page.evaluate("v => { show(v); return " + POS + "; }", nxt)
      await page.wait_for_timeout(1400); st = await page.evaluate(STATE)
      check(f"{tag} a change mid-scroll does not jump ({before:.3f} then {after:.3f})", abs(after - before) < 0.03 and st["keys"] == "1:1,1:2" and abs(st["off"]) < 0.02)
      check(f"{tag} the viewer holds the whole section", await page.evaluate("document.querySelectorAll('#dy .cu').length") == 8)
      await show(4, 500)
      check(f"{tag} back to a picture slide", (await page.evaluate(STATE)) is None and not await page.evaluate("document.querySelector('#im').hidden"))
      await show(2, 1500); st = await page.evaluate(STATE)
      check(f"{tag} and to a context slide again, at rest", st and st["keys"] == "1:3,1:4" and abs(st["off"]) < 0.02)
      check(f"{tag} no page errors {errs}", not errs)
      await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
