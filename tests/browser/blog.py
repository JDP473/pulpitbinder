# Post to the blog: the dialog, the manuscript cleaned for the blog, the Claude homily, posting and updating through the Pulpit Live connector.
import asyncio, json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
from playwright.async_api import async_playwright
HTML = open(ROOT / "pulpit-binder.html").read()
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
SC = '<div class="pb-scripture" contenteditable="false" data-id="sc1" data-ref="Psalm 23:1" data-ver="ESV" data-texts=\'{"ESV":{"t":"{{1}} Placeholder verse text for the test.","s":"typed"}}\'></div>'
BODY = "<h1>He Leads</h1><p>The shepherd goes <b>before</b> the sheep, and they follow his voice every day.</p>" + SC + '<div class="pb-slide" contenteditable="false" data-n="2">SLIDE 2</div><p>He restores my soul. <span class="pb-cue" contenteditable="false">PAUSE</span> Rest is a gift.</p><ul><li>He guides</li><li>He keeps</li></ul>'
REC = {"id": "s1", "updatedAt": 1700000000001, "meta": {"title": "The Lord Is My Shepherd", "text": "Psalm 23", "when": "2026-09-06T10:00", "service": "Sunday AM", "place": "Bridge Creek church of Christ", "speaker": "Jarred Pettijohn", "wpm": 140, "series": "Psalms series"}, "html": BODY, "slides": [], "manual": {}, "ai": {"bigIdea": "The Lord leads his people to rest."}, "media": {}}
def init(mode):
  return """window.__calls = [];
const smp = async () => ({text:''});
smp.json = async (p) => { await new Promise(r=>setTimeout(r,300)); return {title:'Following the Shepherd', excerpt:'A homily on Psalm 23.', markdown:'## The Shepherd Leads\\n\\nA reader-friendly opening.\\n\\n> The Lord is my shepherd.\\n> Psalm 23:1\\n\\nA closing that applies it.'}; };
const MODE = %s;
const pay = o => ({content:[{type:'text', text: JSON.stringify(o)}]});
const mcp = { callTool: async (srv, tool, args) => { window.__calls.push([srv, tool, args]);
  if (MODE === 'missing') throw {code:'tool_not_found', message:'no such tool'};
  if (MODE === 'nokey') { const e = {code:'tool_error', result: pay({error:'not_set_up', message:'Add the key'})}; throw e; }
  if (tool === 'ghost_check') return pay({ok:true, title:'Jarred Pettijohn', url:'https://blog.pettijohn.me/'});
  if (tool === 'ghost_post') return pay({ok:true, id:'b'.repeat(24), url:'https://blog.pettijohn.me/the-lord-is-my-shepherd/', status: args.status || 'draft'});
} };
window.claude = { use: async n => n === 'sample' ? smp : n === 'mcp' ? mcp : null };""" % json.dumps(mode)
async def main():
  async with async_playwright() as p:
    b = await p.chromium.launch()
    for w, scheme, mode in [(1400, "light", "ok"), (1400, "dark", "ok"), (390, "light", "ok"), (1400, "light", "nokey"), (390, "dark", "missing")]:
      ctx = await b.new_context(viewport={"width": w, "height": 900}, color_scheme=scheme); await ctx.add_init_script(init(mode))
      page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
      async def route(r):
        if r.request.url.startswith("https://x.test/"): await r.fulfill(body="<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>"+HTML+"</body></html>", content_type="text/html")
        else: await r.abort()
      await page.route("**/*", route)
      await page.goto("https://x.test/#build"); await page.wait_for_timeout(700)
      await page.evaluate("""rec => new Promise(res => { const q = indexedDB.open('pulpit-binder', 2); q.onupgradeneeded = () => { const d = q.result; if (!d.objectStoreNames.contains('sermons')) d.createObjectStore('sermons', { keyPath: 'id' }); if (!d.objectStoreNames.contains('kv')) d.createObjectStore('kv', { keyPath: 'k' }); }; q.onsuccess = () => { const tx = q.result.transaction('sermons','readwrite'); const st = tx.objectStore('sermons'); st.clear(); st.put(rec); tx.oncomplete = res; }; })""", REC)
      await page.reload(); await page.wait_for_timeout(1000)
      tag = f"{w}_{scheme}_{mode}"
      await page.click("#btn-sermon"); await page.click("#btn-blog"); await page.wait_for_timeout(600)
      st = await page.evaluate("[document.querySelector('#bl-conn').textContent, !document.querySelector('#bl-setup').hidden, document.querySelector('#bl-name').value, document.querySelector('#bl-ex').value, document.querySelector('#bl-tags').value, document.querySelector('#bl-pub').disabled, !document.querySelector('#bl-copy').disabled]")
      print(tag, "open", st)
      prev = await page.evaluate("document.querySelector('#bl-prev').innerHTML")
      print(tag, "no slide or pause", "SLIDE" not in prev and "PAUSE" not in prev, "| quote", "<blockquote><p>Placeholder verse text for the test.</p><p><cite>Psalm 23:1 (ESV)</cite></p></blockquote>" in prev, "| h1 to h2", "<h2>He Leads</h2>" in prev, "| bold", "<strong>before</strong>" in prev, "| list", "<ul><li>He guides</li>" in prev)
      await page.screenshot(path=str(OUT / f"blog_{tag}.png"))
      if mode == "ok":
        await page.click("#bl-k-hom"); await page.wait_for_timeout(100)
        print(tag, "homily wait", await page.evaluate("!!document.querySelector('#bl-prev .mk-wait')"))
        await page.wait_for_timeout(600)
        print(tag, "homily", await page.evaluate("[document.querySelector('#bl-name').value, document.querySelector('#bl-ex').value, document.querySelector('#bl-prev').innerHTML.slice(0,160)]"))
        await page.screenshot(path=str(OUT / f"blog_hom_{tag}.png"))
        await page.click("#bl-k-ms"); await page.wait_for_timeout(100)
        print(tag, "back to manuscript", await page.evaluate("document.querySelector('#bl-name').value"))
        await page.click("#bl-pub"); await page.wait_for_timeout(500)
        c = await page.evaluate("window.__calls.filter(c=>c[1]==='ghost_post')")
        a = c[-1][2]
        print(tag, "posted", c[-1][0], a["status"], a["tags"], a["title"], "id" in a, a["excerpt"][:30])
        print(tag, "after", await page.evaluate("[document.querySelector('#bl-was').textContent, document.querySelector('#bl-pub').textContent, document.querySelector('#bl-draft').textContent]"))
        await page.click("#bl-pub"); await page.wait_for_timeout(500)
        c = await page.evaluate("window.__calls.filter(c=>c[1]==='ghost_post')")
        print(tag, "update keeps id", c[-1][2].get("id"), len(c))
        await page.click("#bl-cancel"); await page.wait_for_timeout(200)
        await page.click("#btn-sermon"); await page.click("#btn-blog"); await page.wait_for_timeout(500)
        print(tag, "remembered", await page.evaluate("document.querySelector('#bl-was').textContent.slice(0,40)"))
        await page.evaluate("document.querySelector('#bl-pub').scrollIntoView({block:'end'})"); await page.wait_for_timeout(200)
        print(tag, "footer fits", await page.evaluate("[...document.querySelectorAll('#bl-form .sc-pop-row .btn')].every(b => { const r = b.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; })"))
        await page.screenshot(path=str(OUT / f"blog_after_{tag}.png"))
      print(tag, "hscroll", await page.evaluate("document.documentElement.scrollWidth > innerWidth"), "errors", errs)
      await ctx.close()
    await b.close()
asyncio.run(main())
