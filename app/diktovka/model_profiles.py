"""Which speech model and how many threads: catalogue, models folder search, auto choice with self-benchmark.

Auto choice: threads from CPU cores; on first start (or new CPU / new app version) the main model
is timed on a few seconds of synthetic audio. Real-time factor above SLOW_RTF -> the first
installed light model, else the main model with a warning. Result is cached in a small JSON.

Measured on a 2016 laptop (i7-6820HQ): GigaAM v4 RTF 0.158 on 1 core (cut 0.40-0.69 s),
0.091 on 4 threads; fast-conformer multilingual RTF 0.077 on 1 core (about 2x faster).
SLOW_RTF 0.22 = about 40 % slower than that laptop on one core: the typical 3-3.5 s tail left at a
cut would then take > 0.7 s, so the light model is worth its worse accuracy.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from dataclasses import dataclass, field, replace
from typing import Callable, Optional

log = logging.getLogger("diktovka.model_profiles")

MAIN_PROFILE = "giga_am_v4_ru_en"
LIGHT_PROFILE = "fast_conformer_multi"     # ru+en(+8), punctuation, 2x faster, +97 MB packed
TINY_PROFILE = "zipformer_ru_light"        # ru only, no punctuation, 3x faster, +57 MB packed
LIGHT_CANDIDATES = (LIGHT_PROFILE, TINY_PROFILE)  # first installed one is used on a slow CPU
SLOW_RTF = 0.22          # main model slower than this on the calibration clip -> light model
CALIBRATION_SECONDS = 4.0
MAX_AUTO_THREADS = 4


@dataclass(frozen=True)
class ModelProfile:
    name: str
    kind: str                     # nemo_transducer | nemo_ctc | transducer
    subdir: str                   # folder inside the models dir
    files: dict = field(default_factory=dict)  # role -> file name
    punctuation: bool = True
    languages: str = "ru+en"
    num_threads: int = 2
    models_dir: str = ""

    @property
    def model_dir(self) -> str:
        return os.path.join(self.models_dir, self.subdir)

    def path(self, role: str) -> str:
        return os.path.join(self.model_dir, self.files[role])

    def is_installed(self) -> bool:
        return bool(self.models_dir) and all(os.path.isfile(self.path(r)) for r in self.files)


CATALOGUE = {
    MAIN_PROFILE: ModelProfile(
        name=MAIN_PROFILE, kind="nemo_transducer",
        subdir="sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28",
        files={"encoder": "encoder.int8.onnx", "decoder": "decoder.onnx", "joiner": "joiner.onnx", "tokens": "tokens.txt"},
    ),
    TINY_PROFILE: ModelProfile(
        name=TINY_PROFILE, kind="transducer", punctuation=False, languages="ru",
        subdir="sherpa-onnx-zipformer-ru-int8-2025-04-20",
        files={"encoder": "encoder.int8.onnx", "decoder": "decoder.onnx", "joiner": "joiner.int8.onnx", "tokens": "tokens.txt"},
    ),
    LIGHT_PROFILE: ModelProfile(
        name=LIGHT_PROFILE, kind="nemo_transducer", languages="ru+en+8",
        subdir="sherpa-onnx-nemo-fast-conformer-transducer-be-de-en-es-fr-hr-it-pl-ru-uk-20k-int8",
        files={"encoder": "encoder.int8.onnx", "decoder": "decoder.int8.onnx", "joiner": "joiner.int8.onnx", "tokens": "tokens.txt"},
    ),
}
VAD_FILE = "silero_vad.onnx"


def find_models_dir() -> Optional[str]:
    """DIKTOVKA_MODELS_DIR env, then ``models`` next to the exe / inside the build, then repo ``models``."""
    candidates = [os.environ.get("DIKTOVKA_MODELS_DIR")]
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(sys.executable), "models"))
        candidates.append(os.path.join(getattr(sys, "_MEIPASS", ""), "models"))
    candidates.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models"))
    for path in candidates:
        if path and os.path.isfile(os.path.join(path, CATALOGUE[MAIN_PROFILE].subdir, "tokens.txt")):
            return path
    return None


def vad_model_path(models_dir: str) -> str:
    return os.path.join(models_dir, VAD_FILE)


def auto_threads(logical_cpus: Optional[int] = None) -> int:
    """Physical cores ~ logical / 2; leave the rest to the user's apps; 1..MAX_AUTO_THREADS."""
    logical = logical_cpus or os.cpu_count() or 2
    return max(1, min(MAX_AUTO_THREADS, logical // 2))


def get_profile(name: str, models_dir: str, num_threads: int) -> ModelProfile:
    return replace(CATALOGUE[name], models_dir=models_dir, num_threads=num_threads)


def slow_rtf_threshold(settings=None) -> float:
    """SLOW_RTF, or the ``slow_rtf`` setting / SKAZAL_SLOW_RTF variable (tests force the slow path with it)."""
    extra = getattr(settings, "extra", None) or {}
    for value in (_setting(settings, "slow_rtf", None), extra.get("slow_rtf"), os.environ.get("SKAZAL_SLOW_RTF")):
        try:
            if value not in (None, ""):
                return float(value)
        except (TypeError, ValueError):
            pass
    return SLOW_RTF


def decide_profile_name(main_rtf: Optional[float], installed_light: Optional[str],
                        threshold: float = SLOW_RTF) -> str:
    """Pure decision from the self-benchmark: main model unless it is too slow and a light one exists."""
    if main_rtf is not None and main_rtf > threshold and installed_light:
        return installed_light
    return MAIN_PROFILE


def needs_light_download(main_rtf: Optional[float], installed_light: Optional[str],
                         threshold: float = SLOW_RTF) -> bool:
    """Slow PC and no light model yet -> download it in the background (the main model keeps working)."""
    return main_rtf is not None and main_rtf > threshold and not installed_light


def find_light(models_dirs, threads: int) -> Optional[ModelProfile]:
    """First installed light candidate in the given folders (bundled models, then downloaded ones)."""
    for folder in models_dirs:
        for name in LIGHT_CANDIDATES:
            profile = get_profile(name, folder, threads) if folder else None
            if profile and profile.is_installed():
                return profile
    return None


def _setting(settings, key, default):
    if isinstance(settings, dict):
        return settings.get(key, default)
    return getattr(settings, key, default)


def calibration_is_fresh(cal: dict, threads: int, logical_cpus: int, app_version: str) -> bool:
    return bool(cal) and cal.get("threads") == threads and cal.get("cpus") == logical_cpus \
        and cal.get("version") == app_version and cal.get("main_rtf") is not None


def load_calibration(path: Optional[str]) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, TypeError, ValueError):
        return {}


def save_calibration(path: Optional[str], cal: dict) -> None:
    if not path:
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cal, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def measure_rtf(profile: ModelProfile, seconds: float = CALIBRATION_SECONDS) -> float:
    """Time one decode of ``seconds`` of quiet noise (encoder cost does not depend on the words)."""
    import numpy as np
    from diktovka.recognizer import get_recognizer

    rec = get_recognizer(profile)  # the app reuses this loaded model if it keeps the profile
    noise = (np.random.default_rng(0).standard_normal(int(16000 * seconds)) * 0.01).astype(np.float32)
    rec.transcribe(noise[:16000], 16000)  # warm-up
    t0 = time.perf_counter()
    rec.transcribe(noise, 16000)
    return (time.perf_counter() - t0) / seconds


def choose_profile(settings=None, models_dir: Optional[str] = None, calibration_path: Optional[str] = None,
                   measure: Callable[[ModelProfile], float] = measure_rtf, app_version: str = "",
                   extra_models_dir: Optional[str] = None) -> ModelProfile:
    """Settings ``model_profile`` ('auto' or a name) and ``threads`` (0 = auto) -> ready ModelProfile.

    In auto mode the decision and the benchmark go to ``calibration_path`` (JSON) and are reused.
    """
    models_dir = models_dir or find_models_dir()
    if not models_dir:
        raise FileNotFoundError("speech models folder not found (set DIKTOVKA_MODELS_DIR)")
    logical = os.cpu_count() or 2
    threads = int(_setting(settings, "threads", 0) or 0) or auto_threads(logical)
    wanted = _setting(settings, "model_profile", "auto") or "auto"
    if wanted != "auto" and wanted in CATALOGUE:
        profile = get_profile(wanted, models_dir, threads)
        if profile.is_installed():
            return profile
        log.warning("PROFILE_NOT_INSTALLED=%s FALLBACK=auto", wanted)

    main = get_profile(MAIN_PROFILE, models_dir, threads)
    light = find_light([models_dir, extra_models_dir], threads)
    cal = load_calibration(calibration_path)
    if not calibration_is_fresh(cal, threads, logical, app_version):
        try:
            rtf = measure(main)
        except Exception:
            log.exception("CALIBRATION_FAILED")
            rtf = None
        cal = {"threads": threads, "cpus": logical, "version": app_version, "main_rtf": rtf,
               "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    threshold = slow_rtf_threshold(settings)
    cal["profile"] = decide_profile_name(cal.get("main_rtf"), light.name if light else None, threshold)
    save_calibration(calibration_path, cal)
    log.info("PROFILE=%s THREADS=%d MAIN_RTF=%s", cal["profile"], threads, cal.get("main_rtf"))
    if cal.get("main_rtf") and cal["main_rtf"] > threshold and cal["profile"] == MAIN_PROFILE:
        log.warning("SLOW_CPU MAIN_RTF=%.3f LIGHT_MODEL=not_installed", cal["main_rtf"])
    return light if light and cal["profile"] == light.name else main
