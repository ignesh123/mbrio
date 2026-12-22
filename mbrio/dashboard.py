"""Mbrio web dashboard — stdlib ``http.server`` only, zero dependencies.

Binds to 127.0.0.1 by default. The single page (embedded below) talks to
a small JSON API on the same server:

    GET  /                 dashboard page
    GET  /api/health       {"ok": true, ...}
    GET  /api/state        personality, stats, facts, todos, history
    GET  /api/search?q=    ranked memory search
    GET  /api/graph        memory-graph nodes + edges
    POST /api/chat         {"message": "..."}            -> {"reply": ...}
    POST /api/memories     {"key","value","tags"}        -> fact
    POST /api/memories/delete {"key"}                    -> {"deleted": bool}
    POST /api/todos        {"title","priority"}          -> todo
    POST /api/todos/toggle {"id"}                        -> todo
    POST /api/todos/delete {"id"}                        -> {"deleted": bool}
    POST /api/seed         {"force": false}              -> {"seeded": bool}

User data is rendered in the browser with textContent/createElement only
(never innerHTML), request bodies are size-capped, and responses carry
CSP / nosniff headers. There is no auth: keep it on localhost or your
own LAN/VPN — see docs/raspberry-pi.md.
"""

from __future__ import annotations

import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from .core import Assistant

MAX_BODY = 64 * 1024
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def state_payload(assistant: Assistant) -> dict[str, Any]:
    memory = assistant.memory
    return {
        "personality": assistant.personality,
        "api_enabled": assistant.api_enabled,
        "stats": memory.stats(),
        "facts": memory.list_facts(),
        "todos": memory.list_todo_items(),
        "history": memory.history[-30:],
        "graph": memory.graph(),
    }


def make_handler(assistant: Assistant) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "Mbrio/1.0"
        protocol_version = "HTTP/1.1"

        # -- helpers ---------------------------------------------------
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass  # keep the terminal clean; errors still raise

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; img-src 'self' data:",
            )
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: Any) -> None:
            self._send(status, json.dumps(payload).encode("utf-8"),
                       "application/json; charset=utf-8")

        def _body(self) -> Optional[dict[str, Any]]:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None
            if length <= 0 or length > MAX_BODY:
                return None
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return None
            return data if isinstance(data, dict) else None

        # -- routes ----------------------------------------------------
        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            if path == "/":
                self._send(200, PAGE_HTML.encode("utf-8"),
                           "text/html; charset=utf-8")
            elif path == "/api/health":
                self._json(200, {"ok": True, "name": assistant.name,
                                 "api_enabled": assistant.api_enabled})
            elif path == "/api/state":
                self._json(200, state_payload(assistant))
            elif path == "/api/search":
                query = (parse_qs(parsed.query).get("q") or [""])[0]
                self._json(200, {"query": query,
                                 "results": assistant.memory.search(query)})
            elif path == "/api/graph":
                self._json(200, assistant.memory.graph())
            elif path == "/favicon.ico":
                self._send(204, b"", "image/x-icon")
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path.rstrip("/") or "/"
            data = self._body()
            if data is None:
                self._json(400, {"error": "expected a small JSON object body"})
                return
            memory = assistant.memory
            try:
                if path == "/api/chat":
                    message = str(data.get("message", "")).strip()
                    if not message:
                        return self._json(400, {"error": "message is required"})
                    return self._json(200, {"reply": assistant.reply(message)})
                if path == "/api/memories":
                    key = str(data.get("key", "")).strip()
                    value = str(data.get("value", "")).strip()
                    if not key or not value:
                        return self._json(400, {"error": "key and value are required"})
                    tags = data.get("tags") or []
                    if isinstance(tags, str):
                        tags = [t for t in tags.replace(",", " ").split() if t]
                    saved = memory.remember(key, value, tags=tags)
                    fact = next(f for f in memory.list_facts() if f["key"] == saved)
                    return self._json(201, fact)
                if path == "/api/memories/delete":
                    return self._json(200, {"deleted": memory.forget(str(data.get("key", "")))})
                if path == "/api/todos":
                    todo = memory.add_todo(str(data.get("title", "")),
                                           str(data.get("priority", "normal")))
                    if todo is None:
                        return self._json(400, {"error": "title is required"})
                    return self._json(201, todo)
                if path == "/api/todos/toggle":
                    todo = memory.toggle_todo(str(data.get("id", "")))
                    if todo is None:
                        return self._json(404, {"error": "todo not found"})
                    return self._json(200, todo)
                if path == "/api/todos/delete":
                    return self._json(200, {"deleted": memory.remove_todo(str(data.get("id", ""))) is not None})
                if path == "/api/seed":
                    return self._json(200, {"seeded": memory.seed_demo(force=bool(data.get("force")))})
                return self._json(404, {"error": "not found"})
            except Exception as exc:  # never drop the connection on a bug
                return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

    return Handler


def make_server(assistant: Assistant, host: str = DEFAULT_HOST,
                port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    """Build (but don't start) the dashboard server. Port 0 = ephemeral,
    which is how the tests exercise it."""
    server = ThreadingHTTPServer((host, port), make_handler(assistant))
    server.daemon_threads = True
    return server


def serve(assistant: Assistant, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT,
          open_browser: bool = False) -> None:
    server = make_server(assistant, host, port)
    url = f"http://{host}:{server.server_address[1]}/"
    mode = "OpenAI fallback on" if assistant.api_enabled else "fully local"
    print(f"{assistant.name} dashboard ({mode}) → {url}")
    print("Press Ctrl+C to stop. Memory stays on this device.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


PAGE_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mbrio — local assistant dashboard</title>
<style>
  :root{--bg:#0b0d14;--panel:#141826;--panel2:#1a1f33;--line:#262c47;
        --text:#eef0ff;--muted:#9aa3c7;--accent:#7c5cff;--accent2:#2dd4bf;
        --warn:#fbbf24;--danger:#fb7185;--radius:16px}
  *{box-sizing:border-box} body{margin:0;font:15px/1.55 system-ui,-apple-system,
    "Segoe UI",Roboto,sans-serif;background:radial-gradient(900px 500px at 15% -10%,
    #23204d 0,var(--bg) 55%);color:var(--text);min-height:100vh}
  header{display:flex;flex-wrap:wrap;gap:14px;align-items:center;
    padding:20px 26px 6px;max-width:1240px;margin:auto}
  .logo{width:46px;height:46px;border-radius:14px;display:grid;place-items:center;
    font-size:24px;background:linear-gradient(135deg,var(--accent),var(--accent2));
    color:#fff;box-shadow:0 8px 24px rgba(124,92,255,.45)}
  h1{font-size:24px;margin:0} .sub{color:var(--muted);font-size:13px}
  .badge{margin-left:auto;padding:6px 12px;border:1px solid var(--line);
    border-radius:999px;font-size:12.5px;color:var(--accent2);background:var(--panel)}
  main{max-width:1240px;margin:auto;padding:16px 26px 34px;display:grid;
    grid-template-columns:1.15fr .85fr;gap:16px}
  @media(max-width:900px){main{grid-template-columns:1fr}}
  .card{background:linear-gradient(180deg,var(--panel2),var(--panel));
    border:1px solid var(--line);border-radius:var(--radius);padding:16px 18px;
    box-shadow:0 10px 30px rgba(0,0,0,.35)}
  .card h2{font-size:13px;letter-spacing:.12em;text-transform:uppercase;
    color:var(--muted);margin:0 0 12px}
  .stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;grid-column:1/-1}
  .stat b{display:block;font-size:26px} .stat span{color:var(--muted);font-size:12.5px}
  #chatlog{height:330px;overflow:auto;display:flex;flex-direction:column;gap:9px;
    padding-right:4px}
  .msg{max-width:86%;padding:9px 13px;border-radius:14px;white-space:pre-wrap;
    word-break:break-word}
  .msg.user{align-self:flex-end;background:var(--accent);color:#fff;
    border-bottom-right-radius:4px}
  .msg.assistant{align-self:flex-start;background:#222842;
    border:1px solid var(--line);border-bottom-left-radius:4px}
  form.row{display:flex;gap:8px;margin-top:12px}
  input,select{flex:1;min-width:0;background:#0e1120;color:var(--text);
    border:1px solid var(--line);border-radius:10px;padding:10px 12px;font:inherit}
  input:focus,select:focus{outline:2px solid var(--accent);border-color:transparent}
  button{background:var(--accent);color:#fff;border:0;border-radius:10px;
    padding:10px 16px;font:inherit;font-weight:600;cursor:pointer}
  button.ghost{background:transparent;border:1px solid var(--line);color:var(--muted);
    padding:4px 10px;font-size:12.5px}
  button:hover{filter:brightness(1.12)}
  .chips{display:flex;flex-wrap:wrap;gap:7px;margin-top:10px}
  .chip{font-size:12.5px;color:var(--muted);border:1px solid var(--line);
    border-radius:999px;padding:4px 11px;cursor:pointer;background:#10142a}
  .chip:hover{color:var(--text);border-color:var(--accent)}
  ul.clean{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px;
    max-height:300px;overflow:auto}
  li.item{display:flex;gap:9px;align-items:flex-start;background:#10142a;
    border:1px solid var(--line);border-radius:12px;padding:9px 12px}
  li.item .grow{flex:1;min-width:0} li.item b{font-weight:600}
  .muted{color:var(--muted);font-size:13px}
  .tag{color:var(--accent2);font-size:12px;margin-right:5px}
  .pri{font-size:11px;padding:2px 8px;border-radius:999px;border:1px solid var(--line)}
  .pri.high{color:var(--warn)} .pri.low{color:var(--muted)}
  li.done .grow{text-decoration:line-through;color:var(--muted)}
  #graph{width:100%;height:320px;display:block}
  .wide{grid-column:1/-1}
  footer{max-width:1240px;margin:auto;padding:0 26px 26px;color:var(--muted);
    font-size:12.5px}
  .empty{color:var(--muted);padding:14px 4px}
</style>
</head>
<body>
<header>
  <div class="logo" id="logo">◉</div>
  <div><h1 id="title">Mbrio</h1><div class="sub" id="subtitle">privacy-first local assistant</div></div>
  <div class="badge" id="mode">● local</div>
</header>
<main>
  <section class="stats">
    <div class="card stat"><b id="s-facts">–</b><span>memories</span></div>
    <div class="card stat"><b id="s-tags">–</b><span>tags</span></div>
    <div class="card stat"><b id="s-open">–</b><span>open todos</span></div>
    <div class="card stat"><b id="s-done">–</b><span>done</span></div>
  </section>

  <section class="card">
    <h2>Chat</h2>
    <div id="chatlog" aria-live="polite"></div>
    <div class="chips" id="chips"></div>
    <form class="row" id="chatform">
      <input id="chatinput" placeholder="remember my city is Chennai #home" autocomplete="off">
      <button type="submit">Send</button>
    </form>
  </section>

  <section class="card">
    <h2>Memories</h2>
    <form class="row" id="searchform" style="margin:0 0 12px">
      <input id="searchinput" placeholder="Search memories & todos…" autocomplete="off">
      <button type="submit" class="ghost" style="padding:10px 14px">Search</button>
    </form>
    <ul class="clean" id="facts"></ul>
    <form class="row" id="factform">
      <input id="factkey" placeholder="key (my city)" autocomplete="off">
      <input id="factvalue" placeholder="value (Chennai)" autocomplete="off">
      <input id="facttags" placeholder="tags" style="flex:.6" autocomplete="off">
      <button type="submit">Save</button>
    </form>
  </section>

  <section class="card">
    <h2>Todos</h2>
    <ul class="clean" id="todos"></ul>
    <form class="row" id="todoform">
      <input id="todotitle" placeholder="Add a todo…" autocomplete="off">
      <select id="todopri" style="flex:.45">
        <option value="normal">normal</option><option value="high">high</option>
        <option value="low">low</option>
      </select>
      <button type="submit">Add</button>
    </form>
  </section>

  <section class="card">
    <h2>Personality & rules</h2>
    <div id="personality" class="muted"></div>
    <div class="chips">
      <span class="chip" id="seedbtn">Load demo data</span>
      <span class="chip" id="refreshbtn">Refresh</span>
    </div>
  </section>

  <section class="card wide">
    <h2>Memory graph — click a node to search it</h2>
    <canvas id="graph"></canvas>
    <div class="muted">Facts link to their #tags and to facts sharing a word. All computed locally.</div>
  </section>
</main>
<footer id="foot">Mbrio runs entirely on this device. No account, no cloud memory.</footer>

<script>
"use strict";
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const n = document.createElement(tag);
  if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
let state = null;

async function api(path, body) {
  const opts = body ? {method:"POST", headers:{"Content-Type":"application/json"},
                       body: JSON.stringify(body)} : {};
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
  return data;
}

function addMsg(role, text) {
  const log = $("chatlog");
  log.appendChild(el("div", "msg " + role, text));
  log.scrollTop = log.scrollHeight;
}

function renderFacts(facts) {
  const list = $("facts"); list.replaceChildren();
  if (!facts.length) { list.appendChild(el("li","empty",
    "Nothing saved yet — teach Mbrio something below, or load demo data.")); return; }
  for (const f of facts) {
    const li = el("li","item"), grow = el("div","grow");
    grow.append(el("b", null, f.key), document.createTextNode(" is " + f.value));
    if (f.tags && f.tags.length) {
      const t = el("div");
      f.tags.forEach(tag => t.appendChild(el("span","tag","#"+tag)));
      grow.appendChild(t);
    }
    const del = el("button","ghost","forget");
    del.onclick = async () => { await api("/api/memories/delete",{key:f.key}); refresh(); };
    li.append(grow, del); list.appendChild(li);
  }
}

function renderTodos(todos) {
  const list = $("todos"); list.replaceChildren();
  if (!todos.length) { list.appendChild(el("li","empty","No todos. Nice and clear.")); return; }
  for (const t of todos) {
    const li = el("li","item" + (t.done ? " done" : ""));
    const box = document.createElement("input"); box.type = "checkbox"; box.checked = t.done;
    box.onchange = async () => { await api("/api/todos/toggle",{id:t.id}); refresh(); };
    const grow = el("div","grow",t.title);
    const pri = el("span","pri "+t.priority,t.priority);
    const del = el("button","ghost","✕");
    del.onclick = async () => { await api("/api/todos/delete",{id:t.id}); refresh(); };
    li.append(box, grow, pri, del); list.appendChild(li);
  }
}

function renderGraph(graph) {
  const canvas = $("graph"), dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const ctx = canvas.getContext("2d"); ctx.scale(dpr, dpr);
  const nodes = graph.nodes, pos = new Map();
  const cx = w/2, cy = h/2, R = Math.min(w,h)/2 - 46;
  const ring = nodes.filter(n => n.kind !== "core");
  pos.set("mbrio", {x:cx, y:cy});
  ring.forEach((n,i) => { const a = (i/Math.max(ring.length,1))*Math.PI*2 - Math.PI/2;
    const r = n.kind === "tag" ? R : R*0.68;
    pos.set(n.id, {x:cx+Math.cos(a)*r, y:cy+Math.sin(a)*r}); });
  ctx.strokeStyle = "rgba(124,92,255,.35)"; ctx.lineWidth = 1.2;
  for (const e of graph.edges) { const a=pos.get(e.source), b=pos.get(e.target);
    if (a&&b){ ctx.beginPath(); ctx.moveTo(a.x,a.y); ctx.lineTo(b.x,b.y); ctx.stroke(); } }
  const colors = {core:"#7c5cff", fact:"#2dd4bf", tag:"#fbbf24"};
  canvas._nodes = [];
  for (const n of nodes) { const p = pos.get(n.id); if (!p) continue;
    const rad = n.kind==="core" ? 20 : n.kind==="fact" ? 11 : 8;
    ctx.beginPath(); ctx.arc(p.x,p.y,rad,0,Math.PI*2);
    ctx.fillStyle = colors[n.kind] || "#9aa3c7"; ctx.fill();
    ctx.fillStyle = "#eef0ff"; ctx.font = "12px system-ui"; ctx.textAlign = "center";
    ctx.fillText(n.label.length>22 ? n.label.slice(0,21)+"…" : n.label, p.x, p.y+rad+15);
    canvas._nodes.push({x:p.x,y:p.y,r:Math.max(rad,14),label:n.label.replace(/^#/,"")});
  }
}
$("graph").addEventListener("click", ev => {
  const rect = ev.target.getBoundingClientRect();
  const x = ev.clientX-rect.left, y = ev.clientY-rect.top;
  const hit = (ev.target._nodes||[]).find(n => Math.hypot(n.x-x,n.y-y) <= n.r);
  if (hit) { $("searchinput").value = hit.label; doSearch(hit.label); }
});

async function doSearch(q) {
  if (!q.trim()) { renderFacts(state.facts); return; }
  const data = await api("/api/search?q=" + encodeURIComponent(q));
  renderFacts(data.results.filter(r => r.type === "fact"));
}

async function refresh() {
  state = await api("/api/state");
  const p = state.personality;
  document.title = p.name + " — local assistant dashboard";
  $("title").textContent = p.name;
  $("logo").textContent = p.emoji || "◉";
  if (p.accent) document.documentElement.style.setProperty("--accent", p.accent);
  $("subtitle").textContent = p.tone + " · privacy-first, on this device";
  $("mode").textContent = state.api_enabled ? "● OpenAI fallback on" : "● fully local";
  $("s-facts").textContent = state.stats.facts;
  $("s-tags").textContent = state.stats.tags;
  $("s-open").textContent = state.stats.todos_open;
  $("s-done").textContent = state.stats.todos_done;
  $("foot").textContent = "Memory file: " + state.stats.path +
    " · schema v" + state.stats.schema + " · no account, no cloud memory.";
  renderFacts(state.facts); renderTodos(state.todos); renderGraph(state.graph);
  const box = $("personality"); box.replaceChildren();
  box.appendChild(el("div", null, p.greeting));
  const ul = el("ul"); ul.style.margin = "8px 0 0"; ul.style.paddingLeft = "18px";
  (p.rules||[]).forEach(r => ul.appendChild(el("li", null, r)));
  box.appendChild(ul);
}

const suggestions = ["hello","list memories","todo list","stats",
  "remember my city is Chennai #home","search python","calculate 12 * (3 + 4)"];
suggestions.forEach(s => { const c = el("span","chip",s);
  c.onclick = () => { $("chatinput").value = s; $("chatform").requestSubmit(); };
  $("chips").appendChild(c); });

$("chatform").addEventListener("submit", async ev => {
  ev.preventDefault();
  const input = $("chatinput"), message = input.value.trim();
  if (!message) return;
  input.value = ""; addMsg("user", message);
  try { const data = await api("/api/chat", {message});
        addMsg("assistant", data.reply); refresh(); }
  catch (e) { addMsg("assistant", "Error: " + e.message); }
});
$("searchform").addEventListener("submit", ev => {
  ev.preventDefault(); doSearch($("searchinput").value); });
$("searchinput").addEventListener("input", ev => doSearch(ev.target.value));
$("factform").addEventListener("submit", async ev => {
  ev.preventDefault();
  try { await api("/api/memories", {key:$("factkey").value, value:$("factvalue").value,
          tags:$("facttags").value});
        $("factkey").value = $("factvalue").value = $("facttags").value = ""; refresh(); }
  catch (e) { alert(e.message); }
});
$("todoform").addEventListener("submit", async ev => {
  ev.preventDefault();
  try { await api("/api/todos", {title:$("todotitle").value, priority:$("todopri").value});
        $("todotitle").value = ""; refresh(); }
  catch (e) { alert(e.message); }
});
$("seedbtn").onclick = async () => {
  const data = await api("/api/seed", {force:false});
  addMsg("assistant", data.seeded ? "Demo data loaded — search it, graph it, then forget it."
                                  : "Memory already has data, so demo seed was skipped.");
  refresh();
};
$("refreshbtn").onclick = refresh;
window.addEventListener("resize", () => state && renderGraph(state.graph));

refresh().then(() => {
  const past = (state.history || []).slice(-6);
  if (past.length) past.forEach(h => addMsg(h.role, h.text));
  else addMsg("assistant", state.personality.greeting);
}).catch(e => addMsg("assistant", "Could not load state: " + e.message));
</script>
</body>
</html>
"""
