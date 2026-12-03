"""Проверка сборки без окон: --selftest загружает модель, распознаёт встроенный wav, печатает KEY=value и выходит.

data/selftest.wav — пример из GigaAM (MIT, test_wavs/example.wav): «Ничьих не требуя похвал, … У лукоморья дуб
зелёный». Код выхода 0 — всё на месте и текст узнан, 1 — нет.
"""
from __future__ import annotations

import os
import sys
import time
from typing import Optional

from . import VERSION, paths

EXPECTED_WORDS = ("похвал", "надежды", "трепетом", "лукоморья")
MIN_MATCHED = 3


def _memory_mb() -> int:
    if sys.platform != "win32":
        return 0
    import ctypes
    from ctypes import wintypes as wt

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t)] + [(n, ctypes.c_size_t) for n in "abcdef"]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = wt.HANDLE
    kernel32.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]
    kernel32.K32GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return counters.PeakWorkingSetSize >> 20


def _checks(emit) -> bool:
    from . import model_profiles as mp
    from .audio_capture import read_wav_mono
    from .dictionary import Dictionary
    from .ort_preload import preload_onnxruntime
    from .recognizer import Recognizer
    from .speech_segmenter import SpeechSession

    emit("ORT_DLL", preload_onnxruntime() or "-")
    models_dir = mp.find_models_dir()
    emit("MODELS_DIR", models_dir or "-")
    if not models_dir:
        return False
    profile = mp.get_profile(mp.MAIN_PROFILE, models_dir, mp.auto_threads())
    emit("MAIN_MODEL", f"{profile.name}:{int(profile.is_installed())}")
    for name in mp.LIGHT_CANDIDATES:
        emit("LIGHT_MODEL_" + name.upper(), int(mp.get_profile(name, models_dir, 1).is_installed()))
    vad = mp.vad_model_path(models_dir)
    emit("VAD", int(os.path.isfile(vad)))
    emit("BASE_DICTIONARY_RULES", len(Dictionary(user_path=_scratch_dictionary()).base_rules))
    started = time.perf_counter()
    recognizer = Recognizer(profile)
    emit("LOAD_S", f"{time.perf_counter() - started:.2f}")
    samples, rate = read_wav_mono(str(paths.data_file("selftest.wav")))
    started = time.perf_counter()
    text = recognizer.transcribe(samples, rate)
    seconds = len(samples) / rate
    emit("RTF", f"{(time.perf_counter() - started) / seconds:.3f}")
    emit("TEXT", text)
    session = SpeechSession(recognizer, vad_model=vad)
    block = int(rate * 0.03)                 # кусками по 30 мс, как от микрофона
    for start in range(0, len(samples), block):
        session.feed(samples[start:start + block], rate)
    session_text = session.close()
    emit("SESSION_CUT_MS", f"{session.last_cut.wait_ms:.0f}")
    emit("SESSION_TEXT", session_text)
    lowered = (text + " " + session_text).lower()
    matched = sum(word in lowered for word in EXPECTED_WORDS)
    emit("MATCHED_WORDS", f"{matched}/{len(EXPECTED_WORDS)}")
    emit("PEAK_MEM_MB", _memory_mb())
    return matched >= MIN_MATCHED and os.path.isfile(vad)


def _scratch_dictionary():
    import tempfile
    from pathlib import Path
    return Path(tempfile.gettempdir()) / "skazal_selftest_dictionary.json"


def run_selftest(out_path: Optional[str] = None) -> int:
    lines: list[str] = []

    def emit(key: str, value) -> None:
        line = f"{key}={value}"
        lines.append(line)
        if sys.stdout:
            try:
                print(line, flush=True)
            except (OSError, ValueError):
                pass

    emit("VERSION", VERSION)
    emit("FROZEN", int(bool(getattr(sys, "frozen", False))))
    emit("EXE", sys.executable)
    try:
        ok = _checks(emit)
    except Exception as error:  # отчёт важнее трассы: печатаем причину строкой
        emit("ERROR", f"{type(error).__name__}: {error}")
        ok = False
    emit("RESULT", "PASS" if ok else "FAIL")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as out:
            out.write("\n".join(lines) + "\n")
    return 0 if ok else 1
