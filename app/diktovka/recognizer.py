"""Offline recognizer: whole utterance in -> text out. One model instance, thread-safe via a lock."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from diktovka.model_profiles import ModelProfile
from diktovka.ort_preload import import_sherpa_onnx

log = logging.getLogger("diktovka.recognizer")
MIN_SAMPLES_SECONDS = 0.1  # shorter clips are noise taps, not words


def build_sherpa_recognizer(profile: ModelProfile):
    sherpa_onnx = import_sherpa_onnx()
    common = dict(tokens=profile.path("tokens"), num_threads=profile.num_threads, provider="cpu")
    if profile.kind == "nemo_transducer":
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=profile.path("encoder"), decoder=profile.path("decoder"), joiner=profile.path("joiner"),
            model_type="nemo_transducer", **common)
    if profile.kind == "transducer":
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=profile.path("encoder"), decoder=profile.path("decoder"), joiner=profile.path("joiner"), **common)
    if profile.kind == "nemo_ctc":
        return sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=profile.path("model"), **common)
    raise ValueError(f"unknown model kind {profile.kind}")


@dataclass
class Transcript:
    text: str = ""
    tokens: list = field(default_factory=list)       # model pieces; a leading space starts a word
    timestamps: list = field(default_factory=list)   # seconds from clip start, one per token


class Recognizer:
    """``transcribe(samples, sample_rate) -> str``. Load takes ~3 s; do it once at app start."""

    def __init__(self, profile: ModelProfile, engine=None):
        self.profile = profile
        t0 = time.perf_counter()
        self._engine = engine if engine is not None else build_sherpa_recognizer(profile)
        self.load_seconds = time.perf_counter() - t0
        self._lock = threading.Lock()
        log.info("MODEL=%s THREADS=%d LOAD_S=%.2f", profile.name, profile.num_threads, self.load_seconds)

    def transcribe(self, samples: np.ndarray, sample_rate: int) -> str:
        return self.transcribe_detailed(samples, sample_rate).text

    def transcribe_detailed(self, samples: np.ndarray, sample_rate: int) -> Transcript:
        """Text plus token timestamps (empty lists if the model gives none)."""
        samples = np.ascontiguousarray(samples, dtype=np.float32).reshape(-1)
        if len(samples) < MIN_SAMPLES_SECONDS * sample_rate:
            return Transcript()
        with self._lock:
            stream = self._engine.create_stream()
            stream.accept_waveform(sample_rate, samples)
            self._engine.decode_stream(stream)
            result = stream.result
            tokens, stamps = list(result.tokens), list(result.timestamps)
            return Transcript(result.text.strip(), tokens, stamps if len(stamps) == len(tokens) else [])


_cache_lock = threading.Lock()
_cached: "Recognizer | None" = None


def get_recognizer(profile: ModelProfile) -> Recognizer:
    """One loaded model per process: the self-benchmark and the app share it (no second 3 s / 300 MB
    load). Asking for another profile frees the previous one."""
    global _cached
    with _cache_lock:
        if _cached is None or _cached.profile != profile:
            _cached = None  # drop the old model before loading the new one (peak memory)
            _cached = Recognizer(profile)
        return _cached
