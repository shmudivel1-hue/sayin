"""Плашка поверх окон «● 00:12» внизу справа: не крадёт фокус, сквозь неё кликается.

show('hold' | 'continuous'), reset_timer() (отрез в непрерывной), hide() — из любого потока.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes as w

from . import win_gui_api as api
from .overlay_clock import OverlayClock
from .win_window_thread import WindowThread

log = logging.getLogger("diktovka.overlay")

TICK_TIMER_ID = 1
TICK_MS = 200
ALPHA = 225
BASE_HEIGHT, BASE_WIDTH_HOLD, BASE_WIDTH_CONTINUOUS = 34, 92, 196
MARGIN = 14
BG, DOT, TEXT, SUBTEXT = api.rgb(32, 33, 36), api.rgb(239, 68, 68), api.rgb(245, 245, 245), api.rgb(170, 174, 181)
CONTINUOUS_LABEL = "непрерывная"


class Overlay(WindowThread):
    ex_style = (api.WS_EX_TOPMOST | api.WS_EX_NOACTIVATE | api.WS_EX_TOOLWINDOW
                | api.WS_EX_LAYERED | api.WS_EX_TRANSPARENT)

    def __init__(self):
        super().__init__("Overlay")
        self.clock = OverlayClock()
        self._lock = threading.Lock()
        self._fonts: dict[int, tuple] = {}

    # ---------- из любого потока ----------
    def show(self, mode: str) -> None:
        with self._lock:
            self.clock.show(mode)
        self.call(self._apply)

    def reset_timer(self) -> None:
        with self._lock:
            self.clock.reset()
        self.call(lambda: api.InvalidateRect(self.hwnd, None, True))

    def hide(self) -> None:
        with self._lock:
            self.clock.hide()
        self.call(self._apply)

    # ---------- в потоке окна ----------
    def on_created(self) -> None:
        api.SetLayeredWindowAttributes(self.hwnd, 0, ALPHA, api.LWA_ALPHA)

    def _scale(self) -> float:
        dpi = api.GetDpiForWindow(self.hwnd) or 96
        return dpi / 96

    def _apply(self) -> None:
        with self._lock:
            mode = self.clock.mode
        if mode == "hidden":
            api.KillTimer(self.hwnd, TICK_TIMER_ID)
            api.ShowWindow(self.hwnd, api.SW_HIDE)
            return
        scale = self._scale()
        width = round((BASE_WIDTH_CONTINUOUS if mode == "continuous" else BASE_WIDTH_HOLD) * scale)
        height = round(BASE_HEIGHT * scale)
        area = w.RECT()
        api.SystemParametersInfoW(api.SPI_GETWORKAREA, 0, ctypes.byref(area), 0)
        margin = round(MARGIN * scale)
        x, y = area.right - width - margin, area.bottom - height - margin
        api.SetWindowPos(self.hwnd, api.HWND_TOPMOST, x, y, width, height, api.SWP_NOACTIVATE)
        radius = round(12 * scale)
        api.SetWindowRgn(self.hwnd, api.CreateRoundRectRgn(0, 0, width + 1, height + 1, radius, radius), True)
        api.ShowWindow(self.hwnd, api.SW_SHOWNOACTIVATE)
        api.SetWindowPos(self.hwnd, api.HWND_TOPMOST, 0, 0, 0, 0,
                         api.SWP_NOMOVE | api.SWP_NOSIZE | api.SWP_NOACTIVATE | api.SWP_SHOWWINDOW)
        api.SetTimer(self.hwnd, TICK_TIMER_ID, TICK_MS, None)
        api.InvalidateRect(self.hwnd, None, True)
        log.info("OVERLAY=%s POS=%d,%d SIZE=%dx%d", mode, x, y, width, height)

    def _font(self, size: int, bold: bool):
        key = size * 2 + int(bold)
        if key not in self._fonts:
            self._fonts[key] = api.CreateFontW(-size, 0, 0, 0, 600 if bold else 400, 0, 0, 0, 1, 0, 0, 5, 0,
                                               "Segoe UI")
        return self._fonts[key]

    def _paint(self) -> None:
        ps = api.PAINTSTRUCT()
        hdc = api.BeginPaint(self.hwnd, ctypes.byref(ps))
        try:
            with self._lock:
                mode, label = self.clock.mode, self.clock.label()
            scale = self._scale()
            rect = w.RECT(0, 0, 4000, round(BASE_HEIGHT * scale))
            brush = api.CreateSolidBrush(BG)
            api.FillRect(hdc, ctypes.byref(rect), brush)
            api.DeleteObject(brush)
            dot_brush = api.CreateSolidBrush(DOT)
            pen = api.CreatePen(0, 1, DOT)
            old_brush, old_pen = api.SelectObject(hdc, dot_brush), api.SelectObject(hdc, pen)
            size, left, top = round(10 * scale), round(14 * scale), round((BASE_HEIGHT * scale - 10 * scale) / 2)
            api.Ellipse(hdc, left, top, left + size, top + size)
            api.SelectObject(hdc, old_brush)
            api.SelectObject(hdc, old_pen)
            api.DeleteObject(dot_brush)
            api.DeleteObject(pen)
            api.SetBkMode(hdc, api.TRANSPARENT_BK)
            flags = api.DT_LEFT | api.DT_VCENTER | api.DT_SINGLELINE | api.DT_NOPREFIX
            text_rect = w.RECT(round(32 * scale), 0, 4000, rect.bottom)
            api.SetTextColor(hdc, TEXT)
            api.SelectObject(hdc, self._font(round(16 * scale), True))
            api.DrawTextW(hdc, label, -1, ctypes.byref(text_rect), flags)
            if mode == "continuous":
                sub_rect = w.RECT(round(86 * scale), 0, 4000, rect.bottom)
                api.SetTextColor(hdc, SUBTEXT)
                api.SelectObject(hdc, self._font(round(13 * scale), False))
                api.DrawTextW(hdc, CONTINUOUS_LABEL, -1, ctypes.byref(sub_rect), flags)
        finally:
            api.EndPaint(self.hwnd, ctypes.byref(ps))

    def handle(self, msg, wparam, lparam):
        if msg == api.WM_PAINT:
            self._paint()
            return 0
        if msg == api.WM_TIMER and wparam == TICK_TIMER_ID:
            api.InvalidateRect(self.hwnd, None, False)
            return 0
        return None

    def on_destroy(self) -> None:
        for font in self._fonts.values():
            api.DeleteObject(font)
        self._fonts.clear()
