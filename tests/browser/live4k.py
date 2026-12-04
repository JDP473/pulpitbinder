"""Live view pictures are drawn 3840 wide, and stay under what one call to the relay can carry."""
import asyncio, pathlib, time
ROOT = pathlib.Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures"; NM = ROOT / "tests" / "node" / "node_modules"
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
assert HTML.count("setSideTab(sideTab);\n})();") == 1
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { liveShot, liveSig, deckEdited }); Object.defineProperty(window, 'S', { get: () => S });\n})();")
JSZIP = open(NM / "jszip" / "dist" / "jszip.min.js").read()
H2C = open(NM / "html2canvas" / "dist" / "html2canvas.min.js").read()   # npm install --no-save html2canvas@1.4.1 in tests/node
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
DECK = """(async () => { const th = { bg:'#1a1510', bg2:'#4a3218', fg:'#f6efe2', accent:'#e8b45a', head:'Lora', body:'Lora', tex:'lines' };
  const base = { theme: th, notes: '', body: [] };
  // a busy picture, the hardest kind to keep small
  const c = document.createElement('canvas'); c.width = 1920; c.height = 1080; const x = c.getContext('2d'), im = x.createImageData(1920, 1080);
  for (let i = 0; i < im.data.length; i += 4) { const v = (Math.sin(i / 977) * 60 + Math.random() * 120 + 60) | 0; im.data[i] = v; im.data[i + 1] = (v * 0.8) | 0; im.data[i + 2] = (v * 0.5) | 0; im.data[i + 3] = 255; } x.putImageData(im, 0, 0);
  const pic = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9));
  S.slides = [{made:'title',title:'Enough Light',kicker:'A sermon on',ref:'Psalm 119'},
    {made:'statement',title:'s',text:'Walk by the light you have.'},
    {made:'points',title:'Three steps',points:['Light for the next step','Trust for the one after','A step taken today'],ref:'Psalm 119'},
    {made:'scripture',title:'sc',text:'{{1}} The first line of a sample passage for the test. {{2}} A second line follows it, a little longer than the first one was.',ref:'Sample 1:1-2',ver:'ESV'},
    {made:'photo',title:'p',img:pic,caption:'A busy photograph'}].map(o => ({ ...base, ...o })); deckEdited(); })()"""
ok = True
def check(label, cond):
  global ok; ok = ok and bool(cond); print("ok  " if cond else "FAIL", label)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    ctx = await b.new_context(viewport={"width": 1400, "height": 850}); await ctx.add_init_script("window.claude = { use: async n => null };")
    page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
    async def route(r):
      u = r.request.url
      if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
      elif "html2canvas" in u: await r.fulfill(body=H2C, content_type="application/javascript")
      elif u.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
      else: await r.abort()
    await page.route("**/*", route)
    await page.goto("https://x.test/#build"); await page.wait_for_timeout(1200)
    await page.evaluate(DECK); await page.wait_for_timeout(300)
    for i, name in enumerate(["title", "statement", "points", "scripture", "photo"]):
      t0 = time.time()
      r = await page.evaluate("""async i => { const b64 = await liveShot(i); const im = new Image(); await new Promise((res, rej) => { im.onload = res; im.onerror = rej; im.src = 'data:image/jpeg;base64,' + b64; }); window['__s' + i] = b64; return { len: b64.length, w: im.naturalWidth, h: im.naturalHeight }; }""", i)
      dt = time.time() - t0
      print("   ", name, r, f"{dt:.1f}s")
      check(f"{name}: fits one relay call", r["len"] <= 800000)
      check(f"{name}: {'at least 1920 wide' if name == 'photo' else '3840 wide'}", r["w"] >= 1920 if name == "photo" else (r["w"] == 3840 and r["h"] == 2160))
    import base64
    open(OUT / "live4k_points.jpg", "wb").write(base64.b64decode(await page.evaluate("__s2")))
    check("fingerprints end the old pictures", await page.evaluate("liveSig(0).length") > 8)
    check(f"no page errors {errs}", not errs)
    await ctx.close()
  print("ALL OK" if ok else "FAILED")
asyncio.run(main())
