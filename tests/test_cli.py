"""Tes unit parsing CLI armada yang tidak butuh bus jaringan.

Jalankan: python tests/test_cli.py
"""
import contextlib
import importlib.util
import io
import os

ROOT = os.path.join(os.path.dirname(__file__), "..")
spec = importlib.util.spec_from_file_location(
    "armada_cli", os.path.join(ROOT, "cli", "armada.py"))
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def run_note(argv):
    calls = []
    old_http = cli.http

    def fake_http(method, path, body=None):
        calls.append((method, path, body))
        return 200, {"ok": True}

    cli.http = fake_http
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            cli.cmd_note(argv)
    finally:
        cli.http = old_http
    return calls


def test_note_topic_flag():
    calls = run_note(["-t", "ops", "hello", "armada"])
    assert len(calls) == 1
    method, path, body = calls[0]
    assert method == "POST" and path == "/bus/post"
    assert body["topic"] == "ops", body
    assert body["text"] == "hello armada", body


def test_note_default_topic():
    calls = run_note(["hello", "armada"])
    assert calls[0][2]["topic"] == "warroom", calls[0]


if __name__ == "__main__":
    fns = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"OK — {len(fns)} tes cli lolos")
