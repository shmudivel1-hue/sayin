"""ctypes-объявления Win32 для окон интерфейса (плашка, трей): user32, gdi32, shell32. Только Windows."""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

WM_DESTROY, WM_PAINT, WM_CLOSE, WM_TIMER, WM_COMMAND = 0x0002, 0x000F, 0x0010, 0x0113, 0x0111
WM_NULL, WM_APP, WM_USER = 0x0000, 0x8000, 0x0400
WM_LBUTTONUP, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0202, 0x0205, 0x007B
WS_POPUP = 0x80000000
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_LAYERED = 0x8, 0x80, 0x80000
WS_EX_TRANSPARENT, WS_EX_NOACTIVATE = 0x20, 0x08000000
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
HWND_TOPMOST = w.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x40
LWA_ALPHA = 0x2
SPI_GETWORKAREA = 0x0030
TRANSPARENT_BK = 1
DT_LEFT, DT_VCENTER, DT_SINGLELINE, DT_NOPREFIX = 0x0, 0x4, 0x20, 0x800
MF_STRING, MF_SEPARATOR, MF_POPUP, MF_CHECKED, MF_GRAYED = 0x0, 0x800, 0x10, 0x8, 0x1
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY, TPM_BOTTOMALIGN = 0x2, 0x100, 0x80, 0x20
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO, NIF_SHOWTIP = 0x1, 0x2, 0x4, 0x10, 0x80
NIIF_INFO, NIIF_WARNING, NIIF_ERROR = 0x1, 0x2, 0x3


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                ("lpszClassName", w.LPCWSTR), ("hIconSm", w.HICON)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", w.HDC), ("fErase", w.BOOL), ("rcPaint", w.RECT), ("fRestore", w.BOOL),
                ("fIncUpdate", w.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", w.DWORD), ("Data2", w.WORD), ("Data3", w.WORD), ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT),
                ("uCallbackMessage", w.UINT), ("hIcon", w.HICON), ("szTip", w.WCHAR * 128),
                ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256),
                ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                ("guidItem", GUID), ("hBalloonIcon", w.HICON)]


def _sig(dll, name, restype, *argtypes):
    func = getattr(dll, name)
    func.restype, func.argtypes = restype, list(argtypes)
    return func


RegisterClassExW = _sig(user32, "RegisterClassExW", w.ATOM, ctypes.POINTER(WNDCLASSEXW))
CreateWindowExW = _sig(user32, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int,
                       ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
DefWindowProcW = _sig(user32, "DefWindowProcW", LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
GetMessageW = _sig(user32, "GetMessageW", w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
TranslateMessage = _sig(user32, "TranslateMessage", w.BOOL, ctypes.POINTER(w.MSG))
DispatchMessageW = _sig(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(w.MSG))
PostMessageW = _sig(user32, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
PostQuitMessage = _sig(user32, "PostQuitMessage", None, ctypes.c_int)
DestroyWindow = _sig(user32, "DestroyWindow", w.BOOL, w.HWND)
ShowWindow = _sig(user32, "ShowWindow", w.BOOL, w.HWND, ctypes.c_int)
SetWindowPos = _sig(user32, "SetWindowPos", w.BOOL, w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                    ctypes.c_int, w.UINT)
SetLayeredWindowAttributes = _sig(user32, "SetLayeredWindowAttributes", w.BOOL, w.HWND, w.COLORREF, w.BYTE, w.DWORD)
BeginPaint = _sig(user32, "BeginPaint", w.HDC, w.HWND, ctypes.POINTER(PAINTSTRUCT))
EndPaint = _sig(user32, "EndPaint", w.BOOL, w.HWND, ctypes.POINTER(PAINTSTRUCT))
InvalidateRect = _sig(user32, "InvalidateRect", w.BOOL, w.HWND, ctypes.c_void_p, w.BOOL)
SetTimer = _sig(user32, "SetTimer", ctypes.c_size_t, w.HWND, ctypes.c_size_t, w.UINT, ctypes.c_void_p)
KillTimer = _sig(user32, "KillTimer", w.BOOL, w.HWND, ctypes.c_size_t)
SystemParametersInfoW = _sig(user32, "SystemParametersInfoW", w.BOOL, w.UINT, w.UINT, ctypes.c_void_p, w.UINT)
GetDpiForWindow = _sig(user32, "GetDpiForWindow", w.UINT, w.HWND)
FillRect = _sig(user32, "FillRect", ctypes.c_int, w.HDC, ctypes.POINTER(w.RECT), w.HBRUSH)
DrawTextW = _sig(user32, "DrawTextW", ctypes.c_int, w.HDC, w.LPCWSTR, ctypes.c_int, ctypes.POINTER(w.RECT), w.UINT)
SetWindowRgn = _sig(user32, "SetWindowRgn", ctypes.c_int, w.HWND, w.HRGN, w.BOOL)
GetCursorPos = _sig(user32, "GetCursorPos", w.BOOL, ctypes.POINTER(w.POINT))
SetForegroundWindow = _sig(user32, "SetForegroundWindow", w.BOOL, w.HWND)
GetForegroundWindow = _sig(user32, "GetForegroundWindow", w.HWND)
RegisterWindowMessageW = _sig(user32, "RegisterWindowMessageW", w.UINT, w.LPCWSTR)
CreatePopupMenu = _sig(user32, "CreatePopupMenu", w.HMENU)
AppendMenuW = _sig(user32, "AppendMenuW", w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR)
TrackPopupMenu = _sig(user32, "TrackPopupMenu", ctypes.c_int, w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int,
                      ctypes.c_int, w.HWND, ctypes.c_void_p)
DestroyMenu = _sig(user32, "DestroyMenu", w.BOOL, w.HMENU)
DestroyIcon = _sig(user32, "DestroyIcon", w.BOOL, w.HICON)
GetModuleHandleW = _sig(kernel32, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
GetCurrentThreadId = _sig(kernel32, "GetCurrentThreadId", w.DWORD)

CreateSolidBrush = _sig(gdi32, "CreateSolidBrush", w.HBRUSH, w.COLORREF)
CreatePen = _sig(gdi32, "CreatePen", w.HPEN, ctypes.c_int, ctypes.c_int, w.COLORREF)
DeleteObject = _sig(gdi32, "DeleteObject", w.BOOL, w.HGDIOBJ)
SelectObject = _sig(gdi32, "SelectObject", w.HGDIOBJ, w.HDC, w.HGDIOBJ)
SetBkMode = _sig(gdi32, "SetBkMode", ctypes.c_int, w.HDC, ctypes.c_int)
SetTextColor = _sig(gdi32, "SetTextColor", w.COLORREF, w.HDC, w.COLORREF)
Ellipse = _sig(gdi32, "Ellipse", w.BOOL, w.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
CreateRoundRectRgn = _sig(gdi32, "CreateRoundRectRgn", w.HRGN, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                          ctypes.c_int, ctypes.c_int, ctypes.c_int)
CreateFontW = _sig(gdi32, "CreateFontW", w.HFONT, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                   ctypes.c_int, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD,
                   w.LPCWSTR)
Shell_NotifyIconW = _sig(shell32, "Shell_NotifyIconW", w.BOOL, w.DWORD, ctypes.POINTER(NOTIFYICONDATAW))


def rgb(red: int, green: int, blue: int) -> int:
    return red | (green << 8) | (blue << 16)
