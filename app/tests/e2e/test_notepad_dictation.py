"""End to end on a Windows desktop: the real app (keyboard hook, gestures, recognition, paste) types into Notepad.

The microphone is replaced by --test-audio (test clips played in real time), right Ctrl is pressed through
SendInput like a person would. Checks: text appears in Notepad, a short single tap types nothing, continuous
mode types each piece at a single tap and the whole session text when it is switched off (version 1.1.0),
the clipboard holds what it held before, no Enter is pressed (default setting).

Runs only on Windows with SKAZAL_E2E=1 and the speech models (SKAZAL_MODELS_DIR). Optional SKAZAL_E2E_EXE
tests a built Skazal.exe instead of ``python -m diktovka``. The app log of each run is kept in
test-output/e2e/ (CI uploads it).
"""
from __future__ import annotations

import time
import uuid
from pathlib import Path

import pytest

from tests import speech_clips as sc
from tests.e2e import desktop

pytestmark = pytest.mark.e2e

OUTPUT_DIR = desktop.ROOT / "test-output" / "e2e"
MAX_E2E_WER = 0.30        # whole chain; measured 0.00-0.11 (recognition alone is held to tighter limits)
PASTE_TIMEOUT = 20.0


@pytest.fixture(scope="module")
def models_dir():
    path = sc.models_dir()
    if not path:
        pytest.skip("speech models not found: run tools/fetch_models.py and set SKAZAL_MODELS_DIR")
    if desktop.another_copy_running():
        pytest.skip("another copy of the app is running on this desktop: quit it first (tray icon -> Exit)")
    return path


@pytest.fixture(scope="module")
def clips():
    return sc.load_clips()


@pytest.fixture
def run_dir(request):
    """A fresh folder per run (a folder of an earlier run is not deleted: a window may still use it)."""
    folder = OUTPUT_DIR / f"{request.node.name}-{time.strftime('%Y%m%d-%H%M%S')}"
    (folder / "audio").mkdir(parents=True)
    return folder


@pytest.fixture
def notepad(run_dir):
    pad = desktop.Notepad(run_dir)
    yield pad.open()
    pad.close()


def start_app(run_dir: Path, models_dir: str, *clips_to_play: sc.Clip) -> desktop.App:
    for number, clip in enumerate(clips_to_play, 1):
        sc.write_wav(run_dir / "audio" / f"{number:02d}_{clip.name}.wav", clip.samples, clip.sample_rate)
    app = desktop.App(run_dir / "audio", run_dir / "data", models_dir)
    app.start()
    return app


def marker_text() -> str:
    return f"clipboard-before-dictation-{uuid.uuid4().hex[:8]}"


def test_hold_types_into_notepad_and_single_tap_types_nothing(run_dir, models_dir, clips, notepad):
    clip = clips["ru_wifi"]
    app = start_app(run_dir, models_dir, clip)
    try:
        notepad.focus()
        before = marker_text()
        desktop.set_clipboard_text(before)

        desktop.hold_right_ctrl(clip.seconds + 0.6)       # hold while the clip "is spoken", then release
        text = notepad.wait_for_text(len(clip.text) // 2, PASTE_TIMEOUT)
        print(f"CHECK=hold TEXT={text!r}")
        assert sc.wer(clip.text, text) <= MAX_E2E_WER, f"typed {text!r}, said {clip.text!r}"
        assert "\n" not in text and "\r" not in text, "Enter was pressed (default is off)"
        time.sleep(0.5)
        assert desktop.get_clipboard_text() == before, "clipboard was not restored after the paste"

        desktop.tap_right_ctrl()                          # a single short tap outside continuous mode
        time.sleep(3)
        assert notepad.read() == text, "a single tap must not type anything"
    finally:
        app.stop()


def test_continuous_mode_types_pieces_then_whole_session(run_dir, models_dir, clips, notepad):
    first, second = clips["ru_season"], clips["en_islands"]
    joined = sc.join_clips(first, second)
    app = start_app(run_dir, models_dir, joined)
    try:
        notepad.focus()
        before = marker_text()
        desktop.set_clipboard_text(before)

        started = time.monotonic()
        desktop.double_tap_right_ctrl()                   # continuous on, the clip starts
        time.sleep(max(0.0, first.seconds + sc.JOIN_PAUSE_SECONDS / 2 - (time.monotonic() - started)))
        desktop.tap_right_ctrl()                          # cut: the first sentence goes in, recording goes on
        piece = notepad.wait_for_text(len(first.text) // 2, PASTE_TIMEOUT)
        print(f"CHECK=continuous_piece TEXT={piece!r}")
        assert sc.wer(first.text, piece) <= MAX_E2E_WER, f"first piece {piece!r}"

        time.sleep(max(0.0, joined.seconds + 0.8 - (time.monotonic() - started)))
        desktop.double_tap_right_ctrl()                   # continuous off: the whole session text goes in
        text = notepad.wait_for_text(len(piece) + len(joined.text) * 3 // 4, PASTE_TIMEOUT)
        print(f"CHECK=continuous_end TEXT={text!r}")
        assert text.startswith(piece), "the first piece must stay in front"
        session_words = len(sc.normalize(joined.text))
        session_text = " ".join(sc.normalize(text[len(piece):])[-session_words:])
        assert sc.wer(joined.text, session_text) <= MAX_E2E_WER, f"session text at the end: {text[len(piece):]!r}"
        assert len(sc.normalize(text)) <= len(sc.normalize(piece)) + session_words + 3, f"extra text typed: {text!r}"
        assert "\n" not in text and "\r" not in text, "Enter was pressed (default is off)"
        time.sleep(0.5)
        assert desktop.get_clipboard_text() == before, "clipboard was not restored after the pastes"
    finally:
        app.stop()
