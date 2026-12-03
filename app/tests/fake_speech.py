"""Test doubles: an energy VAD with the sherpa-onnx VoiceActivityDetector interface and a fake recognizer."""
import threading
from types import SimpleNamespace

import numpy as np

SR = 16000


class EnergyVad:
    """Speech = 512-sample window RMS above threshold; segment ends after ``min_silence`` s of quiet."""

    def __init__(self, threshold=0.05, min_silence=0.3, window=512):
        self.threshold, self.window = threshold, window
        self.min_silence_windows = int(min_silence * SR / window)
        self.reset()

    def reset(self):
        self._pending = np.zeros(0, np.float32)
        self._pos = 0
        self._seg_start = None
        self._seg = []
        self._quiet = 0
        self._ready = []

    def accept_waveform(self, samples):
        self._pending = np.concatenate([self._pending, np.asarray(samples, np.float32)])
        while len(self._pending) >= self.window:
            w, self._pending = self._pending[:self.window], self._pending[self.window:]
            loud = np.sqrt(np.mean(w ** 2)) > self.threshold
            if loud:
                if self._seg_start is None:
                    self._seg_start = self._pos
                self._seg.append(w)
                self._quiet = 0
            elif self._seg_start is not None:
                self._seg.append(w)
                self._quiet += 1
                if self._quiet >= self.min_silence_windows:
                    self._emit(trim=self._quiet)
            self._pos += self.window

    def _emit(self, trim=0):
        windows = self._seg[:len(self._seg) - trim] if trim else self._seg
        self._ready.append(SimpleNamespace(start=self._seg_start, samples=np.concatenate(windows)))
        self._seg_start, self._seg, self._quiet = None, [], 0

    def flush(self):
        if self._seg_start is not None:
            self._emit(trim=self._quiet)

    def is_speech_detected(self):
        return self._seg_start is not None

    def empty(self):
        return not self._ready

    @property
    def front(self):
        return self._ready[0]

    def pop(self):
        self._ready.pop(0)


class FakeRecognizer:
    """Returns 'w<N>' where N = number of loud 0.1 s blocks; logs every call."""

    def __init__(self, delay=0.0, fail_on_call=None, words=False):
        self.words = words
        self.calls = []
        self.delay, self.fail_on_call = delay, fail_on_call
        self.lock = threading.Lock()

    def transcribe(self, samples, sample_rate):
        return self.transcribe_detailed(samples, sample_rate).text

    def transcribe_detailed(self, samples, sample_rate):
        """words=False: text 'w<N>', N = loud 0.1 s blocks. words=True: one token ' b' per loud run
        (a 'word' between silent gaps), stamped at the run's end like a lagging real model."""
        import time
        from diktovka.recognizer import Transcript
        with self.lock:
            self.calls.append((len(samples), sample_rate))
            if self.fail_on_call == len(self.calls):
                raise RuntimeError("boom")
        if self.delay:
            time.sleep(self.delay)
        if self.words:
            frame = sample_rate // 100
            n = len(samples) // frame
            loud = [np.sqrt(np.mean(samples[i * frame:(i + 1) * frame] ** 2)) > 0.05 for i in range(n)] + [False]
            stamps, run = [], 0
            for i, is_loud in enumerate(loud):
                if is_loud:
                    run += 1
                    continue
                if run >= 3:
                    stamps.append(i / 100)
                run = 0
            return Transcript(" ".join("b" for _ in stamps), [" b"] * len(stamps), stamps)
        block = sample_rate // 10
        n = len(samples) // block
        loud = sum(1 for i in range(n) if np.sqrt(np.mean(samples[i * block:(i + 1) * block] ** 2)) > 0.05)
        return Transcript(f"w{loud}" if loud else "")


def words_audio(count, word_s=0.1, gap_s=0.03, rate=SR):
    """Continuous 'speech': short tones with gaps too short for the VAD to end a phrase."""
    return np.concatenate([np.concatenate([tone(word_s, rate), silence(gap_s, rate)]) for _ in range(count)])


def tone(seconds, rate=SR, amp=0.3, freq=300.0):
    t = np.arange(int(seconds * rate)) / rate
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def silence(seconds, rate=SR):
    return np.zeros(int(seconds * rate), np.float32)


def feed_in_chunks(session, audio, rate=SR, chunk_seconds=0.03):
    step = int(rate * chunk_seconds)
    for pos in range(0, len(audio), step):
        session.feed(audio[pos:pos + step], rate)
