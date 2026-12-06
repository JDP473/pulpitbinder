// Pulpit Live relay: one Cloudflare Worker plus one Durable Object per live link.
// Pulpit Binder (a Claude page, which cannot fetch) pushes slide pictures through the MCP endpoint;
// projector screens and OBS open the viewer link. Nothing from a sermon is stored in this repo.
// It also posts sermons to his Ghost blog (ghost_check, ghost_post). The Ghost Admin API key lives only in the
// Worker secret GHOST_ADMIN_KEY ("id:secret" from Ghost, Settings, Integrations); GHOST_URL defaults to the blog.
const CODE = /^[a-z0-9][a-z0-9-]{2,31}$/;   // a link made at random, or one a person named in Settings
const J = (o, s = 200, h = {}) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json", "cache-control": "no-store", ...h } });
const sha = async t => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t)))].map(b => b.toString(16).padStart(2, "0")).join("");
const same = (a, b) => { a = String(a); b = String(b); let d = a.length ^ b.length; for (let i = 0; i < Math.max(a.length, b.length); i++) d |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0); return d === 0; };

const TOOLS = [
  { name: "live_open", description: "Start or refresh a live link. Returns which slide numbers still need a picture.", inputSchema: { type: "object", properties: { code: { type: "string" }, secret: { type: "string" }, title: { type: "string" }, hashes: { type: "array", items: { type: "string" }, description: "One fingerprint per slide" }, index: { type: "integer", description: "Optional: the slide he is on now" } }, required: ["code", "secret", "hashes"] } },
  { name: "live_slide", description: "Store one slide picture (base64 JPEG).", inputSchema: { type: "object", properties: { code: { type: "string" }, secret: { type: "string" }, index: { type: "integer" }, hash: { type: "string" }, image: { type: "string" }, data: { type: "string", description: "Optional JSON for a slide the viewer draws and animates itself" } }, required: ["code", "secret", "index", "hash", "image"] } },
  { name: "live_show", description: "Show this slide on every viewer.", inputSchema: { type: "object", properties: { code: { type: "string" }, secret: { type: "string" }, index: { type: "integer" } }, required: ["code", "secret", "index"] } },
  { name: "live_close", description: "End the link and delete its pictures.", inputSchema: { type: "object", properties: { code: { type: "string" }, secret: { type: "string" } }, required: ["code", "secret"] } },
  { name: "ghost_check", description: "Say whether the Ghost blog is set up, and return its title and address.", inputSchema: { type: "object", properties: {} } },
  { name: "ghost_post", description: "Create a post on the Ghost blog, or update one already posted (pass its id). Returns the post's id, url, and status.", inputSchema: { type: "object", properties: {
    id: { type: "string", description: "The post's id, to update a post made earlier" },
    title: { type: "string" }, html: { type: "string", description: "The post body as HTML" },
    excerpt: { type: "string" }, tags: { type: "array", items: { type: "string" } },
    status: { type: "string", enum: ["draft", "published"] },
    feature_image: { type: "string", description: "Optional header picture, base64 JPEG or PNG" } }, required: ["title", "html"] } },
];
const GHOST_TOOLS = new Set(["ghost_check", "ghost_post"]);

export default {
  async fetch(req, env) {
    const u = new URL(req.url); const p = u.pathname.split("/").filter(Boolean);
    if (!p.length) return new Response("Pulpit Live", { headers: { "content-type": "text/plain" } });
    if (p[0] === "mcp") return mcp(req, env, p[1] || "");
    if (p[0] === "v" && CODE.test(p[1] || "")) {
      const stub = env.ROOM.get(env.ROOM.idFromName(p[1]));
      if (!p[2]) return new Response(VIEWER, { headers: { "content-type": "text/html; charset=utf-8", "content-security-policy": "frame-ancestors *", "cache-control": "no-store", "referrer-policy": "no-referrer" } });
      return stub.fetch(new Request("https://room/" + p.slice(2).join("/") + u.search, { method: "GET" }));
    }
    return new Response("Not found", { status: 404 });
  },
};

async function mcp(req, env, token) {
  if (!env.MCP_TOKEN || !same(token, env.MCP_TOKEN)) return new Response("Not found", { status: 404 });
  if (req.method !== "POST") return new Response("POST only", { status: 405 });
  let body; try { body = await req.json(); } catch { return J({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }, 400); }
  const one = async m => {
    const id = m.id; const ok = result => ({ jsonrpc: "2.0", id, result }); const bad = (code, message) => ({ jsonrpc: "2.0", id, error: { code, message } });
    if (id === undefined) return null;
    switch (m.method) {
      case "initialize": return ok({ protocolVersion: (m.params && m.params.protocolVersion) || "2025-03-26", capabilities: { tools: {} }, serverInfo: { name: "Pulpit Live", version: "1.0.0" } });
      case "ping": return ok({});
      case "tools/list": return ok({ tools: TOOLS });
      case "tools/call": {
        const name = m.params && m.params.name, a = (m.params && m.params.arguments) || {};
        if (!TOOLS.some(t => t.name === name)) return bad(-32602, "Unknown tool");
        if (GHOST_TOOLS.has(name)) { const out = await ghost(env, name, a).catch(e => ({ error: "ghost_failed", message: String(e && e.message || e).slice(0, 300) })); return ok({ isError: !!out.error, content: [{ type: "text", text: JSON.stringify(out) }] }); }
        if (!CODE.test(a.code || "") || typeof a.secret !== "string" || a.secret.length < 16) return ok({ isError: true, content: [{ type: "text", text: JSON.stringify({ error: "bad_code_or_secret" }) }] });
        const r = await env.ROOM.get(env.ROOM.idFromName(a.code)).fetch("https://room/rpc", { method: "POST", body: JSON.stringify({ op: name.slice(5), ...a }) });
        const out = await r.json();
        return ok({ isError: !r.ok, content: [{ type: "text", text: JSON.stringify(out) }] });
      }
      default: return bad(-32601, "Method not found");
    }
  };
  if (Array.isArray(body)) { const rs = (await Promise.all(body.map(one))).filter(Boolean); return rs.length ? J(rs) : new Response(null, { status: 202 }); }
  const r = await one(body); return r ? J(r) : new Response(null, { status: 202 });
}

/* ---------- Ghost blog ---------- */
const b64url = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
const b64urlStr = s => b64url(new TextEncoder().encode(s));
async function ghostToken(key) {
  const [id, secret] = String(key || "").split(":");
  if (!id || !/^[0-9a-f]{32,}$/i.test(secret || "")) throw new Error("GHOST_ADMIN_KEY should look like id:secret");
  const raw = new Uint8Array(secret.match(/../g).map(h => parseInt(h, 16)));
  const k = await crypto.subtle.importKey("raw", raw, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const now = Math.floor(Date.now() / 1000);
  const data = b64urlStr(JSON.stringify({ alg: "HS256", typ: "JWT", kid: id })) + "." + b64urlStr(JSON.stringify({ iat: now, exp: now + 300, aud: "/admin/" }));
  return data + "." + b64url(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(data)));
}
async function ghostApi(env, method, path, body, isForm) {
  const base = String(env.GHOST_URL || "https://blog.pettijohn.me").replace(/\/+$/, "");
  const r = await fetch(base + "/ghost/api/admin/" + path, { method, headers: { authorization: "Ghost " + await ghostToken(env.GHOST_ADMIN_KEY), "accept-version": "v5.0", ...(isForm ? {} : { "content-type": "application/json" }) }, body: isForm ? body : body ? JSON.stringify(body) : undefined });
  const t = await r.text(); let j = {}; try { j = JSON.parse(t); } catch {}
  if (!r.ok) { const e = (j.errors && j.errors[0]) || {}; throw new Error(`Ghost said ${r.status}: ${e.message || t.slice(0, 160)}${e.context ? " (" + e.context + ")" : ""}`); }
  return j;
}
async function ghost(env, name, a) {
  if (!env.GHOST_ADMIN_KEY) return { error: "not_set_up", message: "Add the GHOST_ADMIN_KEY secret to the pulpit-live Worker." };
  if (name === "ghost_check") { const j = await ghostApi(env, "GET", "site/"); const s = j.site || {}; return { ok: true, title: s.title || "", url: s.url || "" }; }
  const title = String(a.title || "").slice(0, 255).trim(), html = String(a.html || "");
  if (!title || !html) return { error: "missing_title_or_text" };
  if (html.length > 2000000) return { error: "too_long" };
  const post = { title, html }; if (a.status === "published" || a.status === "draft") post.status = a.status;   // an update without a status keeps the post as it is
  if (typeof a.excerpt === "string") post.custom_excerpt = a.excerpt.slice(0, 300);
  if (Array.isArray(a.tags)) post.tags = [...new Set(a.tags.map(t => String(t).trim().slice(0, 190)).filter(Boolean))].slice(0, 20).map(name => ({ name }));
  if (typeof a.feature_image === "string" && a.feature_image.length > 100) {
    if (a.feature_image.length > 8000000) return { error: "image_too_large" };
    const bin = Uint8Array.from(atob(a.feature_image.replace(/^data:[^,]+,/, "")), c => c.charCodeAt(0));
    const png = bin[0] === 0x89, fd = new FormData();
    fd.append("file", new Blob([bin], { type: png ? "image/png" : "image/jpeg" }), png ? "sermon.png" : "sermon.jpg"); fd.append("purpose", "image");
    const up = await ghostApi(env, "POST", "images/upload/", fd, true); post.feature_image = up.images && up.images[0] && up.images[0].url;
  }
  let j;
  if (a.id && /^[0-9a-f]{24}$/.test(String(a.id))) {
    let cur = null; try { cur = (await ghostApi(env, "GET", `posts/${a.id}/?fields=id,updated_at`)).posts[0]; } catch (e) { if (!/ 404:/.test(e.message)) throw e; }
    if (cur) j = await ghostApi(env, "PUT", `posts/${a.id}/?source=html`, { posts: [{ ...post, updated_at: cur.updated_at }] });
  }
  if (!j) j = await ghostApi(env, "POST", "posts/?source=html", { posts: [{ status: "draft", ...post }] });
  const p = j.posts[0]; return { ok: true, id: p.id, url: p.url, status: p.status, slug: p.slug, updated_at: p.updated_at };
}

export class Room {
  constructor(state, env) {
    this.sql = state.storage.sql; this.clients = new Set(); this.ping = null;
    this.sql.exec("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)");
    // Pictures are kept by fingerprint, not by slide number. A slide that moves, or has one added ahead of it, is not sent
    // again, and a picture can never be handed out under the fingerprint of a different slide.
    this.sql.exec("CREATE TABLE IF NOT EXISTS pics (hash TEXT PRIMARY KEY, img BLOB, data TEXT)");
    try { this.sql.exec("ALTER TABLE slides ADD COLUMN data TEXT"); } catch {}   // links opened before slides carried data
    try { this.sql.exec("INSERT OR IGNORE INTO pics (hash, img, data) SELECT hash, img, data FROM slides"); this.sql.exec("DROP TABLE slides"); } catch {}   // and before pictures were kept by fingerprint
  }
  get(k, d = null) { const r = this.sql.exec("SELECT v FROM meta WHERE k=?", k).toArray(); return r.length ? JSON.parse(r[0].v) : d; }
  set(k, v) { this.sql.exec("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", k, JSON.stringify(v)); }
  // What every viewer is told. A slide's fingerprint is given only once its own picture is here, and the slide on screen is
  // always one of the slides there are.
  view() {
    const hashes = this.get("hashes", []); const rows = this.sql.exec("SELECT hash, data IS NOT NULL AS d FROM pics").toArray();
    const have = new Set(rows.map(r => r.hash)), drawn = new Set(rows.filter(r => r.d).map(r => r.hash)), dyn = [];
    hashes.forEach((h, i) => { if (drawn.has(h)) dyn.push(i); });
    return { live: !!this.get("secret"), title: this.get("title", ""), cur: Math.max(0, Math.min(this.get("cur", 0) | 0, hashes.length - 1)), count: hashes.length, hashes: hashes.map(h => have.has(h) ? h : ""), dyn, ver: this.get("ver", 0), kick: this.get("kick", 0) };
  }
  drop(w) { this.clients.delete(w); try { w.close().catch(() => {}); } catch {} }
  send(text) { const b = new TextEncoder().encode(text); for (const w of [...this.clients]) { try { w.write(b).catch(() => this.drop(w)); } catch { this.drop(w); } } }
  push() { this.set("ver", this.get("ver", 0) + 1); this.send("data: " + JSON.stringify(this.view()) + "\n\n"); }
  async fetch(req) {
    const u = new URL(req.url); const p = u.pathname.split("/").filter(Boolean);
    if (p[0] === "rpc") return this.rpc(await req.json());
    if (p[0] === "state") return J(this.view());
    if (p[0] === "img" || p[0] === "data") {
      // The viewer asks for a slide by number and fingerprint, and is given the picture with that fingerprint or nothing.
      // Only an answer that was asked for by fingerprint may be kept by the browser.
      const want = u.searchParams.get("h"), h = want || this.get("hashes", [])[parseInt(p[1], 10)] || "";
      const r = h ? this.sql.exec("SELECT img, data FROM pics WHERE hash=?", h).toArray() : [];
      if (!r.length || (p[0] === "data" && !r[0].data)) return new Response("Not found", { status: 404, headers: { "cache-control": "no-store" } });
      const keep = { "cache-control": want ? "public, max-age=31536000, immutable" : "no-store", etag: '"' + h + '"' };
      return p[0] === "img" ? new Response(r[0].img, { headers: { "content-type": "image/jpeg", ...keep } }) : new Response(r[0].data, { headers: { "content-type": "application/json", ...keep } });
    }
    if (p[0] === "events") {
      const { readable, writable } = new TransformStream(); const w = writable.getWriter();
      this.clients.add(w); w.write(new TextEncoder().encode("retry: 2000\ndata: " + JSON.stringify(this.view()) + "\n\n")).catch(() => this.drop(w));
      // A beat every ten seconds, carrying the state's number: a viewer that stops hearing it opens the stream again, and one
      // that missed a change sees the number has moved on and asks for the state.
      if (!this.ping) this.ping = setInterval(() => { if (!this.clients.size) { clearInterval(this.ping); this.ping = null; return; } this.send("event: ping\ndata: " + this.get("ver", 0) + "\n\n"); }, 10000);
      req.signal && req.signal.addEventListener("abort", () => this.drop(w));
      return new Response(readable, { headers: { "content-type": "text/event-stream", "cache-control": "no-store", "x-accel-buffering": "no" } });
    }
    return new Response("Not found", { status: 404 });
  }
  async rpc(m) {
    const h = await sha(m.secret); const have = this.get("secret");
    if (m.op === "open") { if (have && !same(have, h)) return J({ error: "link_taken" }, 403); if (!have) this.set("secret", h); }
    else if (!have || !same(have, h)) return J({ error: "not_open_or_wrong_secret" }, 403);
    if (m.op === "open") {
      const hashes = (Array.isArray(m.hashes) ? m.hashes : []).slice(0, 400).map(x => String(x).slice(0, 40)), title = String(m.title || "").slice(0, 120);
      // the slide he is on comes along with the list, so the screen is never pointed at a slide of the old order
      const cur = Math.max(0, Math.min(Number.isInteger(m.index) ? m.index : this.get("cur", 0) | 0, hashes.length - 1));
      let changed = !have || title !== this.get("title", "") || cur !== this.get("cur", 0) || JSON.stringify(hashes) !== JSON.stringify(this.get("hashes", []));
      this.set("hashes", hashes); this.set("title", title); this.set("cur", cur);
      const wanted = new Set(hashes), stored = new Set();
      for (const r of this.sql.exec("SELECT hash FROM pics").toArray()) { if (wanted.has(r.hash)) stored.add(r.hash); else { this.sql.exec("DELETE FROM pics WHERE hash=?", r.hash); changed = true; } }
      const needs = [], asked = new Set(); hashes.forEach((x, i) => { if (!stored.has(x) && !asked.has(x)) { asked.add(x); needs.push(i); } });   // one picture serves every slide that looks the same
      if (changed) this.push();   // looking in on a link that is as it should be disturbs no one
      return J({ ok: true, needs, count: hashes.length, cur, by: "hash" });
    }
    if (m.op === "slide") {
      const hashes = this.get("hashes", []); const x = String(m.hash);
      if (!x || hashes.indexOf(x) < 0) return J({ error: "stale_slide" }, 409);
      if (typeof m.image !== "string" || m.image.length > 1500000) return J({ error: "image_too_large" }, 413);
      let bin; try { bin = Uint8Array.from(atob(m.image), c => c.charCodeAt(0)); } catch { return J({ error: "bad_image" }, 400); }
      if (bin.length < 16) return J({ error: "bad_image" }, 400);
      let data = null; if (typeof m.data === "string" && m.data.length <= 100000) { try { JSON.parse(m.data); data = m.data; } catch {} }
      this.sql.exec("INSERT OR REPLACE INTO pics (hash, img, data) VALUES (?, ?, ?)", x, bin, data);
      this.push(); return J({ ok: true });
    }
    if (m.op === "show") {
      // Every screen is told, each time. Asked for the slide it is already on, the relay takes that as "send it again": the
      // number it counts up tells each screen to forget what it has drawn and draw the slide afresh.
      const cur = Math.max(0, Math.min(m.index | 0, this.get("hashes", []).length - 1));
      if (cur === this.get("cur", 0)) this.set("kick", this.get("kick", 0) + 1); else this.set("cur", cur);
      this.push(); return J({ ok: true, cur });
    }
    if (m.op === "close") {
      const ver = this.get("ver", 0); this.sql.exec("DELETE FROM pics"); this.sql.exec("DELETE FROM meta"); this.set("ver", ver); this.push();   // the count goes on, so a viewer can tell this state from an older one
      for (const w of [...this.clients]) this.drop(w); return J({ ok: true });
    }
    return J({ error: "unknown_op" }, 400);
  }
}

const VIEWER = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Live slides</title>
<style>html,body{margin:0;height:100%;overflow:hidden;background:var(--bg,#000);cursor:none}#st{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;font:20px/1.4 system-ui,sans-serif;color:#8b8478;text-align:center;padding:24px}
img{position:fixed;inset:0;width:100%;height:100%;object-fit:contain;display:block}img[hidden],#st[hidden],#dy[hidden]{display:none}
#dy{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
.sl{position:relative;overflow:hidden;container-type:inline-size;flex:none;width:min(100vw,calc(100vh * var(--a,1.7778)));aspect-ratio:var(--a,1.7778)}
.mk{position:absolute;inset:0;overflow:hidden;-webkit-mask-image:linear-gradient(to bottom,transparent 2%,#000 16%,#000 78%,transparent 90%);mask-image:linear-gradient(to bottom,transparent 2%,#000 16%,#000 78%,transparent 90%)}
.col{position:absolute;left:8cqw;right:8cqw;top:0;display:flex;flex-direction:column;gap:.5em;line-height:1.38;text-wrap:pretty}
.cu{opacity:.36}.cu.on{opacity:1}
.col.anim{transition:transform .9s cubic-bezier(.3,.1,.2,1)}.col.anim .cu{transition:opacity .9s ease}.col.lit .cu{transition:opacity .7s ease}
.nav{position:absolute;left:0;right:0;top:1.6cqw;z-index:2;display:flex;flex-direction:column;gap:.7cqw}
.row{position:relative;overflow:hidden;display:flex;line-height:1;height:2.3cqw;-webkit-mask-image:linear-gradient(to right,transparent,#000 22%,#000 78%,transparent);mask-image:linear-gradient(to right,transparent,#000 22%,#000 78%,transparent)}
.row.r1{height:2cqw}.strip{display:flex;flex:none;width:max-content;align-items:center;height:100%;white-space:nowrap;will-change:transform}
.strip span{font:600 1.45cqw/1 "Schibsted Grotesk",system-ui,sans-serif;letter-spacing:.1em;text-transform:uppercase;padding:0 1.3cqw;opacity:.42;transition:opacity .4s,color .4s}
.r1 .strip span{font-size:1.2cqw;letter-spacing:.02em;padding:0;width:3.2cqw;text-align:center;opacity:.36}
.strip span.on{opacity:1;color:var(--acc)}
.row::after{content:"";position:absolute;left:50%;bottom:0;width:2.6cqw;margin-left:-1.3cqw;height:.22cqw;border-radius:.2cqw;background:var(--acc);opacity:.9}
.mk.hn{-webkit-mask-image:linear-gradient(to bottom,transparent 15%,#000 28%,#000 78%,transparent 90%);mask-image:linear-gradient(to bottom,transparent 15%,#000 28%,#000 78%,transparent 90%)}
.vn{font:700 .52em/1 "Schibsted Grotesk",system-ui,sans-serif;vertical-align:.7em;margin:0 .18em 0 .05em}
mark{color:#1b1f27;border-radius:.4cqw;padding:0 .35cqw;background:#fff0a6}mark.hl-green{background:#d4f2d0}mark.hl-blue{background:#d6e6ff}mark.hl-pink{background:#fbd9e8}
.ref{position:absolute;right:8cqw;bottom:5cqw;font:700 2.3cqw/1 "Schibsted Grotesk",system-ui,sans-serif;letter-spacing:.1em;text-transform:uppercase}
.sec{position:absolute;bottom:2.3cqw;max-width:60%;font:600 1.7cqw/1.2 "Schibsted Grotesk",system-ui,sans-serif;letter-spacing:.1em;text-transform:uppercase;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;opacity:.78}
.sec.p-tl,.sec.p-tc,.sec.p-tr{bottom:auto;top:2.3cqw}.sec.p-left,.sec.p-tl{left:4cqw}.sec.p-right,.sec.p-tr{right:4cqw;text-align:right}.sec.p-center,.sec.p-tc{left:20%;width:60%;text-align:center}</style></head><body>
<div id="st">Waiting for the service to begin</div><img id="im" alt="" hidden><div id="dy" hidden></div>
<script>
const q=new URLSearchParams(location.search),code=location.pathname.split("/")[2],B="/v/"+code+"/";
const bg=q.get("bg");if(bg==="transparent")document.documentElement.style.setProperty("--bg","transparent");else if(/^[0-9a-f]{3,8}$/i.test(bg||""))document.documentElement.style.setProperty("--bg","#"+bg);
if(q.get("fit")==="cover")document.getElementById("im").style.objectFit="cover";
const im=document.getElementById("im"),st=document.getElementById("st"),dy=document.getElementById("dy");let last=null,seen=new Set(),want="",shown=false;
// A passage slide in context arrives as words and colors too. It is drawn here, and moving on to the next verses of the same passage scrolls to them.
const dcache=new Map(),asked=new Map(),fonts=new Set();let now=null,lastP=null;
const mk=(t,c)=>{const e=document.createElement(t);e.className=c;return e};
const hex=(c,d)=>/^#[0-9a-f]{6}$/i.test(c||"")?c:d;
function clean(html){
  const t=document.createElement("template");t.innerHTML=String(html||"");const ok={SUP:1,I:1,B:1,U:1,MARK:1,BR:1};
  (function walk(n){for(const c of Array.from(n.childNodes)){
    if(c.nodeType===1){if(!ok[c.tagName]){c.replaceWith(document.createTextNode(c.textContent));continue}
      const cl=c.getAttribute("class")||"";for(const a of Array.from(c.attributes))c.removeAttribute(a.name);if(/^[a-z0-9 -]{1,40}$/.test(cl))c.setAttribute("class",cl);walk(c)}
    else if(c.nodeType!==3)c.remove()}})(t.content);
  return t.content;
}
function font(f){if(fonts.has(f))return;fonts.add(f);const l=document.createElement("link");l.rel="stylesheet";l.href="https://fonts.googleapis.com/css2?family="+f.split(" ").join("+")+"&display=swap";document.head.append(l)}
function build(d){
  const box=mk("div","sl"),a=+d.aspect;box.style.setProperty("--a",String(a>0.5&&a<4?a:16/9));
  box.style.background=typeof d.bg==="string"&&d.bg.length<700&&!/url|image|[;{}<>]/i.test(d.bg)?d.bg:"#1c2433";
  const fg=hex(d.fg,"#f3f1ea"),acc=hex(d.accent,"#e2b55e");box.style.color=fg;
  const fam=/^[A-Za-z0-9 ]{1,40}$/.test(d.family||"")?d.family:"";if(fam)font(fam);font("Schibsted Grotesk:wght@600;700");
  const wrap=mk("div","mk"),col=mk("div","col"),keys=[];col.style.fontFamily=(fam?'"'+fam+'", ':"")+"Georgia, serif";col.style.fontSize=Math.max(1.5,Math.min(8,+d.size||4))+"cqw";
  const unit=(u,on)=>{const e=mk("div","cu"+(on?" on":""));e.dataset.k=String(u.k);e.append(clean(u.h));e.querySelectorAll(".vn").forEach(v=>{v.style.color=acc});col.append(e);if(on)keys.push(String(u.k))};
  (d.b||[]).slice(-400).forEach(u=>unit(u));(d.f||[]).slice(0,12).forEach(u=>unit(u,true));(d.a||[]).slice(0,400).forEach(u=>unit(u));
  wrap.append(col);box.append(wrap);
  if(d.ref){const r=mk("div","ref");r.textContent=String(d.ref).slice(0,80);r.style.color=acc;box.append(r)}
  if(d.sec&&d.sec.text){const s=mk("div","sec p-"+(/^[a-z]{1,8}$/.test(d.sec.pos||"")?d.sec.pos:"right"));s.textContent=String(d.sec.text).slice(0,80);box.append(s)}
  let nav=null;
  if(d.nav&&Array.isArray(d.nav.rows)&&d.nav.rows.length===2){   // Scripture Presenter: the books along the top, and this book's chapters under them
    const bar=mk("div","nav");bar.style.setProperty("--acc",acc);nav={first:!!d.nav.first,jump:!!d.nav.jump,secs:Math.max(.6,Math.min(9,+d.nav.secs||2.2)),rows:[]};
    d.nav.rows.forEach((r,q)=>{const row=mk("div","row r"+q),st=mk("div","strip");(Array.isArray(r.items)?r.items:[]).slice(0,160).forEach(t=>{const sp=document.createElement("span");sp.textContent=String(t).slice(0,24);st.append(sp)});row.append(st);bar.append(row);nav.rows.push({st,at:r.at|0,from:r.from|0})});
    box.append(bar);wrap.classList.add("hn");
  }
  const run=d.run&&typeof d.run.key==="string"?{key:d.run.key.slice(0,12),secs:Math.max(.6,Math.min(9,+d.run.secs||2.5))}:null;
  return{box,col,keys,g:String(d.g||""),bk:String(d.bk||"").slice(0,30),anim:false,run,nav,navAnim:false};
}
function at(o,keys){
  const bb=o.box.getBoundingClientRect(),w=bb.width;if(!w)return null;const els=Array.from(o.col.children).filter(e=>keys.indexOf(e.dataset.k)>=0);if(!els.length)return null;
  const z=els[els.length-1];return(bb.height/2-(els[0].offsetTop+z.offsetTop+z.offsetHeight)/2)/w*100;
}
const tr=n=>"translateY("+n.toFixed(3)+"cqw)";
function yOf(o,keys){const n=at(o,keys);return n==null?null:tr(n)}
// a slide caught mid-scroll: how far it still was from rest, so the next one picks up from where the eye is
function drift(o){if(!o.anim)return 0;const w=o.box.clientWidth,rest=at(o,o.keys);if(!w||rest==null)return 0;try{return new DOMMatrix(getComputedStyle(o.col).transform).m42/w*100-rest}catch(e){return 0}}
function navX(o,st,i){const it=st.children[Math.max(0,Math.min(st.children.length-1,i))],w=o.box.getBoundingClientRect().width;return it&&w?"translateX("+((w/2-(it.offsetLeft+it.offsetWidth/2))/w*100).toFixed(3)+"cqw)":""}
function navMark(st,i){Array.from(st.children).forEach((e,k)=>e.classList.toggle("on",k===i))}
function navPlace(o){if(!o.nav||o.navAnim)return;o.nav.rows.forEach(r=>{r.st.style.transform=navX(o,r.st,r.at);navMark(r.st,r.at)})}
function navGo(o){
  if(!o.nav)return;const R=o.nav.rows,bk=R[0],chp=R[1],chRow=chp.st.parentElement,secs=o.nav.secs;if(bk.from===bk.at&&chp.from===chp.at)return;
  const start=(r,i)=>{r.st.style.transition="none";r.st.style.transform=navX(o,r.st,i);navMark(r.st,-1)};
  const go=(r,d)=>{r.st.style.transition="transform "+d+"s cubic-bezier(.3,.7,.2,1)";r.st.style.transform=navX(o,r.st,r.at);setTimeout(()=>{if(now===o)navMark(r.st,r.at)},d*780)};
  const done=ms=>setTimeout(()=>{R.forEach(r=>{r.st.style.transition=""});chRow.style.transition="";chRow.style.opacity="";o.navAnim=false;navPlace(o)},ms+200);
  o.navAnim=true;
  if(bk.from!==bk.at){   // from another book: the chapter row is away while the books travel, fades in at chapter 1 on landing, then runs along to the chapter
    const B=secs*.6,C=chp.at>0?Math.max(.9,Math.min(2,secs*.45)):0;
    start(bk,bk.from);start(chp,0);chRow.style.transition="none";chRow.style.opacity="0";void o.box.offsetHeight;go(bk,B);
    setTimeout(()=>{chRow.style.transition="opacity .45s ease";chRow.style.opacity="1"},B*850);
    setTimeout(()=>{if(C)go(chp,C);else navMark(chp.st,0)},B*850+480);
    done(B*850+480+C*1000);return;
  }
  const d=o.nav.first?secs*.9:.9;start(chp,chp.from);void o.box.offsetHeight;go(chp,d);done(d*1000);
}
function place(o){navPlace(o);if(o.anim)return;const y=yOf(o,o.keys);if(y)o.col.style.transform=y}
function lit(o,keys){for(const e of o.col.children)e.classList.toggle("on",keys.indexOf(e.dataset.k)>=0)}
function showDyn(key,d,still){
  if(now&&now.key===key)return;
  // the last Scripture shown counts as where the screen is, even with picture slides since
  const o=build(d),was=now||(o.bk?lastP:null),dr=was?drift(was):0;o.key=key;now=o;if(o.bk)lastP=o;dy.replaceChildren(o.box);dy.hidden=false;im.hidden=true;st.hidden=true;want="";shown=true;place(o);
  try{const ro=new ResizeObserver(()=>place(o));ro.observe(o.box);ro.observe(o.col)}catch(e){}
  if(still||matchMedia("(prefers-reduced-motion: reduce)").matches)return;
  if(o.nav&&o.nav.jump&&(!was||was.g!==o.g))return;   // a passage set to jump is simply there
  // the bar travels from where it is, and another passage of the same book is reached by scrolling from the verses on screen, forward or back
  if(was&&was.nav&&o.nav){const A=was.nav.rows,N=o.nav.rows;N[0].from=A[0].at;N[1].from=A[0].at===N[0].at?A[1].at:0;o.nav.first=was.g!==o.g}
  navGo(o);
  if(!was||was.g!==o.g){
    const here=was&&o.bk&&was.bk===o.bk&&at(o,was.keys)!=null,fwd=o.run&&was&&was.keys.indexOf(o.run.key)>=0;
    if(!here||fwd){if(o.run)runIn(o);return}
  }
  const a0=at(o,was.keys),y0=a0==null?null:tr(a0+dr),y1=yOf(o,o.keys);if(!y0||!y1||y0===y1)return;
  o.anim=true;o.col.style.transform=y0;lit(o,was.keys);void o.col.offsetHeight;
  o.col.classList.add("anim");o.col.style.transform=y1;lit(o,o.keys);
  setTimeout(()=>{o.col.classList.remove("anim");o.anim=false;place(o)},1100);
}
// Scripture Presenter: the first slide of a passage runs in from where the book (or the last passage shown) left off, fast, slowing to rest
function runIn(o){
  const y0=yOf(o,[o.run.key]),y1=yOf(o,o.keys);if(!y0||!y1||y0===y1)return;
  o.anim=true;o.col.style.transition="none";o.col.style.transform=y0;lit(o,[]);void o.col.offsetHeight;
  o.col.style.transition="transform "+o.run.secs+"s cubic-bezier(.12,.75,.15,1)";o.col.style.transform=y1;
  setTimeout(()=>{if(now!==o)return;o.col.classList.add("lit");lit(o,o.keys)},o.run.secs*520);
  setTimeout(()=>{o.col.style.transition="";o.col.classList.remove("lit");o.anim=false;lit(o,o.keys);place(o)},o.run.secs*1000+250);
}
function getDyn(i,h){
  const key=i+":"+h;let p=asked.get(key);if(p)return p;
  p=fetch(B+"data/"+i+"?h="+h).then(r=>r.ok?r.json():null).then(d=>{dcache.set(key,d&&d.kind==="ctx"&&Array.isArray(d.f)&&d.f.length?d:null)}).catch(()=>{asked.delete(key)});
  asked.set(key,p);return p;
}
function idle(t){want="";shown=false;now=null;im.hidden=true;dy.hidden=true;dy.replaceChildren();st.textContent=t;st.hidden=false}
// A picture takes the screen only once all of it has arrived, so what is showing stays until then. One that does not arrive is asked for again.
function pic(url,n){
  if(!n){if(want===url)return;want=url}
  const p=new Image();
  p.onload=()=>{if(want!==url)return;im.src=p.src;im.hidden=false;dy.hidden=true;dy.replaceChildren();now=null;st.hidden=true;shown=true};
  p.onerror=()=>{if(want!==url)return;setTimeout(()=>{if(want===url)pic(url,(n||0)+1)},Math.min(8000,400*Math.pow(2,n||0)))};
  p.src=n?url+"&r="+n:url;
}
function show(v){
  if(!v||!Array.isArray(v.hashes))return;
  // Sent again from the pulpit: whatever is drawn here is forgotten and the slide drawn afresh, at rest. (The stream is left as it is: it has just proved itself by bringing this.)
  const again=!!last&&v.kick!==last.kick;if(again){want="";now=null;lastP=null}
  last=v;
  if(!v.live||!v.count){idle(v.live?"Waiting for the service to begin":"This link is not live");return}
  const cur=Math.max(0,Math.min(v.count-1,v.cur|0)),h=v.hashes[cur],dyn=v.dyn||[];
  for(const j of[cur+1,cur+2,cur-1])if(v.hashes[j]){if(dyn.indexOf(j)>=0)getDyn(j,v.hashes[j]);if(!seen.has(j+v.hashes[j])){seen.add(j+v.hashes[j]);new Image().src=B+"img/"+j+"?h="+v.hashes[j]}}
  // This slide's picture is still on its way. What is on the screen stays there until it comes; words appear only when there is nothing to show yet.
  if(!h){if(!shown){st.textContent="Getting the slides ready";st.hidden=false}return}
  if(dyn.indexOf(cur)>=0){
    const key=cur+":"+h,d=dcache.get(key);
    // a slide this page draws itself; should drawing it fail, its picture is shown, never the slide before left standing
    if(d){try{showDyn(key,d,again);return}catch(e){dcache.set(key,null);now=null;want="";dy.hidden=true;dy.replaceChildren()}}
    if(!dcache.has(key))getDyn(cur,h).then(()=>{if(last!==v)return;if(dcache.get(key))show(v);else if(!dcache.has(key))setTimeout(()=>{if(last===v)show(v)},2000)});
  }
  pic(B+"img/"+cur+"?h="+h);
}
// The relay tells this page of every change over one open stream. Should the stream fail, or go quiet without saying so,
// the page asks the relay directly every second and a half and opens the stream again, so it cannot be left behind.
let es=null,poll=null,heard=Date.now();
const pull=()=>fetch(B+"state",{cache:"no-store"}).then(r=>r.json()).then(v=>{if(!last||v.ver!==last.ver||v.live!==last.live)show(v)}).catch(()=>{});
function startPoll(){if(poll)return;poll=setInterval(pull,1500);pull()}
function stopPoll(){if(poll){clearInterval(poll);poll=null}}
function connect(){
  if(es){try{es.close()}catch(e){}es=null}
  heard=Date.now();if(!window.EventSource){startPoll();return}
  const e=es=new EventSource(B+"events");
  setTimeout(()=>{if(es===e&&Date.now()-heard>=3900)startPoll()},4000);   // a stream just opened that has said nothing in four seconds is not waited on
  e.onmessage=m=>{if(es!==e)return;heard=Date.now();stopPoll();try{show(JSON.parse(m.data))}catch(x){}};
  e.addEventListener("ping",m=>{if(es!==e)return;heard=Date.now();stopPoll();if(!last||String(last.ver)!==m.data)pull()});
  e.onerror=()=>{if(es!==e)return;startPoll();if(e.readyState===2)setTimeout(()=>{if(es===e)connect()},3000)};
}
setInterval(()=>{if(window.EventSource&&Date.now()-heard>25000){startPoll();connect()}},5000);
addEventListener("online",()=>{pull();connect()});addEventListener("pageshow",pull);document.addEventListener("visibilitychange",()=>{if(!document.hidden)pull()});
connect();
</script></body></html>`;
