"""Чистая логика таймера плашки: мм:сс от начала записи / текущего куска."""
from __future__ import annotations

import time
from typing import Callable

MODES = ("hidden", "hold", "continuous")


def format_elapsed(seconds: float) -> str:
    seconds = max(0, int(seconds))
    minutes, secs = divmod(seconds, 60)
    return f"{minutes:02d}:{secs:02d}" if minutes < 100 else f"{minutes}:{secs:02d}"


class OverlayClock:
    def __init__(self, now: Callable[[], float] = time.monotonic):
        self._now = now
        self.mode = "hidden"
        self.started = now()

    def show(self, mode: str) -> None:
        """Новый режим → таймер с нуля; тот же режим повторно — таймер идёт дальше."""
        if mode not in MODES:
            raise ValueError(mode)
        if mode != self.mode:
            self.started = self._now()
        self.mode = mode

    def reset(self) -> None:
        self.started = self._now()

    def hide(self) -> None:
        self.mode = "hidden"

    def label(self) -> str:
        return format_elapsed(self._now() - self.started)
