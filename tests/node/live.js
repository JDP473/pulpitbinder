/* The live view, end to end, with nothing pretended in the middle: the relay (live/worker.js, its storage on SQLite),
   the viewer page the relay serves, and Pulpit Binder itself, all in this process and talking to each other.
   What it is here to prove: the screen is never left waiting on a slide. Run with: node tests/node/live.js
   (Needs "npm install" in tests/node. No browser; the pictures are stand-ins, a line of text each.) */
const { JSDOM, VirtualConsole } = require("jsdom"); const fs = require("fs"), path = require("path"), os = require("os");
process.removeAllListeners("warning"); process.on("warning", w => { if (!/SQLite/.test(w.message)) console.warn(w.message); });
const { DatabaseSync } = require("node:sqlite");
const ROOT = path.join(__dirname, "..", "..");
const sleep = ms => new Promise(r => setTimeout(r, ms)), tick = () => new Promise(r => setImmediate(r));
let ok = true; const check = (label, cond) => { ok = ok && !!cond; console.log(cond ? "ok  " : "FAIL", label); };
const until = async (f, ms = 4000) => { const t = Date.now(); for (;;) { let v = false; try { v = await f(); } catch {} if (v) return v; if (Date.now() - t > ms) return false; await sleep(10); } };
const b64 = t => Buffer.from(t).toString("base64"), PIC = t => b64("JPEG " + t + " ".repeat(40));

/* ---------- the relay, as Cloudflare would run it ---------- */
const pings = []; const realSI = global.setInterval;
global.setInterval = (f, ms, ...a) => String(f).includes("event: ping") ? (pings.push(f), 0) : realSI(f, ms, ...a);   // the relay's ten-second beat, sounded by hand below
async function relay() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "pl-")); fs.writeFileSync(path.join(dir, "w.mjs"), fs.readFileSync(process.env.LIVE_WORKER || path.join(ROOT, "live", "worker.js"), "utf8") + "\nexport { VIEWER };\n");
  const mod = await import("file://" + path.join(dir, "w.mjs")); const dbs = new Map(), rooms = new Map();
  const sqlOf = name => { let db = dbs.get(name); if (!db) { db = new DatabaseSync(":memory:"); dbs.set(name, db); } return { exec(q, ...a) { const rows = db.prepare(q).all(...a); return { toArray: () => rows }; } }; };
  const env = { MCP_TOKEN: "tok", ROOM: { idFromName: n => n, get: n => { let r = rooms.get(n); if (!r) { r = new mod.Room({ storage: { sql: sqlOf(n) } }, env); rooms.set(n, r); } return { fetch: (u, init) => r.fetch(u instanceof Request ? u : new Request(u, init)) }; } } };
  const call = async (tool, args) => {
    const res = await mod.default.fetch(new Request("https://live.test/mcp/tok", { method: "POST", body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: tool, arguments: args } }) }), env);
    const j = await res.json(); return { isError: !!j.result.isError, out: JSON.parse(j.result.content[0].text), raw: j.result };
  };
  const get = p => mod.default.fetch(new Request("https://live.test" + p), env);
  const state = async code => (await get(`/v/${code}/state`)).json();
  return { mod, env, dbs, rooms, call, get, state, restart: () => rooms.clear() };
}

/* ---------- the viewer page, with a clock the test moves ---------- */
function viewer(R, code) {
  const clock = { now: 1e9, seq: 0, timers: new Map() }, net = { silent: false, down: false, badPics: 0, loads: [], es: [] };
  const dec = new TextDecoder(); let w;
  const pathOf = u => { const x = new URL(u, "https://live.test/v/" + code); return x.pathname + x.search; };
  class ES {
    constructor(url) { this.url = url; this.readyState = 0; this.on = {}; net.es.push(this); this.open(); }
    addEventListener(t, f) { this.on[t] = f; }
    async open() {
      if (net.down) { await tick(); if (!this.closed) { this.readyState = 2; this.onerror && this.onerror({}); } return; }
      const res = await R.get(pathOf(this.url)); if (this.closed) return; this.readyState = 1; const rd = this.rd = res.body.getReader(); let buf = "";
      for (;;) {
        let x; try { x = await rd.read(); } catch { x = { done: true }; } if (x.done) break; buf += dec.decode(x.value); let k;
        while ((k = buf.indexOf("\n\n")) >= 0) { const blk = buf.slice(0, k); buf = buf.slice(k + 2); if (this.closed || net.silent) continue; let ev = "message", data = ""; for (const ln of blk.split("\n")) { if (ln.startsWith("event: ")) ev = ln.slice(7); else if (ln.startsWith("data: ")) data = ln.slice(6); } if (ev === "message") { if (data && this.onmessage) this.onmessage({ data }); } else if (this.on[ev]) this.on[ev]({ data }); }
      }
      if (!this.closed) { this.readyState = 0; this.onerror && this.onerror({}); w.setTimeout(() => { if (!this.closed) this.open(); }, 2000); }   // a browser opens an ended stream again by itself
    }
    close() { this.closed = true; this.readyState = 2; try { this.rd && this.rd.cancel(); } catch {} }
  }
  const errs = [], vc = new VirtualConsole(); vc.on("jsdomError", e => errs.push(e.message));
  const dom = new JSDOM(R.mod.VIEWER, { runScripts: "dangerously", url: "https://live.test/v/" + code, virtualConsole: vc, beforeParse(win) {
    w = win; win.matchMedia = () => ({ matches: true }); win.ResizeObserver = class { observe() {} };
    win.Date.now = () => clock.now;
    const add = (f, ms, every) => { const id = ++clock.seq; clock.timers.set(id, { f, at: clock.now + (ms || 0), every: every ? Math.max(1, ms || 0) : 0 }); return id; };
    win.setTimeout = (f, ms) => add(f, ms, false); win.setInterval = (f, ms) => add(f, ms, true); win.clearTimeout = win.clearInterval = id => { clock.timers.delete(id); };
    win.fetch = u => net.down ? Promise.reject(new Error("offline")) : R.get(pathOf(u));
    win.Image = class { set src(u) { this._s = String(new URL(u, win.location.href)); net.loads.push(pathOf(u)); const bad = net.down || (net.badPics > 0 && net.badPics--); (bad ? Promise.resolve({ ok: false }) : R.get(pathOf(u))).then(r => { if (r.ok) this.onload && this.onload(); else this.onerror && this.onerror(); }); } get src() { return this._s; } };
    win.EventSource = ES;
  } });
  const d = dom.window.document;
  const advance = async ms => {   // let that much time pass on the viewer's clock
    const end = clock.now + ms;
    for (;;) { await tick(); await tick(); let next = null; for (const [id, t] of clock.timers) if (t.at <= end && (!next || t.at < next.t.at)) next = { id, t }; if (!next) break; clock.now = Math.max(clock.now, next.t.at); if (next.t.every) next.t.at += next.t.every; else clock.timers.delete(next.id); try { next.t.f(); } catch (e) { errs.push(String(e)); } }
    clock.now = end; await tick(); await tick();
  };
  const see = () => { const st = d.getElementById("st"), im = d.getElementById("im"), dy = d.getElementById("dy"); return { text: st.hidden ? "" : st.textContent, pic: im.hidden ? "" : pathOf(im.src).replace(/&r=\d+$/, ""), drawn: !dy.hidden }; };
  return { w: dom.window, net, errs, advance, see, settle: async () => { for (let i = 0; i < 8; i++) await tick(); } };
}

/* ---------- Pulpit Binder, with the connector wired to the relay ---------- */
let HTML = fs.readFileSync(process.env.LIVE_PAGE || path.join(ROOT, "pulpit-binder.html"), "utf8");   // LIVE_WORKER and LIVE_PAGE: try this page against an older relay, or the other way about
if (HTML.split("setSideTab(sideTab);\n})();").length !== 2) throw new Error("the page's last lines have changed; update this test");
HTML = HTML.replace("setSideTab(sideTab);\n})();", "setSideTab(sideTab); Object.assign(window, { lv, LIVE_T, liveStart, liveStop, liveResend, liveSig, liveUrl, liveLink, go, deckEdited, setView, openRec, blank, store, saveSettings, openLive }); for (const k of ['S', 'cur', 'steps', 'settings']) Object.defineProperty(window, k, { get: () => eval(k) });\n})();");
function app(R) {
  const net = { rule: null, log: [] }, errs = [];
  const mcp = { callTool: async (server, tool, input, opts) => {
    net.log.push({ tool, index: input.index, at: Date.now() });
    const f = net.rule && net.rule(tool, input);
    if (f === "hang") return new Promise((_, rej) => { if (opts && opts.signal) opts.signal.addEventListener("abort", () => rej({ code: "cancelled", message: "aborted" })); });
    if (f) throw f;
    const r = await R.call(tool, JSON.parse(JSON.stringify(input)));
    if (r.isError) throw { code: "tool_error", message: r.raw.content[0].text, result: r.raw };   // as Claude hands a refusal to a page
    return { content: r.raw.content, payload: r.out };
  } };
  const vc = new VirtualConsole(); vc.on("jsdomError", e => errs.push(e.message + (e.detail ? " " + e.detail : "")));
  const dom = new JSDOM("<!doctype html><html><head></head><body>" + HTML + "</body></html>", { runScripts: "dangerously", virtualConsole: vc, url: "https://x.test/#build", beforeParse(w) {
    w.matchMedia = () => ({ matches: false, addEventListener() {} }); w.ResizeObserver = class { observe() {} }; w.requestAnimationFrame = f => setTimeout(f, 0); w.cancelAnimationFrame = clearTimeout;
    w.URL.createObjectURL = () => "blob:x"; w.document.execCommand = () => true; w.Element.prototype.scrollIntoView = () => {}; w.Element.prototype.scrollTo = () => {}; w.scrollTo = () => {};
    w.claude = { use: async n => n === "mcp" ? mcp : null };
    w.__draws = []; w.__badDraw = () => false;   // the slide picture tool: a picture is the slide's own words
    w.html2canvas = async box => { const t = (box.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60); w.__draws.push(t); if (w.__badDraw(t)) throw new Error("could not draw"); return { toDataURL: () => "data:image/jpeg;base64," + PIC(t) }; };
  } });
  return { w: dom.window, net, errs };
}
const DECK = n => `(() => { const th = { bg:'#1a1510', fg:'#f6efe2', accent:'#e8b45a', head:'Lora', body:'Lora' };
  S.slides = Array.from({ length: ${n} }, (_, i) => ({ theme: th, notes: '', body: [], made: 'statement', title: 's' + i, text: 'Sample slide number ' + i })); deckEdited(); })()`;
const FAST = { beat: 500, call: 250, slide: 250, draw: 250, edit: 20, show: 5, back: 30, backMax: 150, hold: 40, holdMax: 200, kick: 20, kickFix: 80 };
const picText = async (R, code, i) => { const s = await R.state(code); if (!s.hashes[i]) return ""; const r = await R.get(`/v/${code}/img/${i}?h=${s.hashes[i]}`); return r.ok ? Buffer.from(await r.arrayBuffer()).toString().trim() : "missing"; };

(async () => {
  const R = await relay(); const sec = "0123456789abcdef0123456789abcdef";

  const OLD = !!process.env.LIVE_WORKER;   // an older relay: only the part with the app is run
  console.log("\nThe relay");
  if (!OLD) {
    const c = "room-one", open = (hashes, extra) => R.call("live_open", { code: c, secret: sec, title: "T", hashes, ...extra });
    let r = await open(["a", "b", "c", "a"]);
    check("a new link asks for each picture once, the same slide twice only once", JSON.stringify(r.out.needs) === "[0,1,2]" && r.out.by === "hash" && r.out.cur === 0);
    let s = await R.state(c);
    check("no fingerprint is given out before its picture is here", s.live && s.count === 4 && s.hashes.every(h => h === ""));
    r = await R.call("live_show", { code: c, secret: sec, index: 99 }); s = await R.state(c);
    check("asked for a slide past the end, the screen goes to the last slide there is", r.out.cur === 3 && s.cur === 3);
    await R.call("live_slide", { code: c, secret: sec, index: 0, hash: "a", image: PIC("A") }); s = await R.state(c);
    check("one picture serves both slides that share it", s.hashes.join() === "a,,,a");
    let g = await R.get(`/v/${c}/img/0?h=a`);
    check("a picture asked for by fingerprint may be kept by the browser", g.ok && /immutable/.test(g.headers.get("cache-control")) && Buffer.from(await g.arrayBuffer()).toString().startsWith("JPEG A"));
    r = await open(["a2", "b", "c", "a"]); s = await R.state(c); g = await R.get(`/v/${c}/img/0?h=a2`);
    check("an edited slide is asked for again, and its old picture is never served in its place", JSON.stringify(r.out.needs) === "[0,1,2]" && s.hashes.join() === ",,,a" && g.status === 404 && g.headers.get("cache-control") === "no-store");
    await R.call("live_slide", { code: c, secret: sec, index: 1, hash: "b", image: PIC("B") }); await R.call("live_slide", { code: c, secret: sec, index: 2, hash: "c", image: PIC("C") });
    r = await open(["new", "a", "b", "c"], { index: 2 }); s = await R.state(c);
    check("a slide added at the front needs one picture, not the whole deck again", JSON.stringify(r.out.needs) === "[0]" && s.hashes.join() === ",a,b,c" && s.cur === 2 && r.out.cur === 2);
    r = await R.call("live_slide", { code: c, secret: sec, index: 0, hash: "gone", image: PIC("X") });
    check("a picture for a slide no longer in the deck is refused", r.isError && r.out.error === "stale_slide");
    r = await R.call("live_slide", { code: c, secret: sec, index: 0, hash: "new", image: "" });
    check("an empty picture is refused", r.isError && r.out.error === "bad_image");
    const k0 = await R.state(c); r = await R.call("live_show", { code: c, secret: sec, index: 2 }); const k1 = await R.state(c);
    check("asked to show the slide it is already on, the relay counts that as sent again and tells the screens", r.out.cur === 2 && k1.cur === 2 && k1.kick === (k0.kick || 0) + 1 && k1.ver === k0.ver + 1);
    r = await R.call("live_show", { code: c, secret: sec, index: 1 }); const k2 = await R.state(c); await R.call("live_show", { code: c, secret: sec, index: 2 });
    check("moving to another slide is not a resend", k2.cur === 1 && k2.kick === k1.kick && (await R.state(c)).kick === k1.kick);
    const v0 = (await R.state(c)).ver; await open(["new", "a", "b", "c"], { index: 2 });
    check("looking in on a link that is as it should be tells the viewers nothing", (await R.state(c)).ver === v0);
    r = await R.call("live_open", { code: c, secret: "ffffffffffffffffffffffffffffffff", hashes: ["z"] });
    check("another sermon cannot take the link", r.isError && r.out.error === "link_taken");
    R.restart(); s = await R.state(c);
    check("the relay restarted, and everything is still there", s.live && s.hashes.join() === ",a,b,c" && s.cur === 2);
    await R.call("live_close", { code: c, secret: sec }); s = await R.state(c);
    check("closed: not live, pictures gone, and the count carries on", !s.live && s.count === 0 && s.ver > v0 && (await R.get(`/v/${c}/img/1?h=a`)).status === 404);
    // a link opened while pictures were still kept by slide number
    const db = new DatabaseSync(":memory:"); R.dbs.set("old-room", db);
    db.exec("CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT); CREATE TABLE slides (idx INTEGER PRIMARY KEY, hash TEXT, img BLOB)");
    db.prepare("INSERT INTO slides VALUES (0, 'p', ?), (1, 'q', ?)").run(Buffer.from(PIC("P"), "base64"), Buffer.from(PIC("Q"), "base64"));
    db.prepare("INSERT INTO meta VALUES ('secret', ?), ('hashes', ?), ('cur', '7')").run(JSON.stringify(require("crypto").createHash("sha256").update(sec).digest("hex")), JSON.stringify(["p", "q2"]));
    s = await R.state("old-room");
    check("a link from before this change keeps its pictures, and shows only the ones that still match", s.live && s.hashes.join() === "p," && s.cur === 1 && (await picText(R, "old-room", 0)).startsWith("JPEG P"));
  }

  console.log("\nThe viewer");
  if (!OLD) {
    const c = "room-two", open = (hashes, extra) => R.call("live_open", { code: c, secret: sec, title: "T", hashes, ...extra }), slide = (h, t) => R.call("live_slide", { code: c, secret: sec, index: 0, hash: h, image: PIC(t || h) }), show = i => R.call("live_show", { code: c, secret: sec, index: i });
    const V = viewer(R, c); await V.settle();
    check("before anything is started: " + JSON.stringify(V.see().text), V.see().text === "This link is not live");
    await open(["h0", "h1", "h2", "h3", "h4"]); await V.settle();
    check("started, no pictures yet: it says so, and never 'Loading' " + JSON.stringify(V.see().text), V.see().text === "Getting the slides ready" && !V.see().pic);
    await slide("h0"); await V.settle();
    check("the first picture arrives and takes the screen " + V.see().pic, V.see().pic === `/v/${c}/img/0?h=h0` && !V.see().text);
    await show(3); await V.settle();
    check("moved to a slide whose picture has not come: the screen keeps the slide it has, with no words over it", V.see().pic === `/v/${c}/img/0?h=h0` && !V.see().text);
    await slide("h3"); await V.settle();
    check("and changes the moment that picture lands", V.see().pic === `/v/${c}/img/3?h=h3` && !V.see().text);
    // the slide on screen is edited
    await open(["h0", "h1", "h2", "h3b", "h4"]); await V.settle();
    check("the slide on screen is edited: the old one stays up", V.see().pic === `/v/${c}/img/3?h=h3` && !V.see().text);
    await slide("h3b"); await V.settle();
    check("until the new one is ready", V.see().pic === `/v/${c}/img/3?h=h3b`);
    // a picture that fails to load
    V.net.badPics = 3; await slide("h1"); await show(1); await V.settle();
    check("a picture that fails to load leaves the last slide showing", V.see().pic === `/v/${c}/img/3?h=h3b` && !V.see().text);
    await V.advance(9000);
    check("and is asked for again until it comes", V.see().pic === `/v/${c}/img/1?h=h1`);
    // the stream goes quiet without an error
    V.net.silent = true; await slide("h2"); await show(2); await V.settle();
    check("the stream goes quiet (no error, no news): for the moment the viewer knows nothing", V.see().pic === `/v/${c}/img/1?h=h1`);
    const before = V.net.es.length; await V.advance(31000);
    check("but it notices the silence, asks the relay directly, and catches up", V.see().pic === `/v/${c}/img/2?h=h2` && V.net.es.length > before);
    V.net.silent = false; await V.advance(6000);
    // a change missed on a stream that still beats
    V.net.silent = true; await slide("h4"); await show(4); await V.settle(); V.net.silent = false;
    check("a change is lost on the way", V.see().pic === `/v/${c}/img/2?h=h2`);
    pings.forEach(f => f()); await V.settle();
    check("the next beat from the relay shows it was missed, and it is fetched", V.see().pic === `/v/${c}/img/4?h=h4`);
    // the network drops entirely, then comes back
    V.net.down = true; R.rooms.get(c).clients.forEach(wr => R.rooms.get(c).drop(wr)); await V.settle(); await show(0); await V.advance(8000);
    check("the network is down: the screen holds what it has", V.see().pic === `/v/${c}/img/4?h=h4` && !V.see().text);
    V.net.down = false; await V.advance(8000);
    check("and when it comes back the viewer is on the right slide again", V.see().pic === `/v/${c}/img/0?h=h0`);
    // sent again from the pulpit
    const loads0 = V.net.loads.length, es0 = V.net.es.length; await show(0); await V.settle(); await V.advance(50);
    check("the same slide is sent again: the screen fetches its picture afresh, and leaves its stream alone", V.see().pic === `/v/${c}/img/0?h=h0` && !V.see().text && V.net.loads.slice(loads0).includes(`/v/${c}/img/0?h=h0`) && V.net.es.length === es0);
    await show(1); await V.settle();
    check("and goes on following", V.see().pic === `/v/${c}/img/1?h=h1`);
    // a stream newly opened that never says anything (some browsers and networks do this) is not waited on
    V.net.silent = true; V.w.dispatchEvent(new V.w.Event("online")); await V.settle(); await show(2); await V.advance(4600);
    check("a stream just opened that stays silent: within five seconds the screen is asking the relay directly, and follows", V.see().pic === `/v/${c}/img/2?h=h2`);
    V.net.silent = false; await V.advance(27000); await show(0); await V.settle(); await V.advance(1600);
    check("and back on its stream once one speaks", V.see().pic === `/v/${c}/img/0?h=h0`);
    // a slide the screen draws itself, whose drawing fails
    await open(["h0", "h1", "h2", "h3b", "bad"]); await R.call("live_slide", { code: c, secret: sec, index: 4, hash: "bad", image: PIC("bad"), data: JSON.stringify({ kind: "ctx", f: [{ k: "1:1", h: "A line" }], nav: { rows: [null, null] } }) });
    await show(4); await V.settle(); await V.advance(100);
    check("a slide the screen draws itself fails to draw: its picture is shown, not the slide before left standing " + JSON.stringify(V.see()), V.see().pic === `/v/${c}/img/4?h=bad` && !V.see().drawn && !V.see().text);
    await R.call("live_close", { code: c, secret: sec }); await V.settle(); await V.advance(4000);
    check("stopped: the picture comes down " + JSON.stringify(V.see().text), V.see().text === "This link is not live" && !V.see().pic);
    await open(["k0", "k1"]); await V.advance(3000); await slide("k0"); await V.advance(3000);
    check("and the same screen follows the next service without being touched", V.see().pic === `/v/${c}/img/0?h=k0` && !V.see().text);
    check("no errors in the viewer " + JSON.stringify(V.errs), !V.errs.length);
    V.w.close();
  }

  console.log("\nPulpit Binder, the relay, and a screen together");
  {
    const A = app(R); await sleep(900); const w = A.w; Object.assign(w.LIVE_T, FAST);
    w.eval(DECK(8)); w.setView("present"); await sleep(150);
    const code = w.liveLink().code, V = viewer(R, code); await V.settle();
    const onScreen = async () => { await V.settle(); const m = V.see().pic.match(/img\/(\d+)\?h=(.+)$/); return m ? +m[1] : -1; };
    const allUp = async () => (await R.state(code)).hashes.every(Boolean);
    const calls = t => A.net.log.filter(x => x.tool === t).length, goSlide = i => w.go(w.steps.findIndex(s => s.slide === i));   // Next walks steps, which are not numbered as the slides are

    // 1. the failure that used to end it: one call fails while the slides are going up
    let n = 0; A.net.rule = (tool) => tool === "live_slide" && ++n === 3 ? { code: "server_unavailable", message: "upstream timed out", retryable: true } : null;
    await w.liveStart();
    check("one failed call while preparing no longer strands the rest: every slide arrives", await until(allUp) && n >= 9);
    check("and the screen is on the first slide", await until(async () => (await onScreen()) === 0));
    check("with nothing left to say in the app: " + JSON.stringify(w.document.querySelector("#lv-state").textContent), /All 8 slides ready, showing slide 1/.test(w.document.querySelector("#lv-state").textContent) && w.document.querySelector("#btn-live").textContent === "Live view on");
    check("each picture is its own slide's", (await picText(R, code, 5)).includes("Sample slide number 5") && (await picText(R, code, 0)).includes("Sample slide number 0"));
    A.net.rule = null;

    // 2. start again from nothing, and go straight to a slide near the end while the deck is still going up
    await w.liveStop(); await V.advance(3000);
    check("stopped: the screen says so", V.see().text === "This link is not live");
    A.net.log.length = 0; let slow = true; A.net.rule = () => { return null; };
    const realCall = R.call; R.call = async (tool, args) => { if (slow && tool === "live_slide") await sleep(40); return realCall(tool, args); };
    await w.liveStart(); await until(() => calls("live_slide") >= 1); goSlide(6);
    let ahead = false, words = false, had = false; const watch = realSI(async () => { const s = await R.state(code); if (s.cur === 6 && !s.hashes[6]) ahead = true; if (V.see().pic) had = true; else if (had && V.see().text) words = true; }, 5);
    check("he jumps to slide 7 while the deck is still going up: it reaches the screen", await until(async () => (await onScreen()) === 6));
    const order = A.net.log.filter(x => x.tool === "live_slide").map(x => x.index);
    check("because its picture went ahead of the others: sent " + order.join(","), order.indexOf(6) >= 0 && order.indexOf(6) <= 2);
    check(`the relay was told where he is at once, before that picture had arrived (${ahead}), and the screen showed no words meanwhile (${!words})`, ahead && !words);
    check("the rest still arrive", await until(allUp)); clearInterval(watch); slow = false; R.call = realCall;

    // 3. a call that is never answered
    A.net.log.length = 0; let hung = 0; A.net.rule = tool => tool === "live_show" && !hung++ ? "hang" : null;
    goSlide(2);
    check("a call that is never answered is given up on, and the screen still moves", await until(async () => (await onScreen()) === 2) && hung >= 1 && !w.lv.showing);   // the next call that moves the screen, a show or a look-in, carries it
    A.net.rule = null;

    // 4. the relay loses everything behind the app's back
    await R.call("live_close", { code, secret: w.liveLink().secret }); await V.advance(3000);
    check("the link is closed from somewhere else", V.see().text === "This link is not live");
    check("the app notices on its own and puts everything back", await until(async () => { await V.advance(2500); return (await allUp()) && (await onScreen()) === 2; }, 6000));

    // 5. a slide is edited while it is on the screen
    w.eval("S.slides[2].text = 'Sample slide two, reworded'; deckEdited()");
    check("the slide on screen is reworded: the screen shows the new one", await until(async () => (await onScreen()) === 2 && (await picText(R, code, 2)).includes("reworded")));
    check("without the old one ever leaving the screen for words", !V.see().text);

    // 6. a slide added at the front
    await until(async () => !w.lv.running && (await allUp())); A.net.log.length = 0;
    w.eval("S.slides.unshift({ theme: S.slides[0].theme, notes: '', body: [], made: 'statement', title: 'new', text: 'A slide added at the front' }); deckEdited()");
    check("a slide is added at the front: everything is in place again", await until(async () => (await R.state(code)).count === 9 && (await allUp()) && !w.lv.running));
    check("having sent one picture, not nine: " + calls("live_slide"), calls("live_slide") === 1);
    goSlide(4); check("and Next still lands on the right slide", await until(async () => (await onScreen()) === 4 && (await picText(R, code, 4)).includes("Sample slide number 3")));

    // 7. one slide cannot be drawn
    w.__badDraw = t => /stubborn/.test(t); w.eval("S.slides[6].text = 'A stubborn slide'; deckEdited()");
    check("a slide that cannot be drawn is named in the app", await until(() => /Slide 7 has not reached the screen yet/.test(w.document.querySelector("#lv-state").textContent)) && w.document.querySelector("#btn-live").textContent === "Live view trouble" && w.document.querySelector("#btn-live").classList.contains("err"));
    w.eval("S.slides[7].text = 'Another change, made meanwhile'; deckEdited()");
    check("while the slides around it still go up", await until(async () => (await picText(R, code, 7)).includes("made meanwhile")));
    goSlide(6); await sleep(200);
    check("going to it leaves the screen on the slide before, not on words", (await onScreen()) === 4 && !V.see().text);
    w.__badDraw = () => false;
    check("and once it can be drawn it goes up and shows, with the trouble cleared", await until(async () => (await onScreen()) === 6) && await until(() => w.document.querySelector("#btn-live").textContent === "Live view on"));

    // 8. the connector needs him: no hammering, and it picks up when he acts
    await until(() => !w.lv.running); A.net.rule = () => ({ code: "needs_reauth", message: "token expired" }); A.net.log.length = 0;
    w.eval("S.slides[1].text = 'One more change'; deckEdited()");
    check("the connector needs connecting again: the app says what to do", await until(() => /connected again/.test(w.document.querySelector("#lv-state").textContent)));
    const quiet = A.net.log.length; await sleep(700);
    check("and does not hammer at it meanwhile (" + (A.net.log.length - quiet) + " calls in the next while)", A.net.log.length - quiet === 0);
    A.net.rule = null; goSlide(1);
    check("once it is connected again, the next thing he does carries on", await until(async () => (await onScreen()) === 1 && (await picText(R, code, 1)).includes("One more change")));

    // 8b. Resend slide
    await until(() => !w.lv.running && !w.lv.showing); goSlide(3); await until(async () => (await onScreen()) === 3);
    await R.call("live_show", { code, secret: w.liveLink().secret, index: 0 });   // something moves the relay behind the app's back
    check("the relay is moved to another slide behind the app's back: the screen is wrong, and the app does not know", await until(async () => (await onScreen()) === 0) && w.lv.shown === 3);
    check("the Resend button is there while the live view is on", !w.document.querySelector("#btn-resend").hidden);
    w.document.querySelector("#btn-resend").click();
    check("Resend slide puts the screen back on the slide he is on", await until(async () => (await onScreen()) === 3) && await until(() => !w.lv.resending));
    check("and says so " + JSON.stringify(w.document.querySelector("#toast").textContent), /The live view is on slide 4/.test(w.document.querySelector("#toast").textContent));
    const st0 = await R.state(code), es1 = V.net.es.length, d0 = w.__draws.length; await until(() => !w.lv.running); A.net.log.length = 0;
    w.liveResend(); w.liveResend(); w.liveResend(); await until(() => !w.lv.resending); await sleep(150); const st1 = await R.state(code);
    check("pressed three times when nothing is wrong: one small question to the relay, nothing drawn, nothing sent to the screens " + JSON.stringify(A.net.log.map(x => x.tool)), A.net.log.filter(x => x.tool === "live_open").length <= 2 && !A.net.log.some(x => x.tool === "live_slide" || x.tool === "live_show") && st1.ver === st0.ver && st1.kick === st0.kick && V.net.es.length === es1 && w.__draws.length === d0);
    goSlide(4); check("and the next slide goes through at once", await until(async () => (await onScreen()) === 4)); goSlide(3); await until(async () => (await onScreen()) === 3);
    // 8c. a slide whose picture cannot be sent does not keep the relay on the slide before
    await until(() => !w.lv.running); w.__badDraw = t => /unsendable/.test(t); w.eval("S.slides[5].text = 'An unsendable slide'; deckEdited()"); await sleep(150); goSlide(5);
    check("a slide whose picture cannot be made: the relay is on it all the same, and the screen keeps the last good slide", await until(async () => (await R.state(code)).cur === 5 && !(await R.state(code)).hashes[5]) && (await onScreen()) === 3 && !V.see().text);
    w.__badDraw = () => false; w.liveResend();
    check("once it can be made, Resend brings it straight to the screen", await until(async () => (await onScreen()) === 5));
    await until(() => !w.lv.running && w.document.querySelector("#btn-live").textContent === "Live view on");

    // 9. another sermon is opened while live, on a link made for the first
    const first = w.S; const other = w.blank(); other.meta.title = "Another"; w.store.put(other); w.openRec(other); await sleep(100);
    check("another sermon is opened: the live view stops here rather than send its slides to the wrong link", !w.lv.on && w.document.querySelector("#btn-live").textContent === "Share live view");
    check("and the first sermon's link is left as it was", (await R.state(code)).live && (await onScreen()) === 5);

    // 10. a link of his own carries on with whichever sermon is open
    w.openRec(first); await sleep(50);
    w.settings.live = { code: "bridge-creek", secret: "abcdefabcdefabcdefabcdefabcdefab" }; w.saveSettings();
    const V2 = viewer(R, "bridge-creek"); await V2.settle(); const on2 = async () => { await V2.settle(); const m = V2.see().pic.match(/img\/(\d+)/); return m ? +m[1] : -1; };
    w.setView("present"); goSlide(7); await w.liveStart();
    check("on a link of his own, started on slide 8 of nine", await until(async () => (await on2()) === 7));
    w.eval(`(() => { const r = blank(); r.meta.title = 'A shorter sermon'; r.slides = Array.from({ length: 3 }, (_, i) => ({ theme: S.slides[0].theme, notes: '', body: [], made: 'statement', title: 'n' + i, text: 'Shorter sermon slide ' + i })); store.put(r); openRec(r); })()`); w.setView("present");
    check("a shorter sermon is opened on the same link: the screen goes to its first slide, not a slide that is not there", await until(async () => { const s = await R.state("bridge-creek"); return s.count === 3 && s.hashes.every(Boolean) && (await on2()) === 0 && (await picText(R, "bridge-creek", 0)).includes("Shorter sermon slide 0"); }));
    check("with no words on the screen", !V2.see().text);
    await w.liveStop();

    // 11. the relay cannot be reached at the moment he starts
    let down = 3; A.net.rule = () => down-- > 0 ? { code: "server_unavailable", message: "upstream unreachable", retryable: true } : null;
    await w.liveStart();
    check("the relay cannot be reached as he starts: the live view stays on and keeps trying", w.lv.on && /could not be reached/.test(w.document.querySelector("#lv-state").textContent));
    check("and gets going by itself when the relay answers", await until(async () => { await V2.advance(2500); const s = await R.state("bridge-creek"); return s.live && s.hashes.every(Boolean) && (await on2()) === 0; }));   // the screen's stream was ended by the stop, and it opens again on its own
    A.net.rule = null; await w.liveStop();

    // 12. one picture that will not go through must not keep the others waiting
    A.net.rule = (tool, input) => tool === "live_slide" && input.index === 0 ? "hang" : null;
    await w.liveStart();
    check("the first slide's picture will not go through: the other slides still arrive", await until(async () => { const s = await R.state("bridge-creek"); return !s.hashes[0] && s.hashes[1] && s.hashes[2]; }, 6000));
    check("and the app says there is trouble", w.document.querySelector("#btn-live").textContent === "Live view trouble");
    A.net.rule = null;
    check("when it does go through, the trouble clears", await until(async () => (await R.state("bridge-creek")).hashes.every(Boolean) && w.document.querySelector("#btn-live").textContent === "Live view on", 6000));
    await w.liveStop();

    // 13. a link name someone else is using
    await R.call("live_open", { code: "bridge-creek", secret: "99999999999999999999999999999999", hashes: ["x"] });
    await w.liveStart(); await sleep(100);
    A.net.log.length = 0; w.liveResend(); await sleep(60);
    check("with the live view off, Resend is hidden and does nothing", w.document.querySelector("#btn-resend").hidden && A.net.log.length === 0);
    check("a link name already in use: the live view does not start, and says why", !w.lv.on && /already in use/.test(w.document.querySelector("#lv-state").textContent) && w.document.querySelector("#btn-live").textContent === "Share live view");

    check("no errors in the app " + JSON.stringify(A.errs.slice(0, 3)), !A.errs.length);
    check("no errors in the viewers " + JSON.stringify([...V.errs, ...V2.errs].slice(0, 3)), !V.errs.length && !V2.errs.length);
  }
  console.log(ok ? "\nALL OK" : "\nFAILED"); process.exit(ok ? 0 : 1);
})().catch(e => { console.error(e); process.exit(1); });
