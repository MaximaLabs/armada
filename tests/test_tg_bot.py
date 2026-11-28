"""Tes unit fungsi murni tg_bot: parsing /run, format output, whitelist.

Integrasi Telegram sungguhan tidak bisa dites tanpa token — yang dijaga di
sini adalah kontrak murni yang tidak butuh jaringan.

Jalankan: python tests/test_tg_bot.py
"""
import importlib.util
import os

ROOT = os.path.join(os.path.dirname(__file__), "..")
spec = importlib.util.spec_from_file_location(
    "tg_bot", os.path.join(ROOT, "bot", "tg_bot.py"))
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)


def main() -> int:
    # --- parse_run ---------------------------------------------------
    assert bot.parse_run("/run laptop df -h") == ("laptop", ["df", "-h"])
    assert bot.parse_run("/run cyber1 systemctl status nginx") == ("cyber1", ["systemctl", "status", "nginx"])
    assert bot.parse_run("/run") is None
    assert bot.parse_run("/run laptop") is None      # tanpa perintah
    assert bot.parse_run("df -h") is None            # bukan perintah run
    assert bot.parse_run("") is None

    # --- fmt_output --------------------------------------------------
    out = bot.fmt_output("done", 0, "hasil\n", "")
    assert out.startswith("exit 0") and "hasil" in out
    out = bot.fmt_output("done", 1, "", "boom")
    assert "stderr" in out and "boom" in out
    out = bot.fmt_output("done", 0, "", "")
    assert "tanpa output" in out
    out = bot.fmt_output("claimed", None, "", "")
    assert "belum selesai" in out
    panjang = bot.fmt_output("done", 0, "x" * 9000, "")
    assert len(panjang) < 3900 and "dipotong" in panjang

    # --- whitelist ---------------------------------------------------
    bot.ALLOWED = {"123", "456"}
    assert bot.allowed_chat(123) is True
    assert bot.allowed_chat("456") is True
    assert bot.allowed_chat(789) is False
    bot.ALLOWED = set()
    assert bot.allowed_chat(123) is False            # kosong = tolak semua

    print("OK — tes unit tg_bot lolos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
