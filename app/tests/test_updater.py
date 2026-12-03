import datetime as dt
import hashlib
import http.server
import json
import threading

import pytest

from diktovka import updater
from diktovka.release_notes import parse_release_notes
from diktovka.update_source import resolve_repo

NOTES = "Сказал 1.2.0\nSHA256: {sha}\nSize: {size}\nЧто нового:\n- быстрее\n- словарь\n- плашка\n"


def test_versions():
    assert updater.parse_version("v1.2.10") == (1, 2, 10)
    assert updater.is_newer("v1.10.0", "1.9.9")
    assert not updater.is_newer("v1.0", "1.0.0")
    assert not updater.is_newer("latest", "1.0.0")


def release(tag="v1.2.0", digest="", size=5, body=""):
    asset = {"name": "Skazal-Setup.exe", "browser_download_url": "https://x/Skazal-Setup.exe", "size": size,
             "digest": digest}
    return {"tag_name": tag, "body": body, "assets": [asset]}


def test_release_notes_format():
    notes = parse_release_notes(NOTES.format(sha="A" * 64, size=1234).replace("\n", "\r\n"))
    assert notes.sha256 == "a" * 64 and notes.size == 1234
    assert notes.whats_new == "- быстрее\r\n- словарь\r\n- плашка".replace("\r\n", "\n")
    empty, junk = parse_release_notes(""), parse_release_notes("мусор")
    assert (empty.sha256, empty.size, empty.whats_new) == (junk.sha256, junk.size, junk.whats_new) == ("", 0, "")


def test_parse_release_digest_and_asset_size():
    info = updater.parse_release(release(digest="sha256:" + "a" * 64, size=7), "1.0.0")
    assert (info.version, info.sha256, info.size, info.url) == ("1.2.0", "a" * 64, 7, "https://x/Skazal-Setup.exe")


def test_parse_release_falls_back_to_body():
    body = NOTES.format(sha="b" * 64, size=99)
    info = updater.parse_release(release(digest="", size=0, body=body), "1.0.0")
    assert info.sha256 == "b" * 64 and info.size == 99 and info.notes.startswith("- быстрее")


def test_parse_release_refuses():
    assert updater.parse_release(release(digest="sha256:" + "a" * 64), "1.2.0") is None       # не новее
    assert updater.parse_release(release(), "1.0.0") is None                                  # нет эталона sha
    versioned = release(digest="sha256:" + "a" * 64)
    versioned["assets"][0]["name"] = "Skazal-Setup-1.2.0.exe"
    assert updater.parse_release(versioned, "1.0.0") is None                                  # имя не то
    assert updater.parse_release({"tag_name": "v9.0.0", "assets": []}, "1.0.0") is None


def test_due():
    now = dt.datetime(2026, 12, 3, 12, tzinfo=dt.timezone.utc)
    assert updater.due_for_check("", now)
    assert not updater.due_for_check("2026-12-03T07:00:00+00:00", now)   # 5 ч < 6 ч
    assert updater.due_for_check("2026-12-02T10:00:00+00:00", now)


def test_repo_constant_and_override():
    class S:
        update_repo = ""
    assert resolve_repo(S()) == "shmudivel1-hue/skazal"
    S.update_repo = "someone/fork"
    assert resolve_repo(S()) == "someone/fork"
    S.update_repo = "OWNER/REPO"
    assert resolve_repo(S()) is None


def test_non_https_rejected():
    with pytest.raises(updater.UpdateError):
        updater.check("a/b", api_base="http://example.com")


@pytest.fixture
def fake_github():
    payload = b"MZ fake installer " * 1000
    state = {"sha": hashlib.sha256(payload).hexdigest(), "digest": True, "served": payload, "size": len(payload)}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            base = f"http://127.0.0.1:{self.server.server_port}"
            if self.path == "/repos/o/r/releases/latest":
                asset = {"name": "Skazal-Setup.exe", "browser_download_url": base + "/Skazal-Setup.exe",
                         "size": state["size"] if state["digest"] else 0,
                         "digest": "sha256:" + state["sha"] if state["digest"] else None}
                body = json.dumps({"tag_name": "v9.9.9", "assets": [asset],
                                   "body": NOTES.format(sha=state["sha"], size=state["size"])}).encode()
            elif self.path == "/Skazal-Setup.exe":
                body = state["served"]
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", state, payload
    server.shutdown()


def test_download_ok_digest_and_body(fake_github, tmp_path):
    base, state, payload = fake_github
    path = updater.download(updater.check("o/r", api_base=base, current="1.0.0"), tmp_path)
    assert path.read_bytes() == payload and path.name == "Skazal-Setup.exe"
    state["digest"] = False                                        # эталон из тела релиза
    info = updater.check("o/r", api_base=base, current="1.0.0")
    assert info.size == len(payload)
    assert updater.download(info, tmp_path / "body").read_bytes() == payload


@pytest.mark.parametrize("damage", ["bad_sha", "truncated", "too_big"])
def test_damaged_download_removed(fake_github, tmp_path, damage):
    base, state, payload = fake_github
    if damage == "bad_sha":
        state["sha"] = "0" * 64
    elif damage == "truncated":
        state["served"] = payload[:-100]
    else:
        state["served"] = payload + b"x"
    info = updater.check("o/r", api_base=base, current="1.0.0")
    (tmp_path / "Skazal-Setup.exe").write_bytes(b"old")       # остаток прошлой попытки тоже не остаётся
    with pytest.raises(updater.UpdateError):
        updater.download(info, tmp_path)
    assert not list(tmp_path.iterdir())


def test_404_is_no_update(fake_github):
    base, _, _ = fake_github
    assert updater.check("o/missing", api_base=base, current="1.0.0") is None


def test_cleanup_downloads(tmp_path):
    (tmp_path / "Skazal-Setup.exe").write_bytes(b"x")
    (tmp_path / "Skazal-Setup.exe.part").write_bytes(b"x")
    (tmp_path / "other.txt").write_text("keep")
    assert updater.cleanup_downloads(tmp_path) == 2
    assert [p.name for p in tmp_path.iterdir()] == ["other.txt"]
    assert updater.cleanup_downloads(tmp_path / "missing") == 0
