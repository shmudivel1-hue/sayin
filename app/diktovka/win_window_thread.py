"""Окно Win32 в собственном потоке с циклом сообщений + безопасный вызов кода в этом потоке из любых других."""
from __future__ import annotations

import ctypes
import itertools
import logging
import queue
import threading
from ctypes import wintypes as w
from typing import Callable, Optional

from . import win_gui_api as api

log = logging.getLogger("diktovka.window")

WM_RUN_QUEUED = api.WM_APP + 1
_class_counter = itertools.count(1)


class WindowThread:
    """Подкласс задаёт стили в create_window() и обрабатывает сообщения в handle(msg, wparam, lparam)."""

    ex_style = 0
    style = api.WS_POPUP

    def __init__(self, name: str):
        self.name = name
        self.hwnd: Optional[int] = None
        self._calls: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._ready = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._wndproc = api.WNDPROC(self._dispatch)  # держать ссылку, иначе сборщик мусора уронит процесс

    def start(self, timeout: float = 5.0) -> None:
        if self._thread:
            return
        self._thread = threading.Thread(target=self._run, name=self.name, daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout) or not self.hwnd:
            raise RuntimeError(f"окно {self.name} не создалось")

    def call(self, func: Callable[[], None]) -> None:
        """Выполнить func в потоке окна (можно звать из любого потока)."""
        if self.hwnd:
            self._calls.put(func)
            api.PostMessageW(self.hwnd, WM_RUN_QUEUED, 0, 0)

    def stop(self) -> None:
        if self.hwnd:
            self.call(lambda: api.DestroyWindow(self.hwnd))
        if self._thread:
            self._thread.join(3)

    # ---------- в потоке окна ----------
    def _run(self) -> None:
        hinstance = api.GetModuleHandleW(None)
        class_name = f"Skazal{self.name}{next(_class_counter)}"
        wc = api.WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(api.WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinstance
        wc.lpszClassName = class_name
        if not api.RegisterClassExW(ctypes.byref(wc)):
            log.error("REGISTER_CLASS_FAILED=%s ERR=%d", class_name, ctypes.get_last_error())
            self._ready.set()
            return
        self.hwnd = api.CreateWindowExW(self.ex_style, class_name, f"Skazal {self.name}", self.style,
                                        0, 0, 10, 10, None, None, hinstance, None)
        try:
            self.on_created()
        except Exception:
            log.exception("WINDOW_INIT_FAILED=%s", self.name)
        self._ready.set()
        msg = w.MSG()
        while api.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            api.TranslateMessage(ctypes.byref(msg))
            api.DispatchMessageW(ctypes.byref(msg))
        self.hwnd = None

    def _dispatch(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_RUN_QUEUED:
                while not self._calls.empty():
                    self._calls.get_nowait()()
                return 0
            if msg == api.WM_DESTROY:
                self.on_destroy()
                api.PostQuitMessage(0)
                return 0
            result = self.handle(msg, wparam, lparam)
            if result is not None:
                return result
        except Exception:
            log.exception("WINDOW_MESSAGE_FAILED=%s MSG=%#x", self.name, msg)
        return api.DefWindowProcW(hwnd, msg, wparam, lparam)

    def on_created(self) -> None:
        pass

    def on_destroy(self) -> None:
        pass

    def handle(self, msg: int, wparam: int, lparam: int) -> Optional[int]:
        return None
