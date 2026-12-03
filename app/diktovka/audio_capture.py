"""Audio sources with one interface: microphone (MicCapture) and wav file in real time (WavSource).

Both call ``on_audio(samples: float32 mono ndarray, sample_rate: int)`` from their own thread,
at the device's native rate. Conversion to 16 kHz is the consumer's job (speech_segmenter).
"""
from __future__ import annotations

import logging
import threading
import time
import wave
from typing import Callable, Optional

import numpy as np

log = logging.getLogger("diktovka.audio_capture")
AudioCallback = Callable[[np.ndarray, int], None]
BLOCK_SECONDS = 0.03


PREFERRED_HOST_API = "Windows WASAPI"  # full device names, opens ~2x faster than MME on a 2016 laptop


def _host_api_index(sd) -> int:
    for index, api in enumerate(sd.query_hostapis()):
        if api["name"] == PREFERRED_HOST_API and api["default_input_device"] >= 0:
            return index
    return sd.default.hostapi


def list_input_devices() -> list[tuple[int, str]]:
    """(index, name) of input devices (WASAPI when present: the names Windows shows in Sound settings)."""
    import sounddevice as sd

    api = _host_api_index(sd)
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] > 0 and d["hostapi"] == api]


def default_input_device() -> int:
    import sounddevice as sd

    return sd.query_hostapis(_host_api_index(sd))["default_input_device"]


def refresh_devices() -> None:
    """Re-scan audio devices (PortAudio caches the list at start). Only while no stream is open."""
    import sounddevice as sd

    sd._terminate()
    sd._initialize()


def resolve_device(device) -> int:
    """Device index from index / exact name / None (= system default). Unknown name -> default."""
    if isinstance(device, int):
        return device
    if device is not None:
        for index, name in list_input_devices():
            if name == device:
                return index
        log.warning("MIC_DEVICE_NOT_FOUND=%r FALLBACK=default", device)
    return default_input_device()


class MicCapture:
    """Microphone -> on_audio(float32 mono, device rate).

    Opening a Windows capture stream costs ~200-400 ms (driver wake-up); starting an opened one
    ~20-40 ms to the first audio. So the stream is opened once by ``prepare()`` (an opened but
    stopped stream does NOT turn on the Windows "microphone in use" indicator) and ``start()`` /
    ``stop()`` only start and stop it. ``close()`` releases the device.
    """

    def __init__(self, device=None, on_audio: AudioCallback = None):
        self.device = device
        self.on_audio = on_audio
        self.sample_rate = 0
        self.open_ms = 0.0    # last prepare() duration
        self.start_ms = 0.0   # last start() duration
        self._stream = None
        self._running = False
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return self._running

    def prepare(self) -> None:
        """Open the device without recording (call at app start and after a device change)."""
        with self._lock:
            self._open_locked()

    def _open_locked(self) -> None:
        if self._stream is not None:
            return
        import sounddevice as sd

        t0 = time.perf_counter()
        index = resolve_device(self.device)
        info = sd.query_devices(index, "input")
        self.sample_rate = int(info["default_samplerate"])
        channels = min(2, int(info["max_input_channels"])) or 1
        self._stream = sd.InputStream(
            device=index, samplerate=self.sample_rate, channels=channels, dtype="float32",
            blocksize=int(self.sample_rate * BLOCK_SECONDS), latency="low", callback=self._on_block)
        self.open_ms = (time.perf_counter() - t0) * 1000
        log.info("MIC_OPEN_MS=%.0f RATE=%d CHANNELS=%d DEVICE=%r", self.open_ms, self.sample_rate, channels, info["name"])

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            t0 = time.perf_counter()
            self._open_locked()
            try:
                self._stream.start()
            except Exception:  # device gone since prepare(): reopen once
                log.warning("MIC_START_FAILED REOPEN=1", exc_info=True)
                self._close_locked()
                self._open_locked()
                self._stream.start()
            self._running = True
            self.start_ms = (time.perf_counter() - t0) * 1000
            log.info("MIC_START_MS=%.0f", self.start_ms)

    def _on_block(self, indata, frames, time_info, status) -> None:
        if status:
            log.debug("MIC_STATUS=%s", status)
        if not self._running or not self.on_audio:
            return
        mono = indata.mean(axis=1) if indata.shape[1] > 1 else indata[:, 0]
        self.on_audio(np.array(mono, dtype=np.float32), self.sample_rate)

    def stop(self) -> None:
        """Stop recording; the device stays open for a fast next start()."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            try:
                self._stream.stop()
            except Exception:  # device unplugged mid-recording
                log.exception("MIC_STOP_FAILED")
                self._close_locked()

    def set_device(self, device) -> None:
        with self._lock:
            self.device = device
            if not self._running:
                self._close_locked()

    def close(self) -> None:
        with self._lock:
            self._running = False
            self._close_locked()

    def _close_locked(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.abort()
                stream.close()
            except Exception:
                log.exception("MIC_CLOSE_FAILED")


def read_wav_mono(path: str) -> tuple[np.ndarray, int]:
    """16-bit PCM wav -> (float32 mono, rate)."""
    with wave.open(path) as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"only 16-bit PCM wav supported: {path}")
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        channels, rate = w.getnchannels(), w.getframerate()
    if channels > 1:
        raw = raw.reshape(-1, channels).mean(axis=1)
    return raw, rate


class WavSource:
    """Test source with the MicCapture interface: plays a wav into on_audio in real time (or faster)."""

    def __init__(self, path: str = None, on_audio: AudioCallback = None, speed: float = 1.0,
                 samples: np.ndarray = None, sample_rate: int = 0, trailing_silence: float = 0.0):
        if path is not None:
            samples, sample_rate = read_wav_mono(path)
        if trailing_silence:
            samples = np.concatenate([samples, np.zeros(int(sample_rate * trailing_silence), np.float32)])
        self.samples = np.asarray(samples, dtype=np.float32)
        self.sample_rate = int(sample_rate)
        self.on_audio = on_audio
        self.speed = speed
        self.finished = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def duration(self) -> float:
        return len(self.samples) / self.sample_rate

    def prepare(self) -> None:
        """Same interface as MicCapture; nothing to open."""

    def start(self) -> None:
        if self.is_running:
            return
        self._stop.clear()
        self.finished.clear()
        self._thread = threading.Thread(target=self._run, name="WavSource", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        block = int(self.sample_rate * BLOCK_SECONDS)
        t0 = time.perf_counter()
        for i, pos in enumerate(range(0, len(self.samples), block)):
            if self._stop.is_set():
                break
            if self.speed > 0:
                due = t0 + i * BLOCK_SECONDS / self.speed
                delay = due - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
            self.on_audio(self.samples[pos:pos + block].copy(), self.sample_rate)
        self.finished.set()

    def stop(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)

    close = stop
