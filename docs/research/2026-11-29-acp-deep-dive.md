# ACP deep-dive — input desain P10 orchestration (29 Nov 2026)

> Riset implementasi Agent Client Protocol untuk fase P10. Sumber primer:
> agentclientprotocol.com (spec), T3 Code, hermes-agent, claude-agent-acp,
> codex-acp, acp-hub, acpx. Bagian "Implikasi" adalah input desain langsung
> untuk `node/acp_client.py`.

## Temuan arsitektur paling penting

**Bangun ACP client di node daemon, BUKAN di bus.** Semua produk orkestrasi
remote (T3, Paseo, hermes) konvergen ke bentuk yang sama: client ACP berjalan
lokal di sebelah agent (machine-speed RPC), yang melintasi jaringan hanya
interaksi human-speed (render, approval, prompt) lewat protokol aplikasi
sendiri. Relay ACP-mentah melintasi jaringan tidak dilakukan siapa pun —
permission round-trip machine-speed akan mati di latency poll.

```
phone/console ──(bus: mailbox, human-speed)──▶ node daemon ──(stdio NDJSON)──▶ claude-agent-acp/codex-acp/hermes acp
     ▲                                                │
     └──── session events + permission requests ◀─────┘
```

## Fakta protokol (v1 stabil)

- Transport: **JSON-RPC 2.0 over stdio**, NDJSON (satu pesan per baris).
  Client men-spawn agent sebagai subprocess. stdout suci untuk protokol,
  stderr untuk log
- **ID request boleh collide antar-arah** — pending map harus keyed per-arah
- Versi dinegosiasikan di `initialize`; stabil = 1. v2 masih draft alpha —
  jangan depend, tapi desain event model agar selamat (state machine
  idle/running)
- v1 `session/prompt` adalah long-lived request (response di akhir turn
  membawa stopReason) — reader/writer harus concurrent penuh
- `session/request_permission` adalah satu-satunya baseline client method —
  agent memanggil client (arah terbalik), client merespons
  allow_once/allow_always/reject_once/reject_always
- **Jangan implement `fs/*`/`terminal/*`**: capability-gated, claude ≥0.18
  dan codex modern tidak memakainya, v2 menghapusnya. Advertise capability
  kosong — hemat ratusan LOC dan satu permukaan serangan
- Remote transport (Streamable HTTP/WS) masih RFD Active, eksperimental —
  bukan fondasi

## Surface area minimal client (terbukti dari implementasi nyata)

Wajib: `initialize`, `session/new`, `session/prompt`, `session/cancel`,
handler `session/update` (agent_message_chunk, tool_call, plan),
`session/request_permission`. Opsional: `authenticate`, `session/load`.

Ukuran realistis **400–800 LOC Python stdlib** — hermes agent-side ~1.200
LOC tapi itu dengan SDK + mapping 25 tools; client-side tanpa fs/terminal
jauh lebih kecil. Konsisten dengan disiplin single-file armada (bus 430,
node 300 LOC). T3 menulis ulang protokolnya sendiri dalam Effect alih-alih
SDK resmi — validasi bahwa wire protocol memang kecil; yang besar lifecycle.
Python SDK resmi depend pydantic — tidak bisa dipakai, tapi examples-nya
blueprint ukuran.

## Jebakan keamanan terbesar — WAJIB dipahami sebelum menulis kode

**Agent ACP mengeksekusi tool DI DALAM prosesnya sendiri — TIDAK melewati
policy engine armada.** Claude Code menulis file/menjalankan bash lewat tool
internal. Titik disposal "the AI proposes, the node disposes" pindah dari
argv-matching ke:

1. **Confinement proses agent** — user dedikasi tanpa sudo, atau lebih kuat:
   mode `sandbox` docker yang sudah ada (network none/read-only per-agent).
   Ini satu-satunya cara enforcement tetap bermakna — dan justru pembeda
   moat vs T3/hermes yang auth-based
2. Permission flow ACP = human-in-the-loop, tapi itu judgment bukan
   enforcement — jangan diperlakukan sebagai security boundary
3. Policy perlu namespace baru untuk agent (adapter mana boleh spawn, cwd
   root mana boleh, sandbox profile wajib); deny_always dievaluasi sebelum
   spawn; tes baru membuktikan deny masih menang untuk jalur spawn agent

## Keputusan desain yang sudah bisa dikunci

1. Implementasi wire **v1** (`protocolVersion: 1`); loop fully-async dua arah
2. Permission → human-in-the-loop lewat bus: request di node → pesan
   approval ke bus (lease/expiry) → console/Telegram tombol → respons balik.
   `always` di-scope per-sesi di node
3. **Streaming chunk tidak butuh transport baru untuk MVP** — agent turn
   berjalan menit-scale; store-and-forward pola streaming job (~5 dtk) cukup.
   ACP orchestration bukan interactive shell — jangan tarik proyek websocket
   ke dalam P10
4. Auth agent pra-otentikasi di node via `env_profile` (ANTHROPIC_API_KEY
   dll dari `~/.config/armada/env/`) — secrets tidak pernah lewat bus
5. Distribusi agent: node butuh Node.js + adapter pinned version; katalog
   agent = data (command/args/env) bukan kode — pola registry T3
6. **Tes: rekam-replay transcript NDJSON sebagai fixture** (pola T3 testkit)
   — CI tidak butuh agent sungguhan

## Jebakan implementasi terdokumentasi

- stdout suci: pre-install adapter (npx print noise saat install pertama)
- Quirk per-adapter nyata (Devin kirim shell-source vs argv) — isolasi di
  tabel profil
- Jangan implement remote RFD; jangan relay stdio mentah bus↔node sebagai
  desain utama (boleh mode debug; referensi benar: acp-hub — unified socket
  + ID remapping + demux by sessionId)
- Windows import deadlock di thread stdin-reader (catatan hermes)

## Terbuka — harus uji empiris sebelum desain final

- **Timeout permission request** di claude-agent-acp/codex-acp — tidak
  terdokumentasi. Uji: gantung permission 10 menit, amati
- Backward-compat v2→v1 negotiation per-adapter
- Evaluasi `acpx` sebagai referensi perilaku (persistent session scoping
  per agentCommand+cwd+name; non-interactive permission default deny/fail)

## Estimasi

`node/acp_client.py` = satu komponen baru 400–800 LOC + integrasi bus kecil
+ approval flow (berbagi dengan P6 item approval) + fixture tests.
Order-of-magnitude sama dengan komponen armada yang ada — BUKAN proyek
multi-ribu-LOC. P10 lebih dekat dari yang terlihat.
