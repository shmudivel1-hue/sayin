"""Окно прошлой удачной вставки — и после перезапуска программы (обновление, автозапуск).

Следующий кусок в то же окно идёт через пробел: «…блокноте. Первый…», а не «…блокноте.Первый…».
Описатель окна Windows может достаться новому окну, поэтому вместе с ним хранится процесс окна:
после перезапуска окно считается тем же, только если совпали оба.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from .json_file import read_json, write_json_atomic

log = logging.getLogger("diktovka.last_paste_window")


class LastPasteWindow:
    def __init__(self, path: Path | None, window_pid: Callable[[int], int]) -> None:
        self.path, self.window_pid = path, window_pid
        self.hwnd: int | None = None
        self.pid = 0
        saved = read_json(path, {}) if path else {}
        if isinstance(saved, dict) and saved.get("hwnd"):
            self.hwnd, self.pid = int(saved["hwnd"]), int(saved.get("pid") or 0)

    def is_same(self, hwnd) -> bool:
        if not hwnd or hwnd != self.hwnd:
            return False
        return not self.pid or self.window_pid(hwnd) == self.pid

    def remember(self, hwnd) -> None:
        new_pid = self.window_pid(hwnd) if hwnd else 0
        if hwnd == self.hwnd and new_pid == self.pid:
            return
        self.hwnd, self.pid = (hwnd or None), new_pid
        if self.path:
            try:
                write_json_atomic(self.path, {"hwnd": self.hwnd or 0, "pid": self.pid})
            except OSError:
                log.warning("LAST_PASTE_WINDOW_SAVE_FAILED PATH=%s", self.path)
