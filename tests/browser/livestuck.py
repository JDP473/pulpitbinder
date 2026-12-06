"""The live view must never be left waiting on a slide. The app, the relay (live/worker.js, run on this machine by
tests/node/relay.js), and a screen showing the viewer page, all real and in a real browser, while calls fail, hang,
pictures fail to load, and the screen's connection goes dead. tests/node/live.js covers more cases, faster, without a browser."""
import asyncio, pathlib, json, subprocess, time, urllib.request
ROOT = pathlib.Path(__file__).resolve().parents[2]
NM = ROOT / "tests" / "node" / "node_modules"
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { lv, LIVE_T, liveStart, liveStop, liveLink, go, deckEdited, setView, openLive }); for (const k of ['S', 'steps']) Object.defineProperty(window, k, { get: () => eval(k) });\n})();")
JSZIP = open(NM / "jszip" / "dist" / "jszip.min.js").read()
H2C = open(NM / "html2canvas" / "dist" / "html2canvas.min.js").read()   # npm install --no-save html2canvas@1.4.1 in tests/node
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
DECK = """(() => { const th = { bg:'#1a1510', bg2:'#4a3218', fg:'#f6efe2', accent:'#e8b45a', head:'Lora', body:'Lora', tex:'lines' }, base = { theme: th, notes: '', body: [] };
  S.slides = [{made:'title',title:'Enough Light',kicker:'A sermon on',ref:'Sample 1'},
    {made:'statement',title:'s',text:'Walk by the light you have.'},
    {made:'points',title:'Three steps',points:['Light for the next step','Trust for the one after','A step taken today'],ref:'Sample 1'},
    {made:'statement',title:'s2',text:'A lamp is carried, not kept on a shelf.'},
    {made:'statement',title:'s3',text:'The lamp is for the dark.'},
    {made:'statement',title:'s4',text:'Take the next step today.'}].map(o => ({ ...base, ...o })); deckEdited(); setView('present'); })()"""
MCP = """window.claude = { use: async n => n !== 'mcp' ? null : { callTool: async (server, tool, input) => { const o = JSON.parse(await window.__relay(tool, JSON.stringify(input))); if (o.reject) throw o.reject; return o.result; } } };"""
GO = "i => go(steps.findIndex(s => s.slide === i))"
SEE = """(() => { const st = document.getElementById('st'), im = document.getElementById('im'), m = (im.getAttribute('src') || '').match(/img\\/(\\d+)\\?h=([^&]+)/);
  return { text: st.hidden ? '' : st.textContent, slide: !im.hidden && m ? +m[1] : -1, hash: !im.hidden && m ? m[2] : '', w: im.hidden ? 0 : im.naturalWidth }; })()"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def until(f, secs=20):
  t = time.time()
  while time.time() - t < secs:
    try:
      v = await f()
      if v: return v
    except Exception: pass
    await asyncio.sleep(0.1)
  return False
async def main():
  relay = subprocess.Popen(["node", str(ROOT / "tests" / "node" / "relay.js")], stdout=subprocess.PIPE, text=True)
  port = int(relay.stdout.readline().split()[-1]); BASE = f"http://127.0.0.1:{port}"
  def post(tool, args):
    rq = urllib.request.Request(BASE + "/mcp/tok", data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}}).encode(), headers={"content-type": "application/json"})
    return json.loads(urllib.request.urlopen(rq, timeout=30).read())["result"]
  get = lambda p: urllib.request.urlopen(BASE + p, timeout=10).read()
  try:
    async with async_playwright() as p:
      b = await p.chromium.launch()
      for w, h, scheme in [(1400, 850, "light"), (390, 780, "dark")]:
        tag = f"{w}_{scheme}"; rule = {"f": None}; log = []
        async def relay_call(tool, raw):   # the connector, as Claude gives it to a page: a refusal by the relay rejects, and so does a call that does not get through
          args = json.loads(raw); log.append((tool, args.get("index"))); f = rule["f"](tool, args) if rule["f"] else None
          if f == "hang": await asyncio.sleep(40); return json.dumps({"reject": {"code": "upstream_error", "message": "no reply"}})
          if f: return json.dumps({"reject": f})
          r = await asyncio.to_thread(post, tool, args)
          if r.get("isError"): return json.dumps({"reject": {"code": "tool_error", "message": r["content"][0]["text"], "result": r}})
          return json.dumps({"result": {"content": r["content"], "payload": json.loads(r["content"][0]["text"])}})
        ctx = await b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme); await ctx.add_init_script(MCP)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e))); await page.expose_function("__relay", relay_call)
        async def route(r):
          u = r.request.url
          if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
          elif "html2canvas" in u: await r.fulfill(body=H2C, content_type="application/javascript")
          elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
          else: await r.abort()
        await page.route("**/*", route)
        await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
        await page.evaluate("Object.assign(LIVE_T, { call: 2000, slide: 15000, back: 300, backMax: 2000, beat: 4000, edit: 200, kick: 300, kickFix: 1000, hold: 400 })")
        await page.evaluate(DECK); await page.wait_for_timeout(400)
        link = await page.evaluate("liveLink()"); code = link["code"]
        state = lambda: json.loads(get(f"/v/{code}/state")); all_up = lambda: all(state()["hashes"])
        btn = lambda: page.evaluate("document.querySelector('#btn-live').textContent")
        # the screen: the viewer page, in the same browser, from the relay
        vctx = await b.new_context(viewport={"width": 1280, "height": 720}); view = await vctx.new_page(); verrs = []; view.on("pageerror", lambda e: verrs.append(str(e)))
        bad = {"n": 0}
        async def vroute(r):
          u = r.request.url
          if not u.startswith(BASE): await r.abort()
          elif "/img/" in u and bad["n"] > 0: bad["n"] -= 1; await r.abort()
          else: await r.continue_()
        await view.route("**/*", vroute)
        await view.goto(f"{BASE}/v/{code}"); await view.wait_for_timeout(600)
        see = lambda: view.evaluate(SEE)
        check(f"{tag} before the live view is started the screen says so", (await see())["text"] == "This link is not live")
        words = []   # every time the screen shows words in place of a slide, once it has shown a slide
        async def watch():
          had = False
          while True:
            try:
              s = await see(); had = had or s["slide"] >= 0
              if had and s["text"]: words.append(s["text"])
            except Exception: pass
            await asyncio.sleep(0.05)
        watcher = asyncio.create_task(watch())

        # start, with a call that fails and a call that is never answered, and go straight to the last slide
        n = {"slide": 0, "show": 0}
        def faulty(tool, args):
          if tool == "live_slide":
            n["slide"] += 1
            if n["slide"] == 2: return {"code": "server_unavailable", "message": "upstream timed out", "retryable": True}
          if tool == "live_show":
            n["show"] += 1
            if n["show"] == 1: return "hang"
          return None
        rule["f"] = faulty
        await page.evaluate("liveStart()"); await page.wait_for_timeout(150)
        if w > 1000:
          early = await see(); await view.screenshot(path=str(OUT / "livestuck_screen_starting.png"))
          check(f"{tag} while the first picture is on its way the screen says so, and never 'Loading' {early['text']!r}", early["text"] in ("Getting the slides ready", "") and early["text"] != "Loading")
        await page.evaluate(GO, 5)
        check(f"{tag} a failed call and an unanswered one, and still every slide arrives", await until(lambda: asyncio.to_thread(all_up), 40) and n["slide"] >= 7)
        async def on(i):
          s = await see(); return s["slide"] == i and s["w"] >= 1920
        check(f"{tag} he went to the last slide while they were going up: the screen is on it, as a full-size picture {await see()}", await until(lambda: on(5), 20))
        sent = [i for t, i in log if t == "live_slide"]
        check(f"{tag} its picture went ahead of the rest: sent {sent}", 5 in sent[:3])
        check(f"{tag} the app says all is well: {await btn()!r}", await until(lambda: page.evaluate("document.querySelector('#btn-live').textContent === 'Live view on' && !lv.running"), 10))
        await page.screenshot(path=str(OUT / f"livestuck_present_{tag}.png")); await view.screenshot(path=str(OUT / f"livestuck_screen_{tag}.png"))
        await page.evaluate("openLive()"); await page.wait_for_timeout(300)
        status = await page.evaluate("document.querySelector('#lv-state').textContent")
        check(f"{tag} and so does Share live view: {status!r}", "All 6 slides ready, showing slide 6" in status)
        await page.screenshot(path=str(OUT / f"livestuck_dialog_{tag}.png")); await page.click("#lv-close")
        rule["f"] = None

        # a picture that fails to load on the screen
        bad["n"] = 2; await page.evaluate(GO, 2)
        check(f"{tag} a picture fails to load on the screen twice: it is asked for again and shows", await until(lambda: on(2), 15) and bad["n"] == 0)

        # the slide on the screen is reworded
        h0 = (await see())["hash"]
        await page.evaluate("S.slides[2].points[0] = 'Light enough for one step'; deckEdited()")
        async def reworded():
          s = await see(); return s["slide"] == 2 and s["hash"] and s["hash"] != h0 and s["w"] >= 1920
        check(f"{tag} the slide on the screen is reworded: the new picture replaces it", await until(reworded, 20))

        # Resend slide, pressed in Present when nothing is wrong: quick, and it disturbs nothing
        await until(lambda: page.evaluate("!lv.running && !lv.showing"), 15)
        s0 = state(); n0 = len(log); await page.evaluate("document.querySelector('#btn-resend').click()")
        check(f"{tag} Resend slide when all is well: done within moments, and says where the live view is", await until(lambda: page.evaluate("!lv.resending && /The live view is on slide 3/.test(document.querySelector('#toast').textContent)"), 8))
        s1 = state(); sent = [t for t, _ in log[n0:]]
        check(f"{tag} it drew nothing and sent the screens nothing {sent}", "live_slide" not in sent and s1["ver"] == s0["ver"] and s1.get("kick", 0) == s0.get("kick", 0) and await on(2))
        # the relay is moved to another slide behind the app's back: Resend puts it right
        await asyncio.to_thread(post, "live_show", {"code": code, "secret": link["secret"], "index": 0})
        check(f"{tag} the relay is moved behind the app's back: the screen is on the wrong slide", await until(lambda: on(0), 10))
        await page.evaluate("document.querySelector('#btn-resend').click()")
        check(f"{tag} Resend slide puts the screen back on the slide he is on", await until(lambda: on(2), 10))
        for i in (3, 4, 1):
          await page.evaluate(GO, i); followed = await until(lambda: on(i), 10)
          check(f"{tag} after a resend the screen goes on following: slide {i + 1}", followed)
        for _ in range(3): await page.evaluate("document.querySelector('#btn-resend').click()"); await page.wait_for_timeout(120)   # pressed over and over, as a worried man would
        await page.evaluate(GO, 2)
        check(f"{tag} pressed three times running and then Next: the screen follows without delay", await until(lambda: on(2), 6) and await until(lambda: page.evaluate("!lv.running && !lv.showing && !lv.resending"), 15))
        if w > 1000:
          # the screen's connection goes dead without an error
          get("/__mute?on=1"); t0 = time.time(); await page.evaluate(GO, 4)
          await asyncio.sleep(3); check(f"{tag} the screen's connection goes dead: for the moment it knows nothing", (await see())["slide"] == 2)
          caught = await until(lambda: on(4), 45); check(f"{tag} it notices the silence and catches up by itself (after {time.time() - t0:.0f}s)", caught)
          get("/__mute?on=0"); await view.wait_for_timeout(1500)
          await page.evaluate(GO, 3); check(f"{tag} and follows as before once the connection is back", await until(lambda: on(3), 15))

        # the connector needs him: the app says so, plainly, where he is looking
        await until(lambda: page.evaluate("!lv.running"), 10)
        rule["f"] = lambda tool, args: {"code": "needs_reauth", "message": "token expired"}
        await page.evaluate("S.slides[1].text = 'Walk by the light you have today.'; deckEdited()")
        check(f"{tag} the connector needs connecting again: the button in Present says there is trouble", await until(lambda: page.evaluate("document.querySelector('#btn-live').textContent === 'Live view trouble' && document.querySelector('#btn-live').classList.contains('err')"), 10))
        await page.screenshot(path=str(OUT / f"livestuck_trouble_{tag}.png"))
        await page.evaluate("openLive()"); await page.wait_for_timeout(300); await page.screenshot(path=str(OUT / f"livestuck_trouble_dialog_{tag}.png")); await page.click("#lv-close")
        check(f"{tag} no sideways scroll", await page.evaluate("document.documentElement.scrollWidth") <= w)
        rule["f"] = None; await page.evaluate(GO, 1)
        check(f"{tag} connected again, the next slide he goes to carries on, and the trouble clears", await until(lambda: on(1), 20) and await until(lambda: page.evaluate("document.querySelector('#btn-live').textContent === 'Live view on'"), 10))

        watcher.cancel()
        check(f"{tag} from the first slide on, the screen never showed words in place of a slide {sorted(set(words))}", not words)
        await page.evaluate("liveStop()")
        check(f"{tag} stopped: the screen says so", await until(lambda: view.evaluate("document.getElementById('st').textContent === 'This link is not live' && document.getElementById('im').hidden"), 10))
        check(f"{tag} no page errors {errs} {verrs}", not errs and not verrs)
        await ctx.close(); await vctx.close()
  finally:
    relay.kill()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
