"""Защита от «залипшей» записи: клавиша отпущена там, где хук её не видит.

Windows (UIPI) не показывает низкоуровневому хуку обычной программы клавиши, нажатые в окне
«от имени администратора». Удержание, начатое в обычном окне и отпущенное в таком окне, иначе пишет
до следующего нажатия. Пока клавиша считается зажатой, сторож раз в POLL_SEC смотрит:
- активное окно повышенное → отпускание туда не дойдёт: закончить удержание сейчас
  (текст останется в буфере с уведомлением — так вставка поступает с окнами администратора);
- клавиша физически отпущена (GetAsyncKeyState) — два опроса подряд; верим опросу, только если он
  в этом нажатии хоть раз видел клавишу зажатой (Caps/Scroll/Pause хук глотает — для них опроса нет);
- удержание дольше MAX_HOLD_SEC — закончить в любом случае.
"""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("diktovka.held_key_watchdog")

POLL_SEC = 0.15
MAX_HOLD_SEC = 600.0
UP_READS_TO_RELEASE = 2


class PressWatch:
    """Чистое решение по одному нажатию: когда считать клавишу отпущенной."""

    def __init__(self, started_at: float) -> None:
        self.started_at = started_at
        self.seen_down = False
        self.up_reads = 0

    def reason_to_release(self, now: float, physically_down: bool | None, foreground_elevated: bool) -> str | None:
        if now - self.started_at >= MAX_HOLD_SEC:
            return "max_hold"
        if foreground_elevated:
            return "admin_window"
        if physically_down:
            self.seen_down, self.up_reads = True, 0
        elif physically_down is False and self.seen_down:
            self.up_reads += 1
            if self.up_reads >= UP_READS_TO_RELEASE:
                return "key_up_unseen"
        return None


class HeldKeyWatchdog:
    def __init__(self, hook, physically_down, foreground_elevated, clock=time.monotonic) -> None:
        self.hook = hook                                # KeyboardHook: key_is_down, key_is_swallowed, force_release()
        self.physically_down = physically_down          # () -> bool | None
        self.foreground_elevated = foreground_elevated  # () -> bool
        self.clock = clock
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="diktovka-held-key-watchdog", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        watch: PressWatch | None = None
        while not self._stop.wait(POLL_SEC):
            try:
                watch = self.check_once(watch)
            except Exception:
                log.exception("EVENT=watchdog_error")
                watch = None

    def check_once(self, watch: PressWatch | None) -> PressWatch | None:
        if not self.hook.key_is_down:
            return None
        now = self.clock()
        watch = watch or PressWatch(now)
        physically = None if self.hook.key_is_swallowed else self.physically_down()
        reason = watch.reason_to_release(now, physically, self.foreground_elevated())
        if reason and self.hook.force_release():
            log.info("WATCHDOG_RELEASE REASON=%s HELD_S=%.2f", reason, now - watch.started_at)
            return None
        return watch


def windows_watchdog(hook) -> HeldKeyWatchdog:
    """Сторож с настоящими проверками Windows."""
    from . import foreground_window
    from . import win32_api as w

    last = {"hwnd": None, "elevated": False}

    def physically_down() -> bool:
        return bool(w.user32.GetAsyncKeyState(hook.vk) & 0x8000)

    def foreground_elevated() -> bool:
        hwnd = foreground_window.active_window()
        if hwnd != last["hwnd"]:
            last["hwnd"] = hwnd
            last["elevated"] = bool(hwnd) and foreground_window.window_needs_more_rights(hwnd)
        return last["elevated"]

    return HeldKeyWatchdog(hook, physically_down, foreground_elevated)
