"""Текст в буфер «по требованию»: узнать момент, когда окно-цель его прочитало.

Зачем: Блокнот Windows 11 (и другие на WinRT Clipboard) читают буфер асинхронно — если вернуть
старый буфер по таймеру, вставка иногда пропадает (на ноутбуке 2016 г.: 1 из 5 при паузе 0,3 с).
Поэтому текст кладётся отложенной отрисовкой (SetClipboardData(CF_UNICODETEXT, NULL)):
Windows присылает нашему скрытому окну WM_RENDERFORMAT ровно тогда, когда кто-то читает текст.

Читатели-наблюдатели (клиенты удалённого рабочего стола, которые копируют
каждый буфер к себе, менеджеры буфера) читают раньше окна-цели и пометки «не для истории» не уважают. Поэтому текст
отдаётся только процессам окна-цели (reader_pids); остальным — отказ: они видят пустой буфер,
а формат остаётся «по требованию» до чтения целью.

offer_text(text, reader_pids); …Ctrl+V…; wait_until_read(timeout) -> bool
"""
import ctypes
import logging
import threading
import time

from . import clipboard_guard as cg
from . import win32_api as w
from .win_window_thread import WindowThread

log = logging.getLogger('diktovka.clipboard_text_offer')

WM_RENDERFORMAT, WM_RENDERALLFORMATS, WM_DESTROYCLIPBOARD = 0x0305, 0x0306, 0x0307


class _ClipboardOwnerWindow(WindowThread):
    def __init__(self) -> None:
        super().__init__('ClipboardOwner')
        self.lock = threading.Lock()
        self.pending = None            # байты CF_UNICODETEXT, которые ещё не отдали
        self.reader_pids = set()       # кому отдавать; пусто — любому
        self.read_event = threading.Event()
        self.reader_pid = 0            # кто открыл буфер, когда текст понадобился (для журнала)
        self.read_at = 0.0

    def handle(self, msg, wparam, lparam):
        if msg == WM_RENDERFORMAT and wparam == w.CF_UNICODETEXT:
            self._render()
            return 0
        if msg == WM_RENDERALLFORMATS:          # наше окно закрывается, а текст ещё в буфере
            with self.lock:
                self.reader_pids = set()
            if w.user32.OpenClipboard(self.hwnd):
                try:
                    self._render()
                finally:
                    w.user32.CloseClipboard()
            return 0
        if msg == WM_DESTROYCLIPBOARD:
            with self.lock:
                self.pending = None
            return 0
        return None

    def _render(self) -> None:
        with self.lock:
            data, allowed = self.pending, self.reader_pids
        if data is None:
            return
        reader_pid = w.window_thread_and_pid(w.user32.GetOpenClipboardWindow())[1]
        if allowed and reader_pid and reader_pid not in allowed:   # 0 — открыли без окна, не знаем кто: отдаём
            log.info('EVENT=render_refused READER_PID=%s', reader_pid)
            return
        cg._put_bytes(w.CF_UNICODETEXT, data)   # внутри WM_RENDERFORMAT буфер не открывают
        self.reader_pid, self.read_at = reader_pid, time.perf_counter()
        log.info('EVENT=text_rendered READER_PID=%s', reader_pid)
        self.read_event.set()


_owner = None
_owner_lock = threading.Lock()


def _owner_window() -> _ClipboardOwnerWindow:
    global _owner
    with _owner_lock:
        if _owner is None:
            _owner = _ClipboardOwnerWindow()
            _owner.start()
        return _owner


def offer_text(text: str, reader_pids=()) -> None:
    owner = _owner_window()
    with owner.lock:
        owner.pending = (text + '\0').encode('utf-16-le')
        owner.reader_pids = set(reader_pids)
    owner.read_event.clear()
    for _ in range(cg.OPEN_RETRIES):
        if w.user32.OpenClipboard(owner.hwnd):
            break
        threading.Event().wait(cg.OPEN_RETRY_SEC)
    else:
        raise cg.ClipboardBusy(f'OpenClipboard failed, error {ctypes.get_last_error()}')
    try:
        w.user32.EmptyClipboard()
        w.user32.SetClipboardData(w.CF_UNICODETEXT, None)
        cg._mark_history_opt_out()
    finally:
        w.user32.CloseClipboard()


def wait_until_read(timeout: float) -> bool:
    return _owner_window().read_event.wait(timeout)
