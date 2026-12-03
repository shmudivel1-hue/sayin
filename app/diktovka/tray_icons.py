"""Значки трея из data/icon/*.ico : покой — skazal.ico, запись — skazal_recording.ico (красный),
распознаю — skazal_busy.ico. Размер — малый значок системы с учётом DPI."""
from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes as w

from . import paths

log = logging.getLogger("diktovka.tray_icons")

STATE_FILES = {
    "idle": "skazal.ico",
    "recording": "skazal_recording.ico",
    "recognizing": "skazal_busy.ico",
}
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
SM_CXSMICON = 49
IDI_APPLICATION = 32512


def make_icon(state: str):
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = w.HANDLE
    user32.LoadImageW.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]
    size = user32.GetSystemMetrics(SM_CXSMICON) or 16
    path = paths.data_file("icon/" + STATE_FILES.get(state, STATE_FILES["idle"]))
    icon = user32.LoadImageW(None, str(path), IMAGE_ICON, size, size, LR_LOADFROMFILE)
    if not icon:
        log.warning("TRAY_ICON_MISSING=%s", path)
        user32.LoadIconW.restype = w.HANDLE
        icon = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
    return icon
