"""Dictation session: audio in, text out at each cut, finished phrases recognized in the background.

A worker thread resamples incoming audio to 16 kHz, keeps it since the last cut and runs the
silero VAD only to find phrase ends. Each finished phrase (pause >= min_silence) is recognized
right away, so on ``cut()`` only the unfinished tail is left to decode.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np

from diktovka.audio_resample import TARGET_RATE, StreamResampler
from diktovka.soft_split import (choose_split, continue_sentence, first_word_from, max_frame_rms,
                                 text_after_context, tokens_text)

log = logging.getLogger("diktovka.speech_segmenter")


@dataclass
class SegmenterConfig:
    vad_threshold: float = 0.5
    min_silence: float = 0.3        # pause that ends a phrase (s)
    min_speech: float = 0.1
    max_speech: float = 8.0         # force a split so the tail stays short
    pad_before: float = 0.25        # audio kept before VAD start (VAD reacts late)
    pad_after: float = 0.15
    loud_tail_rms: float = 0.02     # VAD saw no speech but tail this loud -> recognize anyway
    soft_split: float = 3.5         # speech running this long without a pause -> decode it in the background
    split_keep: float = 1.0         # words starting this close to the live edge are decoded again later
    left_context: float = 0.8       # after a soft split the next piece is decoded with this much audio
                                    # before it (words there are dropped) so its first word is not lost


def make_silero_vad(vad_model: str, config: SegmenterConfig):
    from diktovka.ort_preload import import_sherpa_onnx

    sherpa_onnx = import_sherpa_onnx()
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad = sherpa_onnx.SileroVadModelConfig(
        model=vad_model, threshold=config.vad_threshold, min_silence_duration=config.min_silence,
        min_speech_duration=config.min_speech, max_speech_duration=config.max_speech, window_size=512)
    cfg.sample_rate = TARGET_RATE
    cfg.num_threads = 1
    return sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=120)


@dataclass
class CutStats:
    wait_ms: float = 0.0          # from cut() call to text ready
    tail_seconds: float = 0.0     # audio decoded after the cut
    background_phrases: int = 0   # phrases already decoded before the cut


class SpeechSession:
    """``feed(samples, sr)`` from the audio thread; ``cut()`` -> text since previous cut; ``close()``."""

    def __init__(self, recognizer, on_error: Optional[Callable[[Exception], None]] = None,
                 vad_model: Optional[str] = None, vad_factory: Optional[Callable[[], object]] = None,
                 config: Optional[SegmenterConfig] = None):
        self.recognizer = recognizer
        self.on_error = on_error
        self.config = config or SegmenterConfig()
        if vad_factory is None:
            if not vad_model:
                raise ValueError("vad_model path or vad_factory is required")
            vad_factory = lambda: make_silero_vad(vad_model, self.config)  # noqa: E731
        self._vad = vad_factory()
        self._queue: queue.Queue = queue.Queue()
        self._resampler: Optional[StreamResampler] = None
        self._audio = np.zeros(0, np.float32)   # 16 kHz audio from absolute index _base
        self._base = 0
        self._fed = 0             # absolute 16 kHz samples received
        self._vad_base = 0        # absolute index of VAD sample 0 (VAD is reset on every cut)
        self._committed = 0       # everything before this is recognized or dropped
        self._texts: list[str] = []
        self._phrases = 0
        self._decoded = 0         # 16 kHz samples sent to the recognizer (for stats)
        self._soft_open = False   # last piece ended at a soft split (mid-sentence)
        self._next_soft_try = 0
        self.last_cut = CutStats()
        self._closed = False
        self._thread = threading.Thread(target=self._run, name="SpeechSession", daemon=True)
        self._thread.start()

    # --- public API -------------------------------------------------------
    def feed(self, samples: np.ndarray, sample_rate: int) -> None:
        if not self._closed:
            self._queue.put(("audio", samples, sample_rate))

    def cut(self, timeout: float = 30.0) -> str:
        """Text spoken since the previous cut (tail decoded now). Recording may go on."""
        return self.request_cut()(timeout)

    def request_cut(self) -> Callable[[float], str]:
        """Mark the cut point now (audio fed later goes to the next piece); call the result to wait for the text.
        Lets the app mark cuts in gesture order and decode them in a worker thread."""
        if self._closed:
            return lambda timeout=30.0: ""
        box = {"done": threading.Event(), "t0": time.perf_counter()}
        self._queue.put(("cut", box, None))

        def wait(timeout: float = 30.0) -> str:
            if not box["done"].wait(timeout):
                log.error("CUT_TIMEOUT_S=%s", timeout)
                return ""
            return box.get("text", "")
        return wait

    def discard(self) -> None:
        """Forget audio and text since the previous cut (short tap: the recording was not wanted)."""
        if not self._closed:
            self._queue.put(("discard", None, None))

    def close(self) -> str:
        text = self.cut()
        self._closed = True
        self._queue.put(("stop", None, None))
        self._thread.join(timeout=5)
        return text

    # --- worker -----------------------------------------------------------
    def _run(self) -> None:
        while True:
            kind, a, b = self._queue.get()
            try:
                if kind == "audio":
                    self._on_audio(a, b)
                elif kind == "cut":
                    a["text"] = self._on_cut(a["t0"])
                    a["done"].set()
                elif kind == "discard":
                    self._reset_after_cut()
                    self._texts = []
                else:
                    return
            except Exception as exc:  # keep the session alive; the app shows the error
                log.exception("SEGMENTER_ERROR")
                if kind == "cut":
                    a["text"] = self._take_texts()
                    a["done"].set()
                if self.on_error:
                    self.on_error(exc)

    def _on_audio(self, samples: np.ndarray, sample_rate: int) -> None:
        if self._resampler is None or self._resampler.source_rate != sample_rate:
            self._resampler = StreamResampler(sample_rate, TARGET_RATE)
        chunk = self._resampler.process(samples)
        if not len(chunk):
            return
        self._audio = np.concatenate([self._audio, chunk])
        self._fed += len(chunk)
        self._vad.accept_waveform(chunk)
        self._drain_vad()
        self._maybe_soft_split()

    def _maybe_soft_split(self) -> None:
        """Long speech with no VAD pause: decode what we have, keep the words that end well before
        the edge, re-decode the last ~second later with fresh context. Keeps the cut tail short."""
        sr = TARGET_RATE
        if not self._vad.is_speech_detected() or self._fed - self._committed < self.config.soft_split * sr \
                or self._fed < self._next_soft_try:
            return
        self._next_soft_try = self._fed + sr  # no boundary found -> retry in a second, not every block
        detailed = getattr(self.recognizer, "transcribe_detailed", None)
        if detailed is None:
            return
        start = self._committed
        ctx, result = self._decode(start, self._fed)
        piece = self._audio[ctx - self._base:self._fed - self._base]
        split = choose_split(result.tokens, result.timestamps, piece, sr, len(piece) / sr - self.config.split_keep,
                             min_s=(start - ctx) / sr + 0.5)
        if split is None:
            return
        boundary, cut_at = split
        first = first_word_from(result.tokens, result.timestamps, (start - ctx) / sr, self._last_text()) or 0
        log.debug("SOFT_SPLIT CTX_S=%.2f CUT_S=%.2f TOKENS=%s", (start - ctx) / sr, cut_at / sr,
                  list(zip(result.tokens, [round(t, 2) for t in result.timestamps])))
        piece_text = tokens_text(result.tokens[first:boundary]) if first < boundary else ""
        self._add_text(continue_sentence(self._last_text(), piece_text) if ctx < start else piece_text)
        self._soft_open = True
        self._advance(ctx + cut_at)

    def _drain_vad(self) -> None:
        sr = TARGET_RATE
        while not self._vad.empty():
            seg = self._vad.front
            start = self._vad_base + int(seg.start)
            end = start + len(seg.samples)
            self._vad.pop()
            self._recognize_span(start - int(self.config.pad_before * sr), end + int(self.config.pad_after * sr))
            self._phrases += 1

    def _recognize_span(self, start: int, end: int) -> None:
        start = max(start, self._committed, self._base)
        end = min(end, self._fed)
        if end <= start:
            return
        if self._soft_open:
            ctx, result = self._decode(start, end)
            text = continue_sentence(self._last_text(),
                                     text_after_context(result, (start - ctx) / TARGET_RATE, self._last_text()))
            log.debug("AFTER_SOFT CTX_S=%.2f TOKENS=%s", (start - ctx) / TARGET_RATE,
                      list(zip(result.tokens, [round(t, 2) for t in result.timestamps])))
        else:
            text = self.recognizer.transcribe(self._audio[start - self._base:end - self._base], TARGET_RATE)
            self._decoded += end - start
        if text:
            self._texts.append(text)
        self._soft_open = False
        self._advance(end)

    def _decode(self, start: int, end: int):
        """Detailed decode of [start, end) plus left context kept from before ``start`` if any.
        Returns (actual start incl. context, Transcript)."""
        ctx = max(self._base, start - int(self.config.left_context * TARGET_RATE)) if self._soft_open else start
        result = self.recognizer.transcribe_detailed(self._audio[ctx - self._base:end - self._base], TARGET_RATE)
        self._decoded += end - ctx
        return ctx, result

    def _last_text(self) -> str:
        return self._texts[-1] if self._texts else ""

    def _add_text(self, text: str) -> None:
        if text:
            self._texts.append(text)

    def _advance(self, position: int) -> None:
        """Everything before ``position`` is done; keep a little audio before it as left context."""
        position = min(max(position, self._committed), self._fed)
        self._committed = position
        keep_from = max(self._base, position - int(self.config.left_context * TARGET_RATE))
        self._audio = self._audio[keep_from - self._base:]
        self._base = keep_from

    def _on_cut(self, t0: float) -> str:
        background = self._phrases
        decoded_before = self._decoded
        self._vad.flush()
        self._drain_vad()
        tail = self._audio[max(self._committed, self._base) - self._base:]
        if len(tail) and max_frame_rms(tail) >= self.config.loud_tail_rms:
            self._recognize_span(self._committed, self._fed)
        self.last_cut = CutStats(wait_ms=(time.perf_counter() - t0) * 1000,
                                 tail_seconds=(self._decoded - decoded_before) / TARGET_RATE,
                                 background_phrases=background)
        self._reset_after_cut()
        log.info("CUT_MS=%.0f TAIL_S=%.2f BG_PHRASES=%d", self.last_cut.wait_ms, self.last_cut.tail_seconds, background)
        return self._take_texts()

    def _reset_after_cut(self) -> None:
        self._vad.reset()
        self._vad_base = self._fed
        self._committed = self._fed
        self._audio = np.zeros(0, np.float32)
        self._base = self._fed
        self._phrases = 0
        self._soft_open = False
        self._next_soft_try = 0

    def _take_texts(self) -> str:
        text, self._texts = " ".join(self._texts), []
        return text
