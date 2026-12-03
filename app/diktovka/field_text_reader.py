"""Прочитать текст поля ввода, куда только что вставили: UI Automation (comtypes), иначе WM_GETTEXT.

capture_focused() → FieldHandle | None — ловит поле с фокусом сразу после вставки;
handle.read() → str | None — текст этого поля позже (поле закрыто/не читается → None).
Поля паролей не читаются никогда. Вызывать из одного и того же потока (COM).
"""
from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes as w
from typing import Optional

log = logging.getLogger("diktovka.field_reader")

UIA_VALUE_PATTERN_ID = 10002
UIA_TEXT_PATTERN_ID = 10014
MAX_CHARS = 200_000
WM_GETTEXT, WM_GETTEXTLENGTH = 0x000D, 0x000E
GWL_STYLE, ES_PASSWORD = -16, 0x0020
SMTO_ABORTIFHUNG = 0x0002


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("flags", w.DWORD), ("hwndActive", w.HWND), ("hwndFocus", w.HWND),
                ("hwndCapture", w.HWND), ("hwndMenuOwner", w.HWND), ("hwndMoveSize", w.HWND),
                ("hwndCaret", w.HWND), ("rcCaret", w.RECT)]


_uia = None


def _automation():
    """Объект IUIAutomation (лениво); нет comtypes — None."""
    global _uia
    if _uia is None:
        try:
            import comtypes
            import comtypes.client
            try:
                comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            except OSError:
                pass  # поток уже в COM (например, STA после import comtypes) — так тоже работает
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as uia_module
            _uia = (comtypes.client.CreateObject(uia_module.CUIAutomation, interface=uia_module.IUIAutomation),
                    uia_module)
        except Exception as error:  # нет comtypes / UIA
            log.warning("UIA_UNAVAILABLE=%s", error)
            _uia = False
    return _uia or None


class FieldHandle:
    def read(self) -> Optional[str]:
        raise NotImplementedError


class UiaField(FieldHandle):
    def __init__(self, element, module):
        self.element, self.module = element, module

    def read(self) -> Optional[str]:
        try:
            pattern = self.element.GetCurrentPattern(UIA_VALUE_PATTERN_ID)
            if pattern:
                value = pattern.QueryInterface(self.module.IUIAutomationValuePattern).CurrentValue
                if value is not None:
                    return value[:MAX_CHARS]
            pattern = self.element.GetCurrentPattern(UIA_TEXT_PATTERN_ID)
            if pattern:
                text_pattern = pattern.QueryInterface(self.module.IUIAutomationTextPattern)
                return text_pattern.DocumentRange.GetText(MAX_CHARS)
        except Exception as error:  # поле закрыто или не отвечает
            log.info("UIA_READ_FAILED=%s", error)
        return None


class Win32EditField(FieldHandle):
    def __init__(self, hwnd: int):
        self.hwnd = hwnd

    def read(self) -> Optional[str]:
        user32 = ctypes.windll.user32
        if not user32.IsWindow(self.hwnd):
            return None
        length = ctypes.c_size_t()
        if not user32.SendMessageTimeoutW(w.HWND(self.hwnd), WM_GETTEXTLENGTH, 0, 0, SMTO_ABORTIFHUNG, 500,
                                          ctypes.byref(length)):
            return None
        size = min(length.value, MAX_CHARS) + 1
        buffer = ctypes.create_unicode_buffer(size)
        result = ctypes.c_size_t()
        if not user32.SendMessageTimeoutW(w.HWND(self.hwnd), WM_GETTEXT, size, buffer, SMTO_ABORTIFHUNG, 500,
                                          ctypes.byref(result)):
            return None
        return buffer.value


def _focused_hwnd() -> Optional[int]:
    info = GUITHREADINFO()
    info.cbSize = ctypes.sizeof(GUITHREADINFO)
    if ctypes.windll.user32.GetGUIThreadInfo(0, ctypes.byref(info)) and info.hwndFocus:
        return info.hwndFocus
    return None


def capture_focused() -> Optional[FieldHandle]:
    uia = _automation()
    if uia:
        automation, module = uia
        try:
            element = automation.GetFocusedElement()
            if element and not element.CurrentIsPassword:
                return UiaField(element, module)
            if element:
                return None  # пароль — не трогаем
        except Exception as error:
            log.info("UIA_FOCUS_FAILED=%s", error)
    hwnd = _focused_hwnd()
    if hwnd and not (ctypes.windll.user32.GetWindowLongW(w.HWND(hwnd), GWL_STYLE) & ES_PASSWORD):
        return Win32EditField(hwnd)
    return None
