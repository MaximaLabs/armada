# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/id/1.1.0/).
Proyek ini mengikuti penomoran fase (P0–Pn): rencana awal P0–P4 ada di
`docs/superplan-armada-agen.md`, kelanjutan P5+ ada di `docs/roadmap.md`;
bukan semver — versi daemon ada di `node/wr_node.py` (`VERSION`).

## [Unreleased]

> P4 sudah masuk `main`, tetapi belum ada tag/release `p4`. Isi fase ini
> sengaja tetap di `[Unreleased]` sampai checklist `docs/releasing.md`
> dijalankan.

### Changed
- **P4 selesai — bus v2 jadi produksi** (:8810): instance interim :8811
  dihentikan; nginx `webdock` memproksi `/bus/` publik dengan
  `location = /bus/ui → 403` (info-leak hostname) — detail `docs/deploy-p2.md`.
- Branch protection `main`: PR + 1 review wajib. CI berjalan pada PR/push,
  tetapi required status check belum dikunci di pengaturan proteksi branch.

### Added
- Enrollment node tanpa jumphost: `POST /bus/enroll` master-only +
  `armada enroll` yang mencetak bootstrap `ops/install.sh`; registry korup
  gagal keras dan tidak ditimpa diam-diam.
- Console browser `/bus/console`, PWA installable (manifest/service worker/
  ikon), dan endpoint `/bus/job/output` untuk membaca hasil akhir.
- Telegram bot `bot/tg_bot.py`: long-polling outbound, whitelist `chat_id`,
  scoped token, dan unit systemd contoh.
- Tes integrasi `tests/test_bus_api.py`: spawn bus nyata di subprocess untuk
  kontrak auth, append-only, siklus job, dedupe, cancel, kepemilikan hasil,
  output, console/PWA, dan enrollment.
- Tes unit `tests/test_tg_bot.py` dan `tests/test_cli.py`.
- CI: `ci` workflow — kompilasi + tes di Python 3.10–3.15, art build
  deterministik di Node 26, jaga file secret.
- Dokumen komunitas: LICENSE (MIT), CONTRIBUTING, SECURITY (threat model +
  cara lapor), AGENTS, CHANGELOG, PR/issue templates.
- `Makefile` (`test`, `compile`, `art`, `clean`) + `ops/install.sh`.
- README baru: gambaran produk, quickstart, capability ladder, model keamanan.

### Fixed
- `armada health` tidak lagi melaporkan "ok" saat bus menjawab 401 —
  status code kini dibandingkan eksplisit.
- Console dan Telegram bot mengirim argv mentah split-whitespace; tidak ada
  `sh -c` tersembunyi, sehingga strict-match policy node tetap menang.
- Policy node di-hot-reload saat file berubah — grant/deny baru berlaku tanpa
  restart daemon.
- `armada note -t <topik>` kini benar-benar memakai topik yang diminta.
- SyntaxWarning `invalid escape sequence` pada HTML console dihilangkan
  tanpa mengubah regex yang diterima browser.

### Removed
- `bus/_patch_tokens.py` — skrip migrasi sekali pakai dengan path produksi
  hardcode; fungsinya sudah jadi bagian `bus/server.py` sejak P0.
- `__pycache__/` yang ikut ter-commit; kini di-`.gitignore`.

## Sebelumnya (fase implementasi)

- **P0** — `bus/` diimpor dari produksi apa adanya (`ebdda2d`).
- **P1** — `wr-node` v0.1: heartbeat + snapshot + exec allowlist (`bd903ff`).
- **P2** — job queue + schedule + reaper + dedupe + cancel + `after_id` (`0ec9539`);
  `/bus/ui` (`4bfcdf0`); `armada` CLI (`de1eaae`).
- **P3** — capability ladder penuh (`user`/`root`/`sandbox`+docker),
  `env_profile`, streaming output, cancel saat eksekusi, kill switch
  (`c5e64e5`, `3766738`); node live di 3 host produksi (`453b7c5`).
- Figur "The Dispatch Bench" untuk README (`db87dac`).
