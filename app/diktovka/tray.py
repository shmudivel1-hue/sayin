"""Значок в трее на ctypes (Shell_NotifyIconW, без pystray): меню, состояние idle/recording/recognizing, уведомления.

menu_provider() вызывается при каждом открытии меню и возвращает list[MenuItem] — галочки всегда свежие.
Действия пунктов выполняются в отдельном потоке, чтобы трей не замирал.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes as w
from typing import Callable, Optional

from . import win_gui_api as api
from .tray_icons import STATE_FILES, make_icon
from .tray_menu import MenuItem, number_actions
from .win_window_thread import WindowThread

log = logging.getLogger("diktovka.tray")

WM_TRAY_CALLBACK = api.WM_APP + 10
TRAY_ICON_ID = 1
NIN_BALLOONUSERCLICK = api.WM_USER + 5   # клик по уведомлению значка


class Tray(WindowThread):
    def __init__(self, tooltip: str, menu_provider: Callable[[], list[MenuItem]]):
        super().__init__("Tray")
        self.tooltip = tooltip
        self.menu_provider = menu_provider
        self.state = "idle"
        self._icons: dict[str, int] = {}
        self._taskbar_created = api.RegisterWindowMessageW("TaskbarCreated")
        self.menu_open = threading.Event()
        self.on_balloon_click: Optional[Callable[[], None]] = None

    # ---------- из любого потока ----------
    def set_state(self, state: str) -> None:
        if state in STATE_FILES and state != self.state:
            self.state = state
            self.call(lambda: self._notify(api.NIM_MODIFY))

    def set_tooltip(self, text: str) -> None:
        self.tooltip = text
        self.call(lambda: self._notify(api.NIM_MODIFY))

    def notify(self, title: str, text: str, level: str = "info") -> None:
        flags = {"info": api.NIIF_INFO, "warning": api.NIIF_WARNING, "error": api.NIIF_ERROR}.get(level, api.NIIF_INFO)
        self.call(lambda: self._notify(api.NIM_MODIFY, balloon=(title, text, flags)))

    def open_menu(self) -> None:
        """Открыть меню у курсора (как правый клик по значку)."""
        self.call(self._show_menu)

    # ---------- в потоке окна ----------
    def on_created(self) -> None:
        for state in STATE_FILES:
            self._icons[state] = make_icon(state)
        if not self._notify(api.NIM_ADD):
            log.error("TRAY_ADD_FAILED ERR=%d", ctypes.get_last_error())

    def _notify(self, message: int, balloon: Optional[tuple[str, str, int]] = None) -> bool:
        data = api.NOTIFYICONDATAW()
        data.cbSize = ctypes.sizeof(api.NOTIFYICONDATAW)
        data.hWnd = self.hwnd
        data.uID = TRAY_ICON_ID
        data.uFlags = api.NIF_MESSAGE | api.NIF_ICON | api.NIF_TIP | api.NIF_SHOWTIP
        data.uCallbackMessage = WM_TRAY_CALLBACK
        data.hIcon = self._icons.get(self.state)
        data.szTip = self.tooltip[:127]
        if balloon:
            title, text, flags = balloon
            data.uFlags |= api.NIF_INFO
            data.szInfoTitle = title[:63]
            data.szInfo = text[:255]
            data.dwInfoFlags = flags
        return bool(api.Shell_NotifyIconW(message, ctypes.byref(data)))

    def _build(self, menu, items: list[MenuItem], counter: list[int]) -> None:
        for item in items:
            if item.is_separator:
                api.AppendMenuW(menu, api.MF_SEPARATOR, 0, None)
            elif item.submenu:
                sub = api.CreatePopupMenu()
                self._build(sub, item.submenu, counter)
                api.AppendMenuW(menu, api.MF_POPUP | (0 if item.enabled else api.MF_GRAYED), sub, item.label)
            else:
                flags = api.MF_STRING | (api.MF_CHECKED if item.checked else 0)
                if not item.enabled or not item.action:
                    flags |= api.MF_GRAYED
                api.AppendMenuW(menu, flags, counter[0], item.label)
                counter[0] += 1

    def _show_menu(self) -> None:
        items = self.menu_provider()
        actions = number_actions(items)
        menu = api.CreatePopupMenu()
        self._build(menu, items, [1])
        point = w.POINT()
        api.GetCursorPos(ctypes.byref(point))
        api.SetForegroundWindow(self.hwnd)  # без этого меню не закрывается кликом мимо
        self.menu_open.set()
        try:
            command = api.TrackPopupMenu(menu, api.TPM_RIGHTBUTTON | api.TPM_RETURNCMD | api.TPM_NONOTIFY
                                         | api.TPM_BOTTOMALIGN, point.x, point.y, 0, self.hwnd, None)
        finally:
            self.menu_open.clear()
            api.PostMessageW(self.hwnd, api.WM_NULL, 0, 0)
            api.DestroyMenu(menu)
        action = actions.get(command)
        if action:
            log.info("TRAY_COMMAND=%d", command)
            threading.Thread(target=self._run_action, args=(action,), daemon=True).start()

    @staticmethod
    def _run_action(action: Callable[[], None]) -> None:
        try:
            action()
        except Exception:
            log.exception("TRAY_ACTION_FAILED")

    def handle(self, msg, wparam, lparam):
        if msg == WM_TRAY_CALLBACK:
            if (lparam & 0xFFFF) == NIN_BALLOONUSERCLICK and self.on_balloon_click:
                log.info("TRAY_BALLOON_CLICK")
                threading.Thread(target=self._run_action, args=(self.on_balloon_click,), daemon=True).start()
                return 0
            if (lparam & 0xFFFF) in (api.WM_RBUTTONUP, api.WM_LBUTTONUP, api.WM_CONTEXTMENU):
                self._show_menu()
            return 0
        if msg == self._taskbar_created:  # Проводник перезапустился — вернуть значок
            self._notify(api.NIM_ADD)
            return 0
        return None

    def on_destroy(self) -> None:
        self._notify(api.NIM_DELETE)
        for icon in self._icons.values():
            api.DestroyIcon(icon)
        self._icons.clear()
