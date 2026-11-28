# Roadmap Armada — plan of record (per 29 Nov 2026)

> Melanjutkan `docs/superplan-armada-agen.md` (P0–P3). Dokumen ini adalah
> sumber kebenaran urutan kerja; diperbarui setiap fase selesai atau keputusan
> owner berubah. Riset yang melandasi: `docs/research/2026-11-28-competitive-landscape.md`.

## Positioning (dikunci owner, 28–29 Nov)

**Armada = agent control plane for fleets: orchestrate any agent, execute on
any server, enforce at every node.**

```
L5  Orchestration — ACP client: kendarai agent apa pun dari hp/console
L4  Integration   — MCP server: harness lain memakai armada sebagai rails
L3  Surface       — console PWA / Telegram bot / CLI
L2  Substrate     — bus + node + policy enforcement    ← MOAT
L1  Transport     — outbound 443 self-owned, tembus firewall
```

Prinsip: orchestrate, never reimplement agents. Setiap PR dinilai terhadap
dua pertanyaan: mendekatkan visi ini? memperkuat atau melemahkan
policy-as-boundary?

## Sudah selesai (P0–P4)

- P0–P3: bus append-only, wr-node outbound-only, job queue, capability
  ladder, enrollment, fleet polywarroom+laptop+cyber1 (lihat superplan lama)
- P4 (28 Nov): web console, PWA installable, Telegram bot (scoped token,
  whitelist chat), `bus.maximalabs.tech` HTTPS + security headers,
  raw-argv exec, policy hot-reload, fleet nyata 6+ node

## Fase berikutnya

### P5 — Fleet hygiene + onboarding time-to-first-value

Tujuan: semua node konsisten, enroll node baru semudah pinggy (satu command).

- [ ] Update binary semua node lama (cyber1, ioh-vps, vps-dash, boxd) ke versi
      hot-reload — **sedang berjalan 29 Nov**
- [ ] Sinkronisasi kartu server/policy per host; grant minimal per host
      terdokumentasi
- [ ] `armada enroll` end-to-end: satu command di host baru → node terdaftar,
      systemd terpasang, policy default paling pelit
- [ ] Verifikasi: node baru muncul di `/hosts` dalam < 2 menit dari nol

### P6 — Security hardening (GATE wajib sebelum open source)

Tujuan: threat model terdokumentasi dan gap besar tertutup. Ini pembangunan
moat, bukan beban — enforcement adalah alasan orang mempercayai armada.

- [ ] Token registry di-hash (bukan plaintext di bus)
- [ ] Scrubbing/retention stdout job (output bisa mengandung secret)
- [ ] Approval flow human-in-the-loop untuk mode destruktif (curi pola
      approve/deny hermes di chat)
- [ ] SECURITY.md + threat model publik: batasan jujur, model single-tenant
      self-hosted
- [ ] Audit ulang deny-first: deny_always menang, `sh -c` tidak bisa
      menyelundup
- [ ] Verifikasi: checklist SECURITY.md tercentang, tes red-team mini hijau

### P7 — Durability + sessions first-class

Tujuan: job selamat restart bus/node; console/bot/harness berbagi sesi yang
sama (curi bentuk event-sourced T3 + gateway-centric hermes).

- [ ] Materialisasi `lease_until`: job yatim kembali ke antrian
- [ ] Serialized command → event tanpa I/O → commit atomik → effect worker
- [ ] Session sebagai objek first-class; surface menempel sebagai view
- [ ] Verifikasi: kill bus di tengah job → recovery benar; sesi terlihat
      sama dari console dan bot

### P8 — MCP server

Tujuan: setiap harness (Claude Code, hermes, Devin, T3) bisa memakai armada
sebagai execution layer tanpa mengubah kode mereka.

- [ ] MCP server mengekspos: list hosts, host status, run job, job result —
      semuanya tetap melewati policy node
- [ ] Scoped token per consumer harness
- [ ] Verifikasi: Claude Code/hermes nyata menjalankan job lewat MCP,
      perintah di luar policy tetap exit 126

### P9 — Interactive shell relay (mode audited terpisah)

Tujuan: terminal interaktif dari console/PWA — pengganti Termius, head-to-head
dengan pinggy, TANPA melemahkan model allowlist.

- [ ] Kanal streaming terpisah dari store-and-forward (bukan jalur batch)
- [ ] Mode relay adalah grant eksplisit terpisah, audit lengkap per sesi
      (siapa, kapan, host apa, rekaman input/output)
- [ ] Verifikasi: shell interaktif dari PWA di hp; host tanpa grant relay
      menolak; audit trail lengkap

### P10 — ACP orchestration client

Tujuan: kendarai Claude Code/hermes/Codex apa adanya dari console/mobile.
Mahkota visi — dibangun di atas P7/P9.

- [ ] Riset implementasi (sedang berjalan 29 Nov — hasil menentukan detail)
- [ ] Relay stdio/transport agent lewat node daemon
- [ ] Session continuity lintas surface (mulai di desktop, lanjut di hp)
- [ ] Verifikasi: approve/steer agent nyata dari hp saat agent berjalan di
      node remote

### P11 — Open source launch

- [ ] README/front-door final, demo gif/video, onboarding satu command
- [ ] CI release artifacts, versioning policy
- [ ] Publikasi + posture responsif issue/PR eksternal

## Track paralel: migrasi control plane ke VPS dedicated

Bus pindah dari polywarroom ke VPS dedicated (kandidat: Tencent lightweight)
— separasi blast radius dari server trading produksi. Tidak blocking fase
mana pun; dikerjakan saat VPS tersedia. Prinsip deployment: systemd +
python3 polos, BUKAN docker/PaaS — host control plane harus membosankan.
Langkah: repoint DNS `bus.maximalabs.tech`, re-cert, update `BUS_URL` semua
node, verifikasi heartbeat, decommission bus lama.

## Non-goals eksplisit

- Tidak membangun agent/LLM brain sendiri
- Tidak menjadi SaaS multi-tenant (posture: self-hosted single-tenant)
- Tidak depend pada tunnel pihak ketiga sebagai path default
