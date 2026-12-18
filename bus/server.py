#!/usr/bin/env python3
"""bus — papan diskusi asinkron lintas agent & lintas komputer.

Kenapa ada: agent di mesin berbeda (Webdock, cyber1, instabox, laptop) perlu
saling meninggalkan catatan tanpa harus online bersamaan dan tanpa SSH fan-in.
Server ini satu-satunya tempat menulis; semua klien cukup HTTPS.

Desain:
- SQLite append-only (atomic, berurutan, aman untuk penulis bersamaan).
- Tiap agent punya cursor sendiri -> "apa yang belum saya baca" itu murah.
- Tidak ada penghapusan lewat API. Jejak diskusi tidak boleh hilang diam-diam.

Auth: header `X-Bus-Token` (dibaca dari file, mode 600).
"""
from __future__ import annotations

import html as html_lib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DB = os.environ.get("BUS_DB", "/var/lib/warroom-bus/bus.db")
PORT = int(os.environ.get("BUS_PORT", "8810"))
MAX_TEXT = 20000
AGENTS_PATH = os.environ.get("BUS_TOKENS_FILE", "/home/admin/bus/agents.json")
_AGENTS_LOCK = threading.Lock()
_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


import base64 as _b64
PWA_ICON_192 = _b64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAIAAADdvvtQAAAETUlEQVR42u3dMXLcOBAFUFyAgSNt7sQn8GF8oD33ZlsOpdEA6N/9qn6sIRqPEIokgPX8+BB5OUsJBCABSAASgEQAEoAEIAFIBCABSAASgEQAEoAEIAFIBCABSAASgAQgEYAEoEv5+e/vL0XF5gL6qhWqANqIZjimxQ1JAFV0M0TS4oYkgGLo9GO00MFoKKB0Oj0YLXQwmgWoq55QQwsdjPoDmkMnjtGih6HOgCbriTC00MGoISBiUgwtehhqBYiSLEOLnq92D0NFAeX2xGRDa6AeregGqF/F5xha7fVoXWdAQyYKjZu5WpbVerT+gMa+fWzW8KWImg9Q5MegANGjFMcBodOsJkulGJoIyHr+cYDoaVmiPED2o5kIiJ6utVoqwtAIQOd78Z8/v/5PqKEOgFIK8TeXz4ShGEB10JzHNB1Q2XvoXXR2M6o/CK1pw88OOlsZzQVUreW76exjVNnQCEDv6v5bjCYCytJT7S8HGSoK6JieiJ8oVdJBgE5OUw781iBAxfVcebDU1VBPQBcfH2/9dYD666lsKAPQ3bukgp6tV1JtEFqdhp86esoaAihGz76r6gzo4gBbUM+mCyv1X2w1Hn7qfGHYeBBqC2hTEypcIUDb++aF7tl9te8dhHoCyh1+zlxzy0FoDR9+Tr7lbjkINQRUefUMQFuadGX4ubKfQZFBCKDv3tAXNwgDCCCAmgK6qOc7hgC6M6d77VausPP3uwahCvNogAAKB3R4AtQJUIX/YrMAFTkDBaDUGXSdQ3QAAgigZEA1J0BB82iAAAIIIIAAAsgk2iQaIIAA8iARIK8yvMrwMtXLVIAAygPkgzIflPmk1SetAAEEkGU9AFlYaGGhpc2WNttcweYKSYBs72J7FxtM2WAKIFvczQRkk836Rd4O6LHN7/6rsk+0jcY/ACo6wDrqIB7Q47AVh62k3yWOewJoVy86cC4A0OPIS0de9mitQ3eHAnLsd9l6HgIUZ+gzvf6uv9NGzxRAr3X/d9K7kocA1Wx5Fp3iegIAbWp/BJ3KBTwEqPgNVJlOxPCTAehAFS5OkNNLtxTiM6TO/3pK0WIAXTF0K0EVWypCTwAghrpWKQ9QY0OJJVoKRM9EQM0M5VZmqRQ9SYCeDXvzoHOxFEvh6AEojFGn5i9F1PBIQE+B3VK1NxvQs3nX5gl0rjdz9S7u9fr2bl0JQE+lQ3S0KBLQsYrvrnuPVkQCOlz99/ZB7pW3AnSlJ17omIiLHAqoQvcUT7X+WqOel9AzAhBDQU9HiwJiKOUVTV1AGEW83asOaLih+r0TAGisoYiuyQA0jVFQpyQBmsAorjvyADU2lNgXkYD6McrthWBAPRil1z8eUC6jHpVvAiiLUaeatwJUXFLLUvcEVEpS7wo3B+SjQYCszwKooyoVA0gAEoAEIAFIBCABSAASgEQAEoAEIAFIBCABSAASgEQAEoAEIAFIAFIFAUgAksT8B8fuh+yWzD+6AAAAAElFTkSuQmCC")
PWA_ICON_512 = _b64.b64decode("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")
PWA_MANIFEST = json.dumps({
    "name": "Armada — MaximaLabs",
    "short_name": "Armada",
    "start_url": "/bus/console",
    "scope": "/bus/",
    "display": "standalone",
    "background_color": "#0d1117",
    "theme_color": "#0d1117",
    "icons": [
        {"src": "/bus/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/bus/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}
    ],
}, separators=(",", ":"))
# SW minimum untuk installability: passthrough, tanpa cache — console dinamis.
PWA_SW = (
    "self.addEventListener(\"install\",e=>self.skipWaiting());"
    "self.addEventListener(\"activate\",e=>e.waitUntil(clients.claim()));"
    "self.addEventListener(\"fetch\",()=>{});"
)


def token() -> str:
    # Dibaca dari environment systemd (EnvironmentFile, mode 640 root:admin),
    # bukan dari disk: service jalan sebagai `admin` dan tidak perlu hak baca
    # ke /etc/warroom.
    return os.environ.get("BUS_TOKEN", "").strip()


def agent_tokens() -> dict:
    """token -> nama agent. File JSON, dibaca ulang tiap request (rotasi tanpa restart)."""
    try:
        with open(AGENTS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        toks = data.get("tokens") or {}
        return {str(v).strip(): str(k).strip() for k, v in toks.items() if str(v).strip()}
    except Exception:
        return {}


def enroll_agent(host: str, name: str) -> str:
    """Daftarkan agen baru di registry file — hanya dipanggil identitas master.

    Registry hidup di BUS_TOKENS_FILE; ditulis atomik (tmp+replace) di bawah
    lock karena server threading. Token tampil sekali di respons enroll;
    tidak ada endpoint untuk membacanya kembali.
    """
    if not _NAME_RE.match(host or "") or not _NAME_RE.match(name or ""):
        raise ValueError("nama host/agen tak sah")
    with _AGENTS_LOCK:
        try:
            with open(AGENTS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            # fresh install saja yang boleh mulai dari registry kosong;
            # file korup harus gagal keras, bukan ditimpa diam-diam
            data = {"tokens": {}}
        except Exception as e:
            raise RuntimeError(f"registry tak terbaca: {e}") from e
        if not isinstance(data, dict) or not isinstance(data.get("tokens"), dict):
            raise RuntimeError("format registry tak dikenal")
        toks = data.setdefault("tokens", {})
        if name in toks:
            raise ValueError("sudah ada")
        tok = "bus-" + secrets.token_hex(32)
        toks[name] = tok
        parent = os.path.dirname(AGENTS_PATH)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = AGENTS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.chmod(tmp, 0o600)
        os.replace(tmp, AGENTS_PATH)
    return tok


def db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB, timeout=15)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS msg (
            seq      INTEGER PRIMARY KEY AUTOINCREMENT,
            ts       REAL NOT NULL,
            topic    TEXT NOT NULL,
            agent    TEXT NOT NULL,
            host     TEXT DEFAULT '',
            kind     TEXT DEFAULT 'note',
            text     TEXT NOT NULL,
            refs     TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_topic_seq ON msg(topic, seq);
        CREATE TABLE IF NOT EXISTS cursor (
            agent TEXT NOT NULL,
            topic TEXT NOT NULL,
            seq   INTEGER NOT NULL,
            PRIMARY KEY (agent, topic)
        );
        CREATE TABLE IF NOT EXISTS job (
            id           TEXT PRIMARY KEY,
            host         TEXT NOT NULL,
            agent        TEXT NOT NULL,
            kind         TEXT NOT NULL DEFAULT 'exec',
            mode         TEXT NOT NULL DEFAULT 'allow',
            argv         TEXT NOT NULL,
            dedupe       TEXT,
            priority     INTEGER NOT NULL DEFAULT 50,
            after_id     TEXT,
            ttl_sec      INTEGER NOT NULL DEFAULT 86400,
            timeout_sec  INTEGER NOT NULL DEFAULT 300,
            state        TEXT NOT NULL DEFAULT 'queued',
            lease_until  REAL,
            claim_agent  TEXT,
            claim_host   TEXT,
            cancel_req   INTEGER NOT NULL DEFAULT 0,
            exit_code    INTEGER,
            stdout       TEXT,
            stderr       TEXT,
            ts_post      REAL NOT NULL,
            ts_claim     REAL,
            ts_done      REAL
        );
        CREATE INDEX IF NOT EXISTS idx_job_claim ON job(host, state, priority, ts_post);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_job_dedupe ON job(dedupe) WHERE dedupe IS NOT NULL;
        CREATE TABLE IF NOT EXISTS schedule (
            id         TEXT PRIMARY KEY,
            host       TEXT NOT NULL,
            agent      TEXT NOT NULL,
            mode       TEXT NOT NULL DEFAULT 'allow',
            argv       TEXT NOT NULL,
            every_sec  INTEGER NOT NULL,
            next_due   REAL NOT NULL,
            enabled    INTEGER NOT NULL DEFAULT 1
        );
    """)
    # migrasi ringan untuk DB lama
    cols = {r[1] for r in con.execute("PRAGMA table_info(job)")}
    if "env_profile" not in cols:
        con.execute("ALTER TABLE job ADD COLUMN env_profile TEXT")
    return con


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # senyap; journal sudah cukup
        pass

    def _send(self, code: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth(self) -> bool:
        supplied = (self.headers.get("X-Bus-Token", "") or "").strip()
        mapping = agent_tokens()
        if supplied and supplied in mapping:
            self.identity = mapping[supplied]
            return True
        want = token()
        if not want:
            self._send(500, {"error": "server token belum diset"})
            return False
        if supplied != want:
            self._send(401, {"error": "token salah"})
            return False
        self.identity = "*"  # token lama = master, boleh bertindak atas nama agent mana pun
        return True

    def _agent_allowed(self, requested: str) -> bool:
        ident = getattr(self, "identity", "*")
        return ident == "*" or not requested or requested == ident

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def do_GET(self) -> None:
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}

        if u.path == "/bus/health":
            return self._send(200, {"ok": True, "ts": time.time()})
        if u.path == "/bus/ui":
            return self._ui()
        if u.path == "/bus/console":
            return self._console()
        if u.path == "/bus/manifest.json":
            return self._static_json(PWA_MANIFEST)
        if u.path == "/bus/sw.js":
            return self._static_bytes(PWA_SW.encode(), "text/javascript; charset=utf-8")
        if u.path == "/bus/icon-192.png":
            return self._static_bytes(PWA_ICON_192, "image/png")
        if u.path == "/bus/icon-512.png":
            return self._static_bytes(PWA_ICON_512, "image/png")
        if not self._auth():
            return

        con = db()
        if u.path == "/bus/messages":
            topic = q.get("topic", "warroom")
            limit = min(int(q.get("limit", 50)), 500)
            since = q.get("since")
            agent = q.get("agent")
            cur = con.execute(
                "SELECT seq,ts,topic,agent,host,kind,text,refs FROM msg "
                "WHERE topic=? AND seq>? ORDER BY seq LIMIT ?",
                (topic, int(since or 0), limit),
            )
            rows = [dict(zip(("seq", "ts", "topic", "agent", "host", "kind", "text", "refs"), r, strict=True))
                    for r in cur.fetchall()]
            out = {"topic": topic, "count": len(rows), "messages": rows}
            if agent:
                # tandai sudah dibaca sampai pesan terakhir
                if rows:
                    last = rows[-1]["seq"]
                    con.execute(
                        "INSERT INTO cursor(agent,topic,seq) VALUES(?,?,?) "
                        "ON CONFLICT(agent,topic) DO UPDATE SET seq=excluded.seq",
                        (agent, topic, last),
                    )
                    con.commit()
                out["read_until"] = rows[-1]["seq"] if rows else int(since or 0)
            return self._send(200, out)

        if u.path == "/bus/unread":
            agent = q.get("agent", "")
            con2 = db()
            rows = con2.execute("""
                SELECT m.topic, COUNT(*) FROM msg m
                LEFT JOIN cursor c ON c.agent=? AND c.topic=m.topic
                WHERE m.seq > COALESCE(c.seq,0) AND m.agent != ?
                GROUP BY m.topic
            """, (agent, agent)).fetchall()
            return self._send(200, {"agent": agent,
                                    "unread": [{"topic": t, "n": n} for t, n in rows]})

        if u.path == "/bus/topics":
            rows = con.execute(
                "SELECT topic, COUNT(*), MAX(ts) FROM msg GROUP BY topic ORDER BY MAX(ts) DESC"
            ).fetchall()
            return self._send(200, {"topics": [{"topic": t, "n": n, "last_ts": ts}
                                               for t, n, ts in rows]})

        if u.path == "/bus/job/claim":
            host = q.get("host", "")
            now = time.time()
            cur = con.execute(
                "SELECT id, argv, mode, timeout_sec, agent, env_profile FROM job "
                "WHERE state='queued' AND (host=? OR host='*') "
                "AND (after_id IS NULL OR after_id IN "
                "  (SELECT id FROM job WHERE state='done')) "
                "ORDER BY priority, ts_post LIMIT 1", (host,))
            row = cur.fetchone()
            if not row:
                return self._send(200, {})
            jid = row[0]
            n = con.execute(
                "UPDATE job SET state='claimed', lease_until=?, "
                "claim_agent=?, claim_host=?, ts_claim=? "
                "WHERE id=? AND state='queued'",
                (now + 300, self.identity, host, now, jid)).rowcount
            con.commit()
            if not n:
                return self._send(200, {})
            return self._send(200, {"id": jid, "argv": json.loads(row[1]),
                                    "mode": row[2], "timeout_sec": row[3],
                                    "agent": row[4], "env_profile": row[5]})

        if u.path == "/bus/job/status":
            row = con.execute(
                "SELECT state, cancel_req, exit_code FROM job WHERE id=?",
                (q.get("id", ""),)).fetchone()
            if not row:
                return self._send(404, {"error": "tidak ada"})
            return self._send(200, {"state": row[0], "cancel_req": bool(row[1]),
                                    "exit_code": row[2]})

        if u.path == "/bus/job/output":
            row = con.execute(
                "SELECT state, exit_code, stdout, stderr FROM job WHERE id=?",
                (q.get("id", ""),)).fetchone()
            if not row:
                return self._send(404, {"error": "tidak ada"})
            return self._send(200, {"state": row[0], "exit_code": row[1],
                                    "stdout": row[2] or "", "stderr": row[3] or ""})

        if u.path == "/bus/job/list":
            st = q.get("state")
            w = "WHERE state=?" if st else ""
            rows = con.execute(
                "SELECT id, host, agent, mode, state, claim_agent, exit_code, "
                "ts_post, ts_done FROM job " + w +
                " ORDER BY ts_post DESC LIMIT 100", (st,) if st else ()).fetchall()
            keys = ("id","host","agent","mode","state","claim_agent",
                    "exit_code","ts_post","ts_done")
            return self._send(200, {"jobs": [dict(zip(keys, r)) for r in rows]})

        if u.path == "/bus/agents":
            rows = con.execute(
                "SELECT agent, host, COUNT(*), MAX(ts) FROM msg GROUP BY agent, host"
            ).fetchall()
            return self._send(200, {"agents": [{"agent": a, "host": h, "n": n, "last_ts": ts}
                                               for a, h, n, ts in rows]})
        return self._send(404, {"error": "tidak ada"})

    def _ui(self) -> None:
        now = time.time()
        con = db()
        hosts = {}
        for topic, ts in con.execute(
                "SELECT topic, MAX(ts) FROM msg WHERE topic LIKE 'health/%' "
                "GROUP BY topic").fetchall():
            hosts[topic.split("/", 1)[1]] = now - ts
        jobs = con.execute(
            "SELECT id, host, agent, mode, state, exit_code, ts_post "
            "FROM job ORDER BY ts_post DESC LIMIT 25").fetchall()
        esc = lambda v: html_lib.escape(str(v), quote=True)
        tr = "".join(
            f"<tr class='{esc(r[4])}'><td>{esc(r[0][:20])}</td><td>{esc(r[1])}</td>"
            f"<td>{esc(r[2])}</td><td>{esc(r[3])}</td><td>{esc(r[4])}</td>"
            f"<td>{esc(r[5]) if r[5] is not None else ''}</td>"
            f"<td>{int(now - r[6])}d lalu</td></tr>" for r in jobs)
        th = "".join(
            f"<tr class='{('stale' if a > 300 else 'ok')}'>"
            f"<td>{esc(h)}</td><td>{int(a)} dtk lalu</td></tr>"
            for h, a in sorted(hosts.items()))
        html = f"""<!doctype html><html><head><meta charset=utf-8>
<title>Armada — status</title><meta http-equiv=refresh content=30>
<style>body{{font:14px/1.5 monospace;background:#0d1117;color:#c9d1d9;padding:2em}}
table{{border-collapse:collapse;margin:1em 0}}td,th{{border:1px solid #30363d;padding:4px 10px}}
.ok td{{color:#3fb950}}.stale td{{color:#f85149}}.done td{{color:#8b949e}}
.queued td{{color:#d29922}}.claimed td{{color:#58a6ff}}h1{{font-size:1.3em}}</style>
</head><body><h1>Armada — status armada</h1>
<h2>Host (heartbeat)</h2><table><tr><th>host</th><th>terakhir</th></tr>{th or '<tr><td colspan=2>belum ada</td></tr>'}</table>
<h2>Job terakhir</h2><table><tr><th>id</th><th>host</th><th>agen</th><th>mode</th><th>state</th><th>exit</th><th>diposting</th></tr>{tr or '<tr><td colspan=7>belum ada</td></tr>'}</table>
<p style=color:#8b949e>refresh 30d · armada by MaximaLabs</p></body></html>"""
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _static_json(self, text: str) -> None:
        self._static_bytes(text.encode(), "application/json; charset=utf-8")

    def _static_bytes(self, body: bytes, ctype: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _console(self) -> None:
        # Konsol exec via browser (hp): token tetap di sessionStorage,
        # perintah di-split menjadi argv mentah — tanpa shell, tetap tunduk
        # policy deny-first node.
        html = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<link rel=manifest href="/bus/manifest.json">
<meta name=theme-color content="#0d1117">
<meta name=mobile-web-app-capable content="yes">
<meta name=apple-mobile-web-app-capable content="yes">
<meta name=apple-mobile-web-app-title content="Armada">
<link rel=apple-touch-icon href="/bus/icon-192.png">
<title>Armada — console</title>
<style>body{font:15px/1.5 monospace;background:#0d1117;color:#c9d1d9;padding:1.2em;max-width:56em;margin:auto}
input,button{font:inherit;background:#161b22;color:#c9d1d9;border:1px solid #30363d;padding:8px;border-radius:6px;width:100%%;box-sizing:border-box;margin:3px 0}
button{background:#238636;color:#fff;cursor:pointer}button:disabled{background:#30363d}
pre{background:#161b22;border:1px solid #30363d;border-radius:6px;padding:10px;white-space:pre-wrap;word-break:break-all;max-height:22em;overflow:auto}
.row{display:flex;gap:6px}.row input{margin:0}.lbl{color:#8b949e;font-size:.85em}
.st-ok{color:#3fb950}.st-bad{color:#f85149}</style></head><body>
<h1>Armada console</h1>
<div class=lbl>token bus (master/agen) — tersimpan sesi ini saja</div>
<input id=tok type=password placeholder="X-Bus-Token" autocomplete=off>
<div class=row><input id=host placeholder="host — mis. laptop" style="flex:1"><input id=cmd placeholder="perintah argv" style="flex:3"></div>
<button id=go onclick="run()">Kirim job</button>
<div class=lbl id=stat></div><pre id=out>output tampil di sini</pre>
<script>
if('serviceWorker' in navigator){navigator.serviceWorker.register('/bus/sw.js').catch(()=>{})}
var tok=document.getElementById('tok'),st=document.getElementById('stat');
tok.value=sessionStorage.getItem('busTok')||'';
tok.onchange=function(){sessionStorage.setItem('busTok',tok.value)};
function H(){return{'Content-Type':'application/json','X-Bus-Token':tok.value}}
function say(m,bad){st.textContent=m;st.className='lbl '+(bad?'st-bad':'st-ok')}
function run(){
 var host=document.getElementById('host').value.trim(),cmd=document.getElementById('cmd').value;
 if(!tok.value||!host||!cmd){say('token, host, perintah wajib',1);return}
 say('mengirim…');
 fetch('/bus/job/post',{method:'POST',headers:H(),body:JSON.stringify({host:host,argv:cmd.split(/\\s+/).filter(Boolean),mode:'allow',timeout_sec:120})})
 .then(function(r){return r.json()}).then(function(j){
   if(!j.id){say('gagal: '+(j.error||'?'),1);return}
   say('job '+j.id.slice(0,18)+' queued — menunggu node…');poll(j.id,0)
 }).catch(function(e){say('jaringan: '+e,1)})
}
function poll(id,n){
 if(n>40){say('timeout menunggu (2 mnt)',1);return}
 fetch('/bus/job/output?id='+id,{headers:H()}).then(function(r){return r.json()}).then(function(j){
   if(j.state==='done'){
     document.getElementById('out').textContent=(j.stdout||'')+(j.stderr?'\n--- stderr ---\n'+j.stderr:'')||'(kosong)';
     say('done — exit '+j.exit_code,j.exit_code!==0);return}
   if(j.error){say(j.error,1);return}
   say('state: '+j.state+' …');setTimeout(function(){poll(id,n+1)},3000)
 }).catch(function(e){say('jaringan: '+e,1)})
}
</script>
<p class=lbl>argv split whitespace, dicocokkan per-token oleh policy node (deny-first) · tanpa pipe shell · armada by MaximaLabs</p>
</body></html>"""
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in ("/bus/post", "/bus/job/post",
                        "/bus/job/result", "/bus/job/cancel",
                        "/bus/enroll"):
            return self._send(404, {"error": "tidak ada"})
        if not self._auth():
            return
        b = self._body()

        if path == "/bus/enroll":
            # Registry agen adalah root of trust — token agen biasa tak boleh
            # memint token baru (eskalasi hak). Hanya master (identity "*").
            if self.identity != "*":
                return self._send(403, {"error": "hanya master boleh enroll"})
            host = b.get("host") or ""
            name = b.get("agent") or f"wr-node-{host}"
            if not isinstance(host, str) or not isinstance(name, str):
                return self._send(400, {"error": "host/agent harus string"})
            host, name = host.strip(), name.strip()
            if len(name) > 64 and not b.get("agent"):
                return self._send(400, {"error": "nama default kepanjangan "
                                                 "— pakai --agent <nama≤64>"})
            try:
                tok = enroll_agent(host, name)
            except ValueError as e:
                code = 409 if str(e) == "sudah ada" else 400
                return self._send(code, {"error": str(e)})
            except Exception as e:
                return self._send(500, {"error": f"enroll gagal: {e}"})
            # baris audit: siapa mendaftarkan siapa — token tak pernah dicatat
            con = db()
            con.execute(
                "INSERT INTO msg(ts,topic,agent,host,kind,text,refs) "
                "VALUES(?,?,?,?,?,?,?)",
                (time.time(), "audit",
                 "master" if self.identity == "*" else self.identity,
                 host, "enroll",
                 json.dumps({"agent": name, "by": self.identity}), "[]"))
            con.commit()
            return self._send(200, {"ok": True, "agent": name,
                                    "token": tok, "host": host})

        if path == "/bus/job/post":
            argv = b.get("argv")
            if not isinstance(argv, list) or not argv or not all(
                    isinstance(a, str) for a in argv):
                return self._send(400, {"error": "argv wajib array string"})
            jid = b.get("id") or f"{int(time.time())}-{os.urandom(4).hex()}"
            dd = b.get("dedupe")
            if dd:
                old = db().execute(
                    "SELECT id,state FROM job WHERE dedupe=?", (dd,)).fetchone()
                if old:
                    return self._send(200, {"id": old[0], "state": old[1],
                                            "deduped": True})
            con = db()
            con.execute(
                "INSERT INTO job(id,host,agent,kind,mode,argv,dedupe,priority,"
                "after_id,ttl_sec,timeout_sec,env_profile,state,ts_post) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'queued',?)",
                (jid, (b.get("host") or "")[:64], self.identity[:64],
                 (b.get("kind") or "exec")[:24], (b.get("mode") or "allow")[:24],
                 json.dumps(argv), dd, int(b.get("priority") or 50),
                 b.get("after_id"), int(b.get("ttl_sec") or 86400),
                 int(b.get("timeout_sec") or 300),
                 (b.get("env_profile") or "")[:64] or None, time.time()))
            con.commit()
            return self._send(200, {"id": jid, "state": "queued"})

        if path == "/bus/job/result":
            jid = b.get("id") or ""
            con = db()
            row = con.execute(
                "SELECT state, claim_agent FROM job WHERE id=?", (jid,)).fetchone()
            if not row or row[0] != "claimed" or (
                    self.identity != "*" and row[1] != self.identity):
                return self._send(409, {"error": "bukan job-mu / sudah selesai"})
            con.execute(
                "UPDATE job SET state='done', exit_code=?, stdout=?, stderr=?, "
                "ts_done=? WHERE id=?",
                (b.get("exit_code"), (b.get("stdout") or "")[-65536:],
                 (b.get("stderr") or "")[-65536:], time.time(), jid))
            con.execute(
                "INSERT INTO msg(ts,topic,agent,host,kind,text,refs) "
                "VALUES(?,?,?,?,?,?,?)",
                (time.time(), f"job/{jid}", self.identity[:64], "",
                 "result", json.dumps({"exit_code": b.get("exit_code"),
                                       "stdout": (b.get("stdout") or "")[-4000:],
                                       "stderr": (b.get("stderr") or "")[:4000]}),
                 "[]"))
            con.commit()
            return self._send(200, {"ok": True})

        if path == "/bus/job/cancel":
            jid = b.get("id") or ""
            con = db()
            row = con.execute("SELECT state FROM job WHERE id=?", (jid,)).fetchone()
            if not row:
                return self._send(404, {"error": "tidak ada"})
            if row[0] == "queued":
                con.execute("UPDATE job SET state='cancelled' WHERE id=?", (jid,))
            elif row[0] == "claimed":
                con.execute("UPDATE job SET cancel_req=1 WHERE id=?", (jid,))
            con.commit()
            return self._send(200, {"ok": True})

        text = (b.get("text") or "").strip()
        if not text:
            return self._send(400, {"error": "text wajib"})
        if len(text) > MAX_TEXT:
            return self._send(400, {"error": f"text > {MAX_TEXT} karakter"})
        agent = (b.get("agent") or "anonymous").strip()[:64]
        if not self._agent_allowed(agent):
            return self._send(403, {"error": f"token milik '{getattr(self, 'identity', '?')}', "
                                             f"tidak boleh post sebagai '{agent}'"})
        topic = (b.get("topic") or "warroom").strip()[:64]
        con = db()
        cur = con.execute(
            "INSERT INTO msg(ts,topic,agent,host,kind,text,refs) VALUES(?,?,?,?,?,?,?)",
            (time.time(), topic, agent, (b.get("host") or "")[:64],
             (b.get("kind") or "note")[:24], text, json.dumps(b.get("refs") or [])),
        )
        con.commit()
        return self._send(200, {"ok": True, "seq": cur.lastrowid, "topic": topic})


if __name__ == "__main__":
    def _reaper() -> None:
        while True:
            time.sleep(60)
            try:
                now = time.time()
                con = db()
                con.execute(
                    "UPDATE job SET state='queued', lease_until=NULL, "
                    "claim_agent=NULL, claim_host=NULL, ts_claim=NULL "
                    "WHERE state='claimed' AND lease_until<?", (now,))
                con.execute(
                    "UPDATE job SET state='expired' WHERE state='queued' "
                    "AND ts_post + ttl_sec < ?", (now,))
                con.execute(
                    "UPDATE job SET state='cancelled' WHERE after_id IN "
                    "(SELECT id FROM job WHERE state IN ('failed','cancelled'))"
                    " AND state='queued'")
                due = con.execute(
                    "SELECT id,host,agent,mode,argv,every_sec FROM schedule "
                    "WHERE enabled=1 AND next_due<?", (now,)).fetchall()
                for sid, shost, sagent, smode, sargv, sev in due:
                    con.execute(
                        "INSERT INTO job(id,host,agent,kind,mode,argv,state,ts_post) "
                        "VALUES(?,?,?,'sched',?,?,'queued',?)",
                        (f"{sid}-{int(now)}", shost, sagent, smode, sargv, now))
                    con.execute("UPDATE schedule SET next_due=? WHERE id=?",
                                (now + sev, sid))
                con.commit()
            except Exception:
                pass

    threading.Thread(target=_reaper, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()