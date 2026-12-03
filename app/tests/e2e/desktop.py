"""Windows desktop helpers for the end-to-end tests: the app under test, Notepad, the clipboard, right Ctrl.

Keys go through SendInput without the app's own input mark, so the keyboard hook sees them exactly as
a person pressing the key. Notepad text is read back by saving the file (works for the classic and the
Windows 11 Notepad alike).
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
READY_MARK = " READY "
APP_READY_TIMEOUT = 120.0


# ---------- keys ----------
def _send(vk: int, up: bool) -> None:
    from diktovka import key_sender
    key_sender.send_events([key_sender.key_event(vk, key_up=up, mark=0)])


def right_ctrl_down() -> None:
    from diktovka import win32_api as w
    _send(w.VK_RCONTROL, False)


def right_ctrl_up() -> None:
    from diktovka import win32_api as w
    _send(w.VK_RCONTROL, True)


def hold_right_ctrl(seconds: float) -> None:
    right_ctrl_down()
    try:
        time.sleep(seconds)
    finally:
        right_ctrl_up()


def tap_right_ctrl(press: float = 0.06) -> None:
    hold_right_ctrl(press)


def double_tap_right_ctrl() -> None:
    tap_right_ctrl()
    time.sleep(0.12)
    tap_right_ctrl()


def send_ctrl(letter: str) -> None:
    from diktovka import key_sender
    from diktovka import win32_api as w
    key_sender.send_events(key_sender.chord_events(w.VK_CONTROL, ord(letter.upper())))


# ---------- clipboard ----------
def set_clipboard_text(text: str) -> None:
    import win32clipboard
    for _ in range(20):
        try:
            win32clipboard.OpenClipboard()
            break
        except Exception:
            time.sleep(0.05)
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def get_clipboard_text() -> Optional[str]:
    import win32clipboard
    for _ in range(20):
        try:
            win32clipboard.OpenClipboard()
            break
        except Exception:
            time.sleep(0.05)
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        return None
    finally:
        win32clipboard.CloseClipboard()


# ---------- the app ----------
def another_copy_running() -> bool:
    """The app's single-instance mutex already exists: another Сказал runs in this session. Starting ours would
    only wake that copy (it shows "already running"), and its hook would answer our key presses too."""
    import ctypes
    from ctypes import wintypes as wt
    from diktovka.single_instance import MUTEX_NAME
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenMutexW.restype = wt.HANDLE
    kernel32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    handle = kernel32.OpenMutexW(0x00100000, False, MUTEX_NAME)   # SYNCHRONIZE
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return False


class App:
    """``python -m diktovka --test-audio <folder>`` (or the exe from SKAZAL_E2E_EXE) with its own data folder.

    With --test-audio every recording plays the next *.wav of the folder in real time instead of the
    microphone; a start shorter than 0.5 s (a tap) does not use up a file."""

    def __init__(self, audio_dir: Path, data_dir: Path, models_dir: str) -> None:
        self.audio_dir, self.data_dir, self.models_dir = audio_dir, data_dir, models_dir
        self.proc: Optional[subprocess.Popen] = None

    @property
    def log_path(self) -> Path:
        return self.data_dir / "skazal.log"

    def log_text(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def start(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, DIKTOVKA_DATA_DIR=str(self.data_dir), DIKTOVKA_MODELS_DIR=self.models_dir,
                   PYTHONIOENCODING="utf-8")
        exe = os.environ.get("SKAZAL_E2E_EXE")
        cmd = [exe] if exe else [sys.executable, "-m", "diktovka"]
        self.proc = subprocess.Popen(cmd + ["--test-audio", str(self.audio_dir)], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=open(self.data_dir / "stderr.txt", "wb"))
        deadline = time.monotonic() + APP_READY_TIMEOUT
        while time.monotonic() < deadline:
            if READY_MARK in self.log_text():
                time.sleep(0.5)   # hook thread up
                return
            if self.proc.poll() is not None:
                raise RuntimeError(f"app exited with code {self.proc.returncode} before READY "
                                   f"(another copy running?):\n{self.log_text()[-3000:]}")
            time.sleep(0.25)
        raise TimeoutError(f"app not READY in {APP_READY_TIMEOUT:.0f} s:\n{self.log_text()[-3000:]}")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# ---------- windows (pywin32 only: pywinauto needs the MFC runtime, absent on a clean Windows) ----------
def find_window(title_part: str) -> Optional[int]:
    import win32gui
    found = []

    def check(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and title_part in win32gui.GetWindowText(hwnd):
            found.append(hwnd)
        return True
    win32gui.EnumWindows(check, None)
    return found[0] if found else None


def bring_to_front(hwnd: int, attempts: int = 10) -> bool:
    """SetForegroundWindow with the input of the current foreground thread attached (the usual way around
    the foreground lock for a background test process)."""
    import win32api
    import win32con
    import win32gui
    import win32process
    for _ in range(attempts):
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        current = win32gui.GetForegroundWindow()
        own_thread = win32api.GetCurrentThreadId()
        other_thread = win32process.GetWindowThreadProcessId(current)[0] if current else 0
        attached = bool(other_thread and other_thread != own_thread)
        try:
            if attached:
                win32process.AttachThreadInput(own_thread, other_thread, True)
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        finally:
            if attached:
                win32process.AttachThreadInput(own_thread, other_thread, False)
        time.sleep(0.3)
        if win32gui.GetForegroundWindow() == hwnd:
            return True
    return False


# ---------- Notepad ----------
class Notepad:
    """One Notepad window (or tab) with a fresh file; text is read back by saving it."""

    def __init__(self, folder: Path) -> None:
        self.path = folder / f"skazal_e2e_{uuid.uuid4().hex[:8]}.txt"
        self.path.write_text("", encoding="utf-8")
        self.hwnd: Optional[int] = None

    def open(self, timeout: float = 20.0):
        subprocess.Popen(["notepad.exe", str(self.path)])
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not self.hwnd:
            time.sleep(0.3)
            self.hwnd = find_window(self.path.stem)
        assert self.hwnd, f"Notepad with {self.path.name} did not open in {timeout:.0f} s"
        self.focus()
        return self

    def title(self) -> str:
        import win32gui
        return win32gui.GetWindowText(self.hwnd) if self.hwnd and win32gui.IsWindow(self.hwnd) else ""

    def focus(self) -> None:
        import win32gui
        assert self.path.stem in self.title(), f"our Notepad tab is not active: {self.title()!r}"
        assert bring_to_front(self.hwnd), f"Notepad is not the active window (foreground {win32gui.GetForegroundWindow()})"
        time.sleep(0.3)

    def read(self, timeout: float = 5.0) -> str:
        """Ctrl+S, then the file content (utf-8, BOM dropped)."""
        before = self.path.stat().st_mtime_ns
        send_ctrl("s")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.path.stat().st_mtime_ns != before:
                time.sleep(0.2)
                break
            time.sleep(0.1)
        return self.path.read_bytes().decode("utf-8", errors="replace").lstrip("\ufeff")

    def wait_for_text(self, minimum_chars: int, timeout: float = 20.0) -> str:
        deadline = time.monotonic() + timeout
        text = ""
        while time.monotonic() < deadline:
            text = self.read()
            if len(text.strip()) >= minimum_chars:
                return text
            time.sleep(0.5)
        return text

    def close(self) -> None:
        """Close only our file: Ctrl+W closes the tab in the Windows 11 Notepad (other tabs stay);
        the classic Notepad ignores Ctrl+W, so then the window gets WM_CLOSE. The file is saved first and
        deleted only when our tab is gone (a deleted file under an open tab makes Notepad show an error box)."""
        import win32con
        import win32gui
        try:
            if self.path.stem in self.title() and bring_to_front(self.hwnd):
                send_ctrl("s")
                time.sleep(0.4)
                send_ctrl("w")
                self._wait_gone(3.0)
            if self.path.stem in self.title():
                win32gui.PostMessage(self.hwnd, win32con.WM_CLOSE, 0, 0)
                self._wait_gone(3.0)
            if self.path.stem in self.title():
                raise RuntimeError(f"Notepad tab {self.path.name} is still open: {self.title()!r}")
            try:
                self.path.unlink()
            except OSError:
                pass
        finally:
            self.hwnd = None

    def _wait_gone(self, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self.path.stem in self.title():
            time.sleep(0.2)
