"""Speech recognition on real clips (RU / EN / mixed): word error rate and speed.

Needs the speech models: set SKAZAL_MODELS_DIR to the folder made by ``tools/fetch_models.py``.
Without it the tests are skipped. Limits are measured values with a margin (see the constants below).
"""
from __future__ import annotations

import os
import time

import numpy as np
import pytest

from tests import speech_clips as sc

pytestmark = pytest.mark.integration

# Measured on a 2016 laptop CPU (i7-6820HQ, 4 threads, other programs running), GigaAM v4 ru-en int8:
#   whole clip  WER ru 0.040 (1 word of 25), en 0.000 (0 of 49), mixed 0.053 (1 of 19); RTF 0.11-0.14
#   streaming   WER 0.000 and 0.136 (a soft split mid-sentence costs 3 words); cut 0.00-0.55 s
#   light model WER 0.014 on ru+en
# One wrong word costs 0.02-0.05 per group, so each limit allows one or two more errors than measured
# (another CPU, thread count or onnxruntime build) and still fails on a real regression.
MAX_WER = {"ru": 0.10, "en": 0.08, "mixed": 0.15}
MAX_SESSION_WER = 0.25          # streaming session: real-time timing decides where soft splits fall
MAX_LIGHT_WER = 0.10
MAX_RTF = float(os.environ.get("SKAZAL_TEST_MAX_RTF", "0.5"))
MAX_CUT_SECONDS = float(os.environ.get("SKAZAL_TEST_MAX_CUT_S", "2.0"))
MAX_LOAD_SECONDS = 60.0


@pytest.fixture(scope="module")
def models_dir():
    path = sc.models_dir()
    if not path:
        pytest.skip("speech models not found: run tools/fetch_models.py and set SKAZAL_MODELS_DIR")
    return path


@pytest.fixture(scope="module")
def main_profile(models_dir):
    from diktovka import model_profiles as mp
    threads = int(os.environ.get("SKAZAL_TEST_THREADS", "0")) or mp.auto_threads()
    return mp.get_profile(mp.MAIN_PROFILE, models_dir, threads)


@pytest.fixture(scope="module")
def recognizer(main_profile):
    from diktovka.recognizer import Recognizer
    rec = Recognizer(main_profile)
    assert rec.load_seconds < MAX_LOAD_SECONDS
    rec.transcribe(np.zeros(16000, np.float32), 16000)  # warm-up
    return rec


@pytest.fixture(scope="module")
def clips():
    return sc.load_clips()


def clip_set(clips, group):
    return [c for c in clips.values() if c.group == group]


def report(key, **values):
    print(" ".join([f"CHECK={key}"] + [f"{k.upper()}={v}" for k, v in values.items()]))


@pytest.mark.parametrize("group", ["ru", "en", "mixed"])
def test_word_error_rate(recognizer, clips, group):
    errors = words = 0
    audio_s = decode_s = 0.0
    for clip in clip_set(clips, group):
        started = time.perf_counter()
        text = recognizer.transcribe(clip.samples, clip.sample_rate)
        decode_s += time.perf_counter() - started
        audio_s += clip.seconds
        e, n = sc.word_errors(clip.text, text)
        errors, words = errors + e, words + n
        report("clip", name=clip.name, errors=e, words=n, text=repr(text))
    group_wer = errors / words
    rtf = decode_s / audio_s
    report("wer", group=group, wer=f"{group_wer:.3f}", limit=MAX_WER[group], rtf=f"{rtf:.3f}")
    assert group_wer <= MAX_WER[group], f"{group}: WER {group_wer:.3f} > {MAX_WER[group]}"
    assert rtf <= MAX_RTF, f"{group}: real-time factor {rtf:.3f} > {MAX_RTF}"


@pytest.mark.parametrize("first,second", [("ru_season", "en_islands"), ("en_moldova", "ru_aristarkh")])
def test_streaming_session_language_switch(recognizer, clips, models_dir, first, second):
    """Real-time audio (as from a microphone), a sentence in one language, a pause, a sentence in the other:
    both sentences come out at the cut, and the cut after the last sample is quick."""
    from diktovka import model_profiles as mp
    from diktovka.audio_capture import WavSource
    from diktovka.speech_segmenter import SpeechSession

    clip = sc.join_clips(clips[first], clips[second])
    session = SpeechSession(recognizer, vad_model=mp.vad_model_path(models_dir))
    source = WavSource(samples=clip.samples, sample_rate=clip.sample_rate, on_audio=session.feed)
    try:
        source.start()
        assert source.finished.wait(clip.seconds + 10)
        started = time.perf_counter()
        text = session.cut()
        cut_s = time.perf_counter() - started
    finally:
        source.stop()
        session.close()
    session_wer = sc.wer(clip.text, text)
    report("session", name=clip.name, wer=f"{session_wer:.3f}", cut_s=f"{cut_s:.2f}",
           tail_s=f"{session.last_cut.tail_seconds:.2f}", text=repr(text))
    assert session_wer <= MAX_SESSION_WER, f"session WER {session_wer:.3f}: {text!r}"
    assert cut_s <= MAX_CUT_SECONDS, f"cut took {cut_s:.2f} s"


def test_light_model_if_installed(models_dir, clips):
    """The fallback model for slow computers (if present) must still understand plain RU and EN."""
    from diktovka import model_profiles as mp
    from diktovka.recognizer import Recognizer

    profile = mp.get_profile(mp.LIGHT_PROFILE, models_dir, mp.auto_threads())
    if not profile.is_installed():
        pytest.skip(f"light model {mp.LIGHT_PROFILE} not installed")
    rec = Recognizer(profile)
    errors = words = 0
    for clip in clip_set(clips, "ru") + clip_set(clips, "en"):
        text = rec.transcribe(clip.samples, clip.sample_rate)
        e, n = sc.word_errors(clip.text, text)
        errors, words = errors + e, words + n
        report("light_clip", name=clip.name, errors=e, words=n, text=repr(text))
    light_wer = errors / words
    report("light_wer", wer=f"{light_wer:.3f}")
    assert light_wer <= MAX_LIGHT_WER
