"""Slow PC + no light model -> download it, then switch; installed -> switch; fast -> nothing."""
import hashlib
import io
import tarfile
from types import SimpleNamespace

import pytest

from diktovka import light_model_fetcher, model_profiles as mp
from diktovka.light_model_fetcher import FetchError, fetch_light_model
from diktovka.light_model_upgrade import upgrade_if_slow
from diktovka.model_assets import ModelAsset

LIGHT = mp.CATALOGUE[mp.LIGHT_PROFILE]


def install_light(folder):
    model = folder / LIGHT.subdir
    model.mkdir(parents=True)
    for name in LIGHT.files.values():
        (model / name).write_text("x")


def run(tmp_path, rtf, fetch, settings=None):
    cal = tmp_path / "cal.json"
    mp.save_calibration(str(cal), {"main_rtf": rtf, "profile": mp.MAIN_PROFILE})
    main = mp.get_profile(mp.MAIN_PROFILE, str(tmp_path / "bundled"), 1)
    session, notes = SimpleNamespace(recognizer="main"), []
    result = upgrade_if_slow(session, settings or {}, main, str(cal), str(tmp_path / "user"),
                             lambda *a: notes.append(a[1]), lambda p: f"rec:{p.name}", fetch=fetch)
    return result, session, notes, mp.load_calibration(str(cal))


def test_pure_choice_rules():
    assert mp.needs_light_download(0.5, None) and not mp.needs_light_download(0.5, mp.LIGHT_PROFILE)
    assert not mp.needs_light_download(0.1, None) and not mp.needs_light_download(None, None)
    assert mp.decide_profile_name(0.5, mp.LIGHT_PROFILE) == mp.LIGHT_PROFILE
    assert mp.decide_profile_name(0.1, mp.LIGHT_PROFILE, threshold=0.05) == mp.LIGHT_PROFILE


def test_threshold_override(monkeypatch):
    assert mp.slow_rtf_threshold({}) == mp.SLOW_RTF
    monkeypatch.setenv("SKAZAL_SLOW_RTF", "0.01")
    assert mp.slow_rtf_threshold({}) == 0.01
    assert mp.slow_rtf_threshold({"slow_rtf": 0.3}) == 0.3


def test_slow_and_missing_downloads_then_switches(tmp_path):
    result, session, notes, cal = run(tmp_path, 0.5, lambda dest: install_light(tmp_path / "user"))
    assert result == "downloaded_and_switched" and session.recognizer == f"rec:{mp.LIGHT_PROFILE}"
    assert cal["profile"] == mp.LIGHT_PROFILE and "скачиваю лёгкую модель" in notes[0]


def test_slow_and_already_downloaded_switches_without_download(tmp_path):
    install_light(tmp_path / "user")
    chosen = mp.find_light([str(tmp_path / "bundled"), str(tmp_path / "user")], 1)
    assert chosen and chosen.models_dir == str(tmp_path / "user")
    result, session, _, _ = run(tmp_path, 0.5, lambda dest: pytest.fail("must not download"))
    assert result == "main_ok"   # choose_profile at start already picks the downloaded light model


def test_fast_pc_does_nothing(tmp_path):
    result, session, notes, _ = run(tmp_path, 0.1, lambda dest: pytest.fail("must not download"))
    assert result == "main_ok" and session.recognizer == "main" and notes == []


def test_no_network_stays_on_main(tmp_path):
    def offline(dest):
        raise FetchError("offline")
    result, session, _, cal = run(tmp_path, 0.5, offline)
    assert result == "download_failed" and session.recognizer == "main" and cal["profile"] == mp.MAIN_PROFILE


def _archive(folder: str) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as tar:
        data = b"model"
        info = tarfile.TarInfo(f"{folder}/tokens.txt")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_fetcher_verifies_and_unpacks(tmp_path, monkeypatch):
    blob = _archive("m")
    model = ModelAsset("light", "m.tar.bz2", hashlib.sha256(blob).hexdigest(), len(blob), "m")
    monkeypatch.setattr(light_model_fetcher, "_open", lambda url, timeout, start=0: FakeResponse(blob))
    fetch_light_model(tmp_path, model=model)
    assert (tmp_path / "m" / "tokens.txt").read_bytes() == b"model"
    assert light_model_fetcher.is_fetched(tmp_path, model) and not (tmp_path / ".download").exists()


def test_fetcher_bad_checksum_leaves_nothing(tmp_path, monkeypatch):
    blob = _archive("m")
    model = ModelAsset("light", "m.tar.bz2", "0" * 64, len(blob), "m")
    monkeypatch.setattr(light_model_fetcher, "_open", lambda url, timeout, start=0: FakeResponse(blob))
    with pytest.raises(FetchError):
        fetch_light_model(tmp_path, model=model)
    assert not (tmp_path / "m").exists() and not (tmp_path / ".download").exists()


class RangeServer:
    """Fake download server: answers Range with 206 + Content-Range; each answer can be cut after `cut` bytes
    and end with a read timeout (a stalled connection)."""

    def __init__(self, blob: bytes, cuts=(), honour_range=True):
        self.blob, self.cuts, self.honour_range, self.starts = blob, list(cuts), honour_range, []

    def __call__(self, url, timeout, start=0):
        self.starts.append(start)
        body = self.blob[start:] if self.honour_range else self.blob
        cut = self.cuts.pop(0) if self.cuts else None
        server = self

        class Response(io.BytesIO):
            status = 206 if (start and server.honour_range) else 200
            headers = {"Content-Range": f"bytes {start}-{len(server.blob) - 1}/{len(server.blob)}"} if status == 206 else {}

            def read(self, n=-1):
                if cut is not None and self.tell() >= cut:
                    raise TimeoutError("The read operation timed out")
                return super().read(n if cut is None else min(n, cut - self.tell()))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.close()
        return Response(body)


def _light(blob):
    return ModelAsset("light", "m.tar.bz2", hashlib.sha256(blob).hexdigest(), len(blob), "m")


def test_fetcher_resumes_after_stall_with_range(tmp_path, monkeypatch):
    blob = _archive("m")
    server = RangeServer(blob, cuts=(len(blob) // 3, len(blob) // 3))
    monkeypatch.setattr(light_model_fetcher, "_open", server)
    monkeypatch.setattr(light_model_fetcher, "CHUNK", 16)
    fetch_light_model(tmp_path, model=_light(blob), sleep=lambda s: None)
    assert server.starts[0] == 0 and server.starts[1] == len(blob) // 3 and server.starts[2] == 2 * (len(blob) // 3)
    assert (tmp_path / "m" / "tokens.txt").read_bytes() == b"model" and not (tmp_path / ".download").exists()


def test_fetcher_server_ignores_range_restarts_from_zero(tmp_path, monkeypatch):
    blob = _archive("m")
    server = RangeServer(blob, cuts=(len(blob) // 2,), honour_range=False)
    monkeypatch.setattr(light_model_fetcher, "_open", server)
    monkeypatch.setattr(light_model_fetcher, "CHUNK", 16)
    fetch_light_model(tmp_path, model=_light(blob), sleep=lambda s: None)
    assert server.starts == [0, len(blob) // 2]
    assert light_model_fetcher.is_fetched(tmp_path, _light(blob))


def test_fetcher_gives_up_and_partial_is_never_used(tmp_path, monkeypatch):
    blob = _archive("m")
    server = RangeServer(blob, cuts=[5] * 10)
    monkeypatch.setattr(light_model_fetcher, "_open", server)
    monkeypatch.setattr(light_model_fetcher, "CHUNK", 16)
    pauses = []
    with pytest.raises(FetchError):
        fetch_light_model(tmp_path, model=_light(blob), pauses=(1, 2), sleep=pauses.append)
    assert len(server.starts) == 3 and pauses == [1, 2]
    assert not (tmp_path / "m").exists() and not (tmp_path / ".download").exists()
    assert not light_model_fetcher.is_fetched(tmp_path, _light(blob))


def test_fetcher_resumed_file_with_wrong_checksum_is_removed(tmp_path, monkeypatch):
    blob = _archive("m")
    model = ModelAsset("light", "m.tar.bz2", "0" * 64, len(blob), "m")
    monkeypatch.setattr(light_model_fetcher, "_open", RangeServer(blob, cuts=(len(blob) // 2,)))
    monkeypatch.setattr(light_model_fetcher, "CHUNK", 16)
    with pytest.raises(FetchError):
        fetch_light_model(tmp_path, model=model, sleep=lambda s: None)
    assert not (tmp_path / "m").exists() and not (tmp_path / ".download").exists()
