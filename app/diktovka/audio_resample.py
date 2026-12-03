"""Streaming resampler: any device rate (44.1k, 48k, ...) -> 16 kHz float32 mono.

Windowed-sinc low-pass FIR + linear interpolation, state kept between chunks so
chunk borders leave no clicks. Pure numpy, good enough for speech recognition.
"""
from __future__ import annotations

import numpy as np

TARGET_RATE = 16000
_TAPS = 63


def lowpass_taps(source_rate: int, target_rate: int, taps: int = _TAPS) -> np.ndarray:
    """FIR taps cutting at 0.45 * target rate (below the new Nyquist)."""
    cutoff = 0.45 * target_rate / source_rate
    n = np.arange(taps) - (taps - 1) / 2
    h = 2 * cutoff * np.sinc(2 * cutoff * n) * np.hamming(taps)
    return (h / h.sum()).astype(np.float32)


class StreamResampler:
    """Feed chunks at ``source_rate``; get chunks at ``target_rate``. Not thread-safe (one feeder)."""

    def __init__(self, source_rate: int, target_rate: int = TARGET_RATE):
        self.source_rate = int(source_rate)
        self.target_rate = int(target_rate)
        self.passthrough = self.source_rate == self.target_rate
        self._step = self.source_rate / self.target_rate
        self._taps = lowpass_taps(self.source_rate, self.target_rate) if self.source_rate > self.target_rate else None
        self._fir_tail = np.zeros(0 if self._taps is None else len(self._taps) - 1, dtype=np.float32)
        self._pending = np.zeros(0, dtype=np.float32)  # filtered samples not yet fully consumed
        self._next_pos = 0.0  # position of next output sample inside _pending

    def process(self, chunk: np.ndarray) -> np.ndarray:
        chunk = np.asarray(chunk, dtype=np.float32).reshape(-1)
        if self.passthrough:
            return chunk.copy()
        if self._taps is not None:
            padded = np.concatenate([self._fir_tail, chunk])
            filtered = np.convolve(padded, self._taps, mode="valid").astype(np.float32)
            self._fir_tail = padded[len(padded) - (len(self._taps) - 1):]
        else:
            filtered = chunk
        data = np.concatenate([self._pending, filtered])
        if len(data) < 2:
            self._pending = data
            return np.zeros(0, dtype=np.float32)
        last_usable = len(data) - 1  # need data[i+1] for interpolation
        count = int(np.floor((last_usable - 1e-9 - self._next_pos) / self._step)) + 1
        if count <= 0:
            self._pending = data
            return np.zeros(0, dtype=np.float32)
        positions = self._next_pos + self._step * np.arange(count)
        out = np.interp(positions, np.arange(len(data)), data).astype(np.float32)
        next_pos = self._next_pos + self._step * count
        drop = int(np.floor(next_pos))
        self._pending = data[drop:]
        self._next_pos = next_pos - drop
        return out


def resample_whole(samples: np.ndarray, source_rate: int, target_rate: int = TARGET_RATE) -> np.ndarray:
    """One-shot resample of a full signal."""
    return StreamResampler(source_rate, target_rate).process(samples)
