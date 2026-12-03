"""Активное окно (куда вставляем) и проверка «окно запущено от имени администратора».

Решение: вставка — в GetForegroundWindow() как есть; фокус и окна не трогаем,
мышь не важна. Окно повышенное, а мы нет → Windows (UIPI) молча выбросит наш Ctrl+V,
поэтому такое окно надо узнать заранее и не вставлять.
"""
import ctypes
from ctypes import wintypes as wt

from . import win32_api as w

ACCESS_DENIED = 5


def active_window():
    return w.user32.GetForegroundWindow() or None


def window_process_ids(hwnd) -> set[int]:
    """Процесс окна + процессы его дочерних окон (UWP: рамка ApplicationFrameHost, а само приложение — внутри)."""
    pids = {w.window_thread_and_pid(hwnd)[1]}

    @w.WNDENUMPROC
    def visit(child, _):
        pids.add(w.window_thread_and_pid(child)[1])
        return True

    w.user32.EnumChildWindows(hwnd, visit, 0)
    pids.discard(0)
    return pids


def _token_elevated(process_handle) -> bool | None:
    """True/False — ответ; None — токен не открыть."""
    token = wt.HANDLE()
    if not w.advapi32.OpenProcessToken(process_handle, w.TOKEN_QUERY, ctypes.byref(token)):
        return None
    try:
        elevation = w.TOKEN_ELEVATION()
        size = wt.DWORD()
        ok = w.advapi32.GetTokenInformation(token, w.TokenElevation, ctypes.byref(elevation),
                                            ctypes.sizeof(elevation), ctypes.byref(size))
        return bool(elevation.TokenIsElevated) if ok else None
    finally:
        w.kernel32.CloseHandle(token)


def current_process_elevated() -> bool:
    return bool(_token_elevated(w.kernel32.GetCurrentProcess()))


def process_elevated(pid: int) -> bool | None:
    """У админского процесса обычный процесс токен не откроет — отказ доступа и значит «повышенный»."""
    handle = w.kernel32.OpenProcess(w.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return True if ctypes.get_last_error() == ACCESS_DENIED else None
    try:
        elevated = _token_elevated(handle)
        if elevated is None and ctypes.get_last_error() == ACCESS_DENIED:
            return True
        return elevated
    finally:
        w.kernel32.CloseHandle(handle)


def window_needs_more_rights(hwnd) -> bool:
    """Окно админское, а мы обычные → вставка туда невозможна."""
    if current_process_elevated():
        return False
    return bool(process_elevated(w.window_thread_and_pid(hwnd)[1]))
