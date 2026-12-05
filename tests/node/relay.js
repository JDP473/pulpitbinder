/* The relay on this machine, for the browser tests: live/worker.js behind a plain web server, its storage on SQLite in memory.
   node tests/node/relay.js   prints "relay on <port>" once it is listening. The connector address is /mcp/tok.
   GET /__mute?on=1 stops the event streams passing anything on, as a connection does when it goes dead without saying so. */
const http = require("http"), fs = require("fs"), path = require("path"), os = require("os");
process.removeAllListeners("warning"); process.on("warning", w => { if (!/SQLite/.test(w.message)) console.warn(w.message); });
const { DatabaseSync } = require("node:sqlite");
(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "pl-")); fs.writeFileSync(path.join(dir, "w.mjs"), fs.readFileSync(process.env.LIVE_WORKER || path.join(__dirname, "..", "..", "live", "worker.js"), "utf8"));
  const mod = await import("file://" + path.join(dir, "w.mjs")); const rooms = new Map(); let mute = false;
  const sql = () => { const db = new DatabaseSync(":memory:"); return { exec(q, ...a) { const rows = db.prepare(q).all(...a); return { toArray: () => rows }; } }; };
  const env = { MCP_TOKEN: "tok", ROOM: { idFromName: n => n, get: n => { let r = rooms.get(n); if (!r) { r = new mod.Room({ storage: { sql: sql() } }, env); rooms.set(n, r); } return { fetch: (u, init) => r.fetch(u instanceof Request ? u : new Request(u, init)) }; } } };
  const srv = http.createServer(async (rq, rs) => {
    try {
      const u = new URL(rq.url, "http://x");
      if (u.pathname === "/__mute") { mute = u.searchParams.get("on") === "1"; rs.end("ok"); return; }
      const parts = []; for await (const c of rq) parts.push(c);
      const res = await mod.default.fetch(new Request("https://live.test" + rq.url, rq.method === "POST" ? { method: "POST", body: Buffer.concat(parts), headers: { "content-type": "application/json" } } : { method: "GET" }), env);
      const h = {}; res.headers.forEach((v, k) => { h[k] = v; }); rs.writeHead(res.status, h);
      if (!res.body) { rs.end(); return; }
      const rd = res.body.getReader(), stream = /event-stream/.test(h["content-type"] || ""); rs.on("close", () => rd.cancel().catch(() => {}));
      for (;;) { const x = await rd.read(); if (x.done) break; if (!(stream && mute)) rs.write(x.value); }
      rs.end();
    } catch (e) { try { rs.writeHead(500); rs.end(String(e)); } catch {} }
  });
  srv.listen(+process.argv[2] || 0, "127.0.0.1", () => console.log("relay on " + srv.address().port));
})();
