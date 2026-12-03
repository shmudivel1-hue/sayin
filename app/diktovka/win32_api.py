"""Общие объявления Win32 через ctypes: типы, структуры, функции user32/kernel32/advapi32.

Одна работа — правильно описать API для 64-битного Python (HWND, LPARAM, ULONG_PTR —
размером указателя), чтобы остальные модули не повторяли объявления.
Импорт на не-Windows не падает: объекты библиотек будут None, функции — недоступны.
"""
import ctypes
import sys
from ctypes import wintypes as wt

IS_WINDOWS = sys.platform == 'win32'

# Метка наших собственных SendInput: хук узнаёт их и не считает «другой клавишей».
DIKTOVKA_INPUT_MARK = 0x444B5456  # 'DKTV'

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t

# --- сообщения и константы ---
WH_KEYBOARD_LL = 13
WM_QUIT = 0x0012
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
LLKHF_INJECTED = 0x10

VK_RETURN, VK_SHIFT, VK_CONTROL, VK_MENU = 0x0D, 0x10, 0x11, 0x12
VK_PAUSE, VK_CAPITAL, VK_SCROLL = 0x13, 0x14, 0x91
VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU = 0xA2, 0xA3, 0xA4, 0xA5
VK_V = 0x56

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002

CF_TEXT, CF_BITMAP, CF_METAFILEPICT = 1, 2, 3
CF_PALETTE, CF_UNICODETEXT, CF_ENHMETAFILE, CF_HDROP = 9, 13, 14, 15
CF_OWNERDISPLAY, CF_DSPBITMAP, CF_DSPMETAFILEPICT, CF_DSPENHMETAFILE = 0x80, 0x82, 0x83, 0x8E
GMEM_MOVEABLE = 0x0002

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TokenElevation = 20
TokenIntegrityLevel = 25

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [('vkCode', wt.DWORD), ('scanCode', wt.DWORD), ('flags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wt.LONG), ('dy', wt.LONG), ('mouseData', wt.DWORD), ('dwFlags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ULONG_PTR)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT)]  # mi — самая большая, задаёт размер


class INPUT(ctypes.Structure):
    _fields_ = [('type', wt.DWORD), ('u', _INPUT_UNION)]


class TOKEN_ELEVATION(ctypes.Structure):
    _fields_ = [('TokenIsElevated', wt.DWORD)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM) if IS_WINDOWS else None
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM) if IS_WINDOWS else None

user32 = kernel32 = advapi32 = None


def _declare(lib, name, restype, *argtypes):
    func = getattr(lib, name)
    func.restype = restype
    func.argtypes = list(argtypes)


if IS_WINDOWS:
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)

    # хук и цикл сообщений
    _declare(user32, 'SetWindowsHookExW', wt.HHOOK, ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD)
    _declare(user32, 'CallNextHookEx', LRESULT, wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM)
    _declare(user32, 'UnhookWindowsHookEx', wt.BOOL, wt.HHOOK)
    _declare(user32, 'GetMessageW', wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
    _declare(user32, 'PostThreadMessageW', wt.BOOL, wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM)
    _declare(kernel32, 'GetCurrentThreadId', wt.DWORD)
    _declare(kernel32, 'GetModuleHandleW', wt.HMODULE, wt.LPCWSTR)
    _declare(user32, 'GetAsyncKeyState', ctypes.c_short, ctypes.c_int)

    # окна
    _declare(user32, 'GetForegroundWindow', wt.HWND)
    _declare(user32, 'IsWindow', wt.BOOL, wt.HWND)
    _declare(user32, 'EnumChildWindows', wt.BOOL, wt.HWND, WNDENUMPROC, wt.LPARAM)
    _declare(user32, 'GetWindowThreadProcessId', wt.DWORD, wt.HWND, ctypes.POINTER(wt.DWORD))
    _declare(user32, 'GetWindowTextW', ctypes.c_int, wt.HWND, wt.LPWSTR, ctypes.c_int)
    _declare(user32, 'GetClassNameW', ctypes.c_int, wt.HWND, wt.LPWSTR, ctypes.c_int)
    _declare(user32, 'SetProcessDpiAwarenessContext', wt.BOOL, ctypes.c_ssize_t)

    # ввод
    _declare(user32, 'SendInput', wt.UINT, wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)

    # буфер обмена
    _declare(user32, 'OpenClipboard', wt.BOOL, wt.HWND)
    _declare(user32, 'CloseClipboard', wt.BOOL)
    _declare(user32, 'EmptyClipboard', wt.BOOL)
    _declare(user32, 'EnumClipboardFormats', wt.UINT, wt.UINT)
    _declare(user32, 'GetClipboardData', wt.HANDLE, wt.UINT)
    _declare(user32, 'SetClipboardData', wt.HANDLE, wt.UINT, wt.HANDLE)
    _declare(user32, 'RegisterClipboardFormatW', wt.UINT, wt.LPCWSTR)
    _declare(user32, 'GetClipboardFormatNameW', ctypes.c_int, wt.UINT, wt.LPWSTR, ctypes.c_int)
    _declare(user32, 'GetClipboardSequenceNumber', wt.DWORD)
    _declare(user32, 'CountClipboardFormats', ctypes.c_int)
    _declare(user32, 'GetOpenClipboardWindow', wt.HWND)
    _declare(kernel32, 'GlobalAlloc', wt.HGLOBAL, wt.UINT, ctypes.c_size_t)
    _declare(kernel32, 'GlobalLock', wt.LPVOID, wt.HGLOBAL)
    _declare(kernel32, 'GlobalUnlock', wt.BOOL, wt.HGLOBAL)
    _declare(kernel32, 'GlobalSize', ctypes.c_size_t, wt.HGLOBAL)
    _declare(kernel32, 'GlobalFree', wt.HGLOBAL, wt.HGLOBAL)

    # права процесса (окно администратора)
    _declare(kernel32, 'GetCurrentProcess', wt.HANDLE)
    _declare(kernel32, 'OpenProcess', wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
    _declare(kernel32, 'CloseHandle', wt.BOOL, wt.HANDLE)
    _declare(advapi32, 'OpenProcessToken', wt.BOOL, wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE))
    _declare(advapi32, 'GetTokenInformation', wt.BOOL, wt.HANDLE, ctypes.c_int, wt.LPVOID,
             wt.DWORD, ctypes.POINTER(wt.DWORD))


def make_process_dpi_aware() -> bool:
    """Процесс видит настоящие пиксели экрана (при масштабе 125 % и выше) — для плашки и снимков."""
    if not IS_WINDOWS:
        return False
    return bool(user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))


def window_text(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def window_class(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def window_thread_and_pid(hwnd) -> tuple[int, int]:
    pid = wt.DWORD(0)
    thread_id = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return thread_id, pid.value
