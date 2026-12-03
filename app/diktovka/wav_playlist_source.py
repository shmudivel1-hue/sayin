"""Тестовый источник звука вместо микрофона (флаг --test-audio <файл.wav | папка>): каждая запись проигрывает
следующий *.wav из папки (или один и тот же файл) в реальном темпе; хук, жесты и вставка — как в жизни.
Короткое включение (< 0,5 с, например первое нажатие двойного) файл не расходует."""
from __future__ import annotations

import glob
import os
import time

from .audio_capture import WavSource

MIN_PLAY_SEC = 0.5


class WavPlaylistSource:
    def __init__(self, path: str, on_audio) -> None:
        self.files = [path] if os.path.isfile(path) else sorted(glob.glob(os.path.join(path, "*.wav")))
        if not self.files:
            raise FileNotFoundError(f"нет *.wav: {path}")
        self.on_audio = on_audio
        self.index = 0
        self._source = None
        self._started_at = 0.0

    @property
    def is_running(self) -> bool:
        return bool(self._source and self._source.is_running)

    def prepare(self) -> None:
        pass

    def start(self) -> None:
        if self.is_running:
            return
        self._source = WavSource(self.files[self.index % len(self.files)], on_audio=self.on_audio)
        self._started_at = time.perf_counter()
        self._source.start()

    def stop(self) -> None:
        if self._source:
            self._source.stop()
            if time.perf_counter() - self._started_at >= MIN_PLAY_SEC:
                self.index += 1
            self._source = None

    def set_device(self, device) -> None:
        pass

    close = stop
