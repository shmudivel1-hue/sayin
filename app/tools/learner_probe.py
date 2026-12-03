"""Проба обучалки словаря в Блокноте (Windows, ЗАМОК РАБОЧЕГО СТОЛА!). Печатает KEY=value.

Открывает свой Блокнот, печатает фразу, обучалка ловит поле, исправляем слово через SendInput,
ждём предложение (≤ 60 с); второй раз то же исправление → правило включено. Словарь — во временной папке.
В конце текст стирается, Блокнот закрывается.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as w
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
os.environ["DIKTOVKA_DATA_DIR"] = tempfile.mkdtemp(prefix="diktovka_probe_")

user32 = ctypes.windll.user32
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x2, 0x4
VK = {"ctrl": 0x11, "shift": 0x10, "left": 0x25, "right": 0x27, "end": 0x23, "a": 0x41, "delete": 0x2E}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD), ("time", w.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", w.DWORD), ("u", _U)]


def send(events):
    array = (INPUT * len(events))()
    for i, (vk, scan, flags) in enumerate(events):
        array[i].type = 1
        array[i].ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    user32.SendInput(len(events), array, ctypes.sizeof(INPUT))
    time.sleep(0.05)


def type_text(text):
    for ch in text:
        send([(0, ord(ch), KEYEVENTF_UNICODE), (0, ord(ch), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)])


EXTENDED = {"left", "right", "end", "delete"}   # без KEYEVENTF_EXTENDEDKEY стрелки = цифровой блок, Shift слетает


def press(*names):
    ext = lambda n: 0x1 if n in EXTENDED else 0
    down = [(VK[n], 0, ext(n)) for n in names]
    up = [(VK[n], 0, KEYEVENTF_KEYUP | ext(n)) for n in reversed(names)]
    send(down + up)


def notepad_windows():
    found = []
    proto = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def collect(hwnd, _):
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, name, 64)
        if name.value == "Notepad" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True
    user32.EnumWindows(proto(collect), 0)
    return set(found)


def bring_to_front(hwnd) -> bool:
    """Alt-приём: Windows разрешает SetForegroundWindow после «нажатия» клавиши нашим процессом."""
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.3)
    user32.keybd_event(0x1B, 0, 0, 0)   # Esc: одиночный Alt включил режим меню Блокнота — выключить
    user32.keybd_event(0x1B, 0, 2, 0)
    time.sleep(0.2)
    return user32.GetForegroundWindow() == hwnd


def replace_word_before_end(words_back, old_len, new_word):
    press("ctrl", "end")
    for _ in range(words_back):
        press("ctrl", "left")
    for _ in range(old_len):
        press("shift", "right")
    type_text(new_word)


def main():
    from diktovka.correction_learner import CorrectionLearner
    from diktovka.dictionary import Dictionary
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    dictionary = Dictionary()
    events = []
    learner = CorrectionLearner(dictionary, lambda *e: events.append((time.time(), e)))
    before = notepad_windows()
    if before:
        print(f"NOTEPAD=busy OPEN_WINDOWS={len(before)} (чужой Блокнот открыт — новая вкладка ушла бы к нему, стоп)")
        return 1
    subprocess.Popen(["notepad.exe"])
    hwnd = None
    for _ in range(50):
        new = notepad_windows() - before
        if new:
            hwnd = new.pop()
            break
        time.sleep(0.2)
    if not hwnd:
        print("NOTEPAD=not_found (новое окно не появилось — возможно, открылась вкладка в чужом окне)")
        return 1
    time.sleep(1.0)
    ok = bring_to_front(hwnd)
    print(f"NOTEPAD_HWND={hwnd} FOREGROUND_OK={int(ok)}")
    if ok:   # Блокнот Win11 восстанавливает прошлую сессию — начинаем с пустого документа
        press("ctrl", "a")
        press("delete")
        time.sleep(0.3)
    if not ok:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)
        print("STOP=notepad_not_foreground (печатать в чужое окно нельзя)")
        return 1
    for round_no, phrase in enumerate(("открой тремор и проверь код", " потом спроси тремор еще раз"), 1):
        press("ctrl", "end")
        type_text(phrase)
        learner.watch(phrase.strip())
        time.sleep(1.0)
        words_back = 4 if round_no == 1 else 3       # «тремор» — 4-е / 3-е слово с конца
        if user32.GetForegroundWindow() != hwnd and not bring_to_front(hwnd):
            print("STOP=focus_lost")
            return 1
        replace_word_before_end(words_back, 6, "Tremor")
        time.sleep(0.5)
        from diktovka.field_text_reader import capture_focused
        field = capture_focused()
        print(f"FIELD_KIND={type(field).__name__ if field else None} FIELD_TEXT={field.read() if field else None!r}",
              flush=True)
        started = time.time()
        while time.time() - started < 65 and len(events) < round_no:
            time.sleep(0.5)
        if len(events) >= round_no:
            moment, event = events[round_no - 1]
            print(f"ROUND={round_no} EVENT={event[0]} HEARD={event[1]} WRITTEN={event[2]} "
                  f"SECONDS_AFTER_FIX={moment - started:.1f}")
        else:
            print(f"ROUND={round_no} EVENT=none_in_65s")
    print(f"APPLY_AFTER={dictionary.apply('скажи тремор привет')}")
    print(f"SUGGESTIONS={[(s.heard, s.written, s.count) for s in dictionary.suggestions]}")
    if user32.GetForegroundWindow() != hwnd and not bring_to_front(hwnd):
        print("CLEANUP=notepad_not_foreground — текст не стёрт, Блокнот оставлен")
        return 1
    press("ctrl", "a")
    press("delete")
    time.sleep(0.5)
    from diktovka.field_text_reader import capture_focused
    left = capture_focused()
    print(f"TEXT_LEFT_BEFORE_CLOSE={left.read() if left else None!r}")
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    time.sleep(1.5)
    print(f"NOTEPAD_CLOSED={int(not user32.IsWindow(hwnd))}")
    learner.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
