"""tg-bot — jembatan Telegram <-> bus armada. Satu file, stdlib murni.

Owner mengirim perintah dari Telegram mana pun (hp wifi kantor pun tembus —
long-polling keluar 443, tanpa port masuk). Bot meneruskan ke bus sebagai
job exec biasa: policy deny-first node tetap menang, bot tidak menambah
capability apa pun.

Batas keamanan: hanya chat_id di TG_ALLOWED yang dilayani — token bus tidak
pernah keluar dari mesin ini. Token Telegram & bus dibaca dari env/file
systemd (mode 600), tidak pernah dari repo.

Env wajib: TG_TOKEN, TG_ALLOWED (chat_id, koma). Opsional:
  BUS_URL (default https://polywarroom.vps.webdock.cloud/bus), BUS_TOKEN.

Perintah di Telegram:
  /run <host> <argv>             — jalankan di host, output dibalas
  /hosts                         — heartbeat armada
  /jobs                          — 10 job terakhir
  /help                          — ringkasan
"""
import json
import os
import time
import urllib.parse
import urllib.request

TG_TOKEN = os.environ.get("TG_TOKEN", "")
ALLOWED = {c.strip() for c in os.environ.get("TG_ALLOWED", "").split(",") if c.strip()}
BUS_URL = os.environ.get("BUS_URL", "https://polywarroom.vps.webdock.cloud/bus").rstrip("/")
BUS_TOKEN = os.environ.get("BUS_TOKEN", "")
TG_API = f"https://api.telegram.org/bot{TG_TOKEN}"

POLL_TIMEOUT = 25          # long-poll telegram
JOB_WAIT_MAX = 100         # detik menunggu node selesai
OUT_MAX = 3400             # batas pesan telegram 4096 — sisakan margin

HELP = ("Armada bot.\n"
        "/run <host> <argv> — contoh: /run laptop df -h\n"
        "/hosts — status armada\n"
        "/jobs — job terakhir\n"
        "Tanpa pipe shell — argv mentah dicocokkan per-token oleh policy node (deny-first).")


def http(url, body=None, token=None, timeout=30):
    """POST json bila body dict; GET bila None. Balas (status, obj/teks)."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Bus-Token"] = token
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except Exception as e:
        return 0, {"error": str(e)}
    try:
        return 200, json.loads(raw)
    except Exception:
        return 200, {"raw": raw.decode("utf-8", "replace")}


def tg(method, **kw):
    return http(f"{TG_API}/{method}", body=kw, timeout=POLL_TIMEOUT + 10)


def reply(chat_id, text):
    # telegram menolak pesan kosong/kepanjangan — potong di sisi sini
    tg("sendMessage", chat_id=chat_id, text=(text or "(kosong)")[:3900])


# ---------- parsing & format (bagian murni — dites unit) ----------

def parse_run(text):
    """'/run laptop df -h' -> ('laptop', ['df', '-h']); selain itu None.
    argv mentah split whitespace — strict per-token matching node menuntut
    token persis; sh -c akan mengkhianati allowlist deny-first."""
    parts = (text or "").split()
    if len(parts) >= 3 and parts[0].startswith("/run"):
        return parts[1], parts[2:]
    return None


def fmt_output(state, exit_code, stdout, stderr):
    if state != "done":
        return f"state: {state} — node belum selesai / tidak mengambil job."
    out = (stdout or "").strip()
    err = (stderr or "").strip()
    body = out + ("\n--- stderr ---\n" + err if err else "")
    if len(body) > OUT_MAX:
        body = body[:OUT_MAX] + "\n… (dipotong)"
    return f"exit {exit_code}\n{body or '(tanpa output)'}"


def allowed_chat(chat_id):
    return str(chat_id) in ALLOWED


# ---------- aksi ----------

def do_run(chat_id, host, argv):
    st, j = http(f"{BUS_URL}/job/post", token=BUS_TOKEN,
                 body={"host": host, "argv": argv,
                       "mode": "allow", "timeout_sec": 120})
    if st != 200 or not j.get("id"):
        return reply(chat_id, f"gagal kirim job: {j.get('error', st)}")
    jid = j["id"]
    reply(chat_id, f"job {jid[:18]} terkirim ke {host} — menunggu…")
    waited = 0
    while waited < JOB_WAIT_MAX:
        time.sleep(4)
        waited += 4
        st, o = http(f"{BUS_URL}/job/output?id={urllib.parse.quote(jid)}",
                     token=BUS_TOKEN)
        if st == 200 and o.get("state") == "done":
            return reply(chat_id, fmt_output("done", o.get("exit_code"),
                                             o.get("stdout"), o.get("stderr")))
    reply(chat_id, fmt_output("timeout", None, "", ""))


def do_hosts(chat_id):
    st, r = http(f"{BUS_URL}/agents", token=BUS_TOKEN)
    if st != 200:
        return reply(chat_id, f"bus error: {r.get('error', st)}")
    now = time.time()
    lines = [f"{a['host']}/{a['agent']}: aktif {int(now - a['last_ts'])}dtk lalu"
             for a in r.get("agents", [])]
    reply(chat_id, "Armada:\n" + ("\n".join(lines) or "belum ada agent"))


def do_jobs(chat_id):
    st, r = http(f"{BUS_URL}/job/list", token=BUS_TOKEN)
    if st != 200:
        return reply(chat_id, f"bus error: {r.get('error', st)}")
    lines = [f"{j['state'][:1].upper()} {j['host'] or '*'} x{j['exit_code']}"
             f" {j['id'][:14]}" for j in (r.get("jobs") or [])[:10]]
    reply(chat_id, "Job terakhir:\n" + ("\n".join(lines) or "kosong"))


def handle(msg):
    chat = (msg.get("chat") or {}).get("id")
    text = msg.get("text") or ""
    if not chat or not allowed_chat(chat):
        return  # senyap — whitelist adalah batas keamanan
    run = parse_run(text)
    if run:
        return do_run(chat, run[0], run[1])
    if text.startswith("/hosts"):
        return do_hosts(chat)
    if text.startswith("/jobs"):
        return do_jobs(chat)
    reply(chat, HELP)


def main():
    if not TG_TOKEN or not ALLOWED or not BUS_TOKEN:
        raise SystemExit("TG_TOKEN / TG_ALLOWED / BUS_TOKEN belum lengkap")
    offset = 0
    while True:
        try:
            st, r = tg("getUpdates", offset=offset, timeout=POLL_TIMEOUT)
            for upd in (r.get("result") or []):
                offset = max(offset, upd["update_id"] + 1)
                if upd.get("message"):
                    handle(upd["message"])
        except Exception as e:
            print(f"[tg-bot] iterasi gagal: {e}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
