"""Один экземпляр программы: именованный мьютекс Skazal.SingleInstance.

Второй запуск (ярлык в Пуске, когда программа уже работает) не стартует вторую копию, а будит первую
именованным событием — первая показывает уведомление «Сказал уже работает».
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes as wt
from typing import Callable

log = logging.getLogger("diktovka.single_instance")

MUTEX_NAME = "Skazal.SingleInstance"
SHOW_EVENT_NAME = "Skazal.ShowRunning"
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if hasattr(ctypes, "WinDLL") else None
if _kernel32:
    _kernel32.CreateMutexW.restype = wt.HANDLE
    _kernel32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
    _kernel32.CreateEventW.restype = wt.HANDLE
    _kernel32.CreateEventW.argtypes = [wt.LPVOID, wt.BOOL, wt.BOOL, wt.LPCWSTR]
    _kernel32.SetEvent.argtypes = [wt.HANDLE]
    _kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    _kernel32.WaitForSingleObject.restype = wt.DWORD
    _kernel32.CloseHandle.argtypes = [wt.HANDLE]


class SingleInstance:
    """acquire() → True, если мы первые. Ручки живут до выхода процесса (мьютекс держит установщик в курсе)."""

    def __init__(self) -> None:
        self._mutex = None
        self._event = None

    def acquire(self) -> bool:
        self._mutex = _kernel32.CreateMutexW(None, False, MUTEX_NAME)
        already = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
        self._event = _kernel32.CreateEventW(None, False, False, SHOW_EVENT_NAME)
        if already:
            _kernel32.SetEvent(self._event)
            log.info("SINGLE_INSTANCE=busy SIGNALLED=1")
            return False
        log.info("SINGLE_INSTANCE=acquired")
        return True

    def on_second_launch(self, callback: Callable[[], None]) -> None:
        """Фоновый поток: каждый повторный запуск → callback()."""
        def watch() -> None:
            while self._event:
                if _kernel32.WaitForSingleObject(self._event, 0xFFFFFFFF) == WAIT_OBJECT_0:
                    try:
                        callback()
                    except Exception:
                        log.exception("SECOND_LAUNCH_CALLBACK_FAILED")
        threading.Thread(target=watch, name="SingleInstanceWatch", daemon=True).start()
