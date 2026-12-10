"""sermon.freely.church: the Support button. The real server (saas/) is started twice, once with giving set up (both Stripe
settings in place; placeholders, since nothing calls Stripe until a gift is started) and once without. Covers:
  1. with giving on, Support shows in the header of the public page and the account pages, on a computer and on a 390px
     phone, on one row with the other buttons and nothing wider than the screen
  2. in the app, the account menu holds Support Pulpit Binder, and it opens the giving page
  3. the Account page's giving card offers it too
  4. with giving off, none of them show
Screenshots go to tests/out/hosted_support_*."""
import asyncio, os, pathlib, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "tests" / "out"; OUT.mkdir(exist_ok=True)
JSZIP = (ROOT / "tests" / "node" / "node_modules" / "jszip" / "dist" / "jszip.min.js").read_text()

fails = []
def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name, "" if ok else f"\n       got  {got!r}\n       want {want!r}")
    if not ok: fails.append(name)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class Site:
    """The server on its own data folder, with giving set up or not."""
    def __init__(self, giving):
        self.data = tempfile.mkdtemp(prefix="pb-support-"); port = free_port(); self.base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "PORT": str(port), "DATA_DIR": self.data, "APP_URL": self.base, "PLATFORM_OWNER_EMAIL": "owner@example.com", "ANTHROPIC_API_KEY": "", "SMTP_HOST": "",
               "STRIPE_SECRET_KEY": "sk_test_placeholder" if giving else "", "STRIPE_WEBHOOK_SECRET": "whsec_placeholder" if giving else ""}
        self.srv = subprocess.Popen(["node", "server/index.js"], cwd=ROOT / "saas", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for _ in range(100):
            try: urllib.request.urlopen(self.base + "/api/health"); break
            except Exception: time.sleep(0.1)
    def stop(self):
        self.srv.terminate(); log = self.srv.stdout.read().decode()
        if "[error]" in log: print("server log:\n" + log)
        shutil.rmtree(self.data, ignore_errors=True)

HEADER = """() => { const b = document.querySelector('header .give-btn'), r = b.getBoundingClientRect(), shown = r.width > 0 && getComputedStyle(b).display !== 'none';
  const row = [...document.querySelectorAll('header .actions > *')].filter(e => e.getBoundingClientRect().width > 0).map(e => Math.round(e.getBoundingClientRect().top));
  return { shown, text: b.textContent.trim(), onScreen: r.left >= 0 && r.right <= innerWidth, oneRow: Math.max(...row) - Math.min(...row) < 8, wide: document.documentElement.scrollWidth <= innerWidth + 1 }; }"""

async def page(b, site, w=1400, scheme="light", ctx=None):
    ctx = ctx or await b.new_context(viewport={"width": w, "height": 900 if w > 600 else 844}, color_scheme=scheme)
    pg = await ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    async def route(r):
        u = r.request.url
        if "jszip" in u: await r.fulfill(body=JSZIP, content_type="application/javascript")
        elif u.startswith(site.base): await r.continue_()
        else: await r.abort()
    await pg.route("**/*", route)
    return ctx, pg

async def register(pg, site, name, email):
    await pg.goto(site.base + "/register"); await pg.wait_for_selector("form")
    await pg.fill("input[name=name]", name); await pg.fill("input[name=email]", email); await pg.fill("input[name=password]", "correct horse battery")
    await pg.click("button[type=submit]"); await pg.wait_for_url(site.base + "/app"); await pg.wait_for_timeout(2000)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        # ---------- giving set up ----------
        site = Site(True)
        try:
            for w, scheme in [(1400, "light"), (390, "light"), (390, "dark")]:
                ctx, pg = await page(b, site, w, scheme)
                await pg.goto(site.base + "/"); await pg.wait_for_timeout(300)
                h = await pg.evaluate(HEADER)
                check(f"{w} {scheme}: Support is in the public page's header", [h["shown"], h["text"]], [True, "Support"])
                check(f"{w} {scheme}: on the screen, on one row with the other buttons", [h["onScreen"], h["oneRow"], h["wide"]], [True, True, True])
                await pg.screenshot(path=str(OUT / f"hosted_support_landing_{w}_{scheme}.png"))
                check(f"{w} {scheme}: the page's own button says Support Pulpit Binder", await pg.evaluate("[...document.querySelectorAll('main a[href=\"/support\"]')].map(a => a.textContent.trim())"), ["Support Pulpit Binder"])
                check(f"{w} {scheme}: no errors on the public page", pg.errs, [])
                await ctx.close()
            ctx, pg = await page(b, site)
            await register(pg, site, "Pat Preacher", "pat@example.com")
            await pg.click("#btn-acct"); await pg.wait_for_timeout(200)
            check("in the app, the account menu holds Support Pulpit Binder", [await pg.is_visible("#btn-support"), await pg.inner_text("#btn-support")], [True, "Support Pulpit Binder"])
            check("it sits with Account and Sign out", await pg.evaluate("[...document.querySelectorAll('#acct-menu .menu-item')].map(b => b.textContent.trim()).slice(-3)"), ["Support Pulpit Binder", "Account", "Sign out"])
            await pg.screenshot(path=str(OUT / "hosted_support_menu_1400_light.png"))
            await pg.click("#btn-support"); await pg.wait_for_url(site.base + "/support"); await pg.wait_for_selector("h1")
            check("and opens the giving page", await pg.inner_text("h1"), "Give to Pulpit Binder")
            h = await pg.evaluate(HEADER)
            check("the account pages' header has Support too", [h["shown"], h["text"]], [True, "Support"])
            await pg.goto(site.base + "/account"); await pg.wait_for_selector("#claude"); await pg.wait_for_timeout(500)
            check("the Account page's giving card offers it", await pg.evaluate("[...document.querySelectorAll('main a[href=\"/support\"]')].map(a => a.textContent.trim())"), ["Support Pulpit Binder"])
            check("no errors signed in", pg.errs, [])
            # the same, on a phone
            _, ph = await page(b, site, 390, "dark", None); await ph.context.add_cookies(await ctx.cookies())
            await ph.goto(site.base + "/account"); await ph.wait_for_selector("#claude"); await ph.wait_for_timeout(400)
            h = await ph.evaluate(HEADER)
            check("phone: Support is in the account pages' header", [h["shown"], h["onScreen"], h["oneRow"], h["wide"]], [True, True, True, True])
            await ph.screenshot(path=str(OUT / "hosted_support_account_390_dark.png"))
            await ph.goto(site.base + "/app"); await ph.wait_for_timeout(2000)
            await ph.click("#btn-acct"); await ph.wait_for_timeout(200)
            check("phone: the app's account menu holds it, on the screen", await ph.evaluate("(() => { const r = document.querySelector('#btn-support').getBoundingClientRect(); return r.width > 0 && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })()"))
            await ph.screenshot(path=str(OUT / "hosted_support_menu_390_dark.png"))
            check("phone: no errors", ph.errs, [])
            await ph.context.close(); await ctx.close()
        finally: site.stop()

        # ---------- giving not set up ----------
        site = Site(False)
        try:
            ctx, pg = await page(b, site)
            await pg.goto(site.base + "/"); await pg.wait_for_timeout(300)
            check("with giving off, the public page shows no Support", await pg.evaluate("[...document.querySelectorAll('a[href=\"/support\"]')].filter(a => a.getBoundingClientRect().width > 0).length"), 0)
            await register(pg, site, "Pat Preacher", "pat@example.com")
            await pg.click("#btn-acct"); await pg.wait_for_timeout(200)
            check("and the app's account menu has none", [await pg.locator("#btn-support").count(), await pg.evaluate("[...document.querySelectorAll('#acct-menu .menu-item')].map(b => b.textContent.trim()).slice(-2)")], [0, ["Account", "Sign out"]])
            check("no errors with giving off", pg.errs, [])
            await ctx.close()
        finally: site.stop()
        await b.close()
    print("\n" + ("ALL PASSED" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
    sys.exit(1 if fails else 0)

asyncio.run(main())
