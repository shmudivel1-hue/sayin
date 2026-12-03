"""Проба интерфейса на Windows: трей, плашка, автозапуск. Печатает KEY=value.

  python tools/ui_probe.py tray [--seconds N] [--menu]       значок + меню + уведомление
  python tools/ui_probe.py overlay [--seconds N]             плашка hold → continuous → reset, фокус до/после
  python tools/ui_probe.py autostart                         ключ HKCU Run: поставить → проверить → снять
"""
import argparse
import ctypes
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")


def dpi_aware() -> None:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


def foreground() -> int:
    return ctypes.windll.user32.GetForegroundWindow() or 0


def probe_tray(seconds: float, open_menu: bool, promote: bool = False, quiet: bool = False) -> None:
    from diktovka.tray import Tray
    from diktovka.tray_menu import SEPARATOR, MenuItem
    picked = []
    items = lambda: [
        MenuItem("Сказал — готов"), SEPARATOR,
        MenuItem("Клавиша", submenu=[MenuItem("Правый Ctrl", lambda: picked.append("rc"), checked=True),
                                     MenuItem("Caps Lock", lambda: picked.append("caps"))]),
        MenuItem("Enter после вставки", lambda: picked.append("enter")),
        MenuItem("Словарь…", lambda: picked.append("dict")), SEPARATOR,
        MenuItem("Выход", lambda: picked.append("exit")),
    ]
    tray = Tray("Сказал", items)
    tray.start()
    print(f"TRAY_HWND={tray.hwnd}")
    if not quiet:
        tray.notify("Сказал", "Проба уведомления")
    if promote:
        time.sleep(2)
        from diktovka.tray_promote import promote_own_icon
        print(f"PROMOTED={promote_own_icon()}", flush=True)
    for state in ("recording", "recognizing", "idle"):
        time.sleep(0.5)
        tray.set_state(state)
        print(f"TRAY_STATE={state}")
    if open_menu:
        tray.open_menu()
        time.sleep(1)
        print(f"MENU_OPEN={tray.menu_open.is_set()}", flush=True)
        time.sleep(seconds)
        ctypes.windll.user32.keybd_event(0x1B, 0, 0, 0)   # Esc — закрыть меню
        ctypes.windll.user32.keybd_event(0x1B, 0, 2, 0)
        time.sleep(0.5)
        print(f"MENU_OPEN_AFTER_ESC={tray.menu_open.is_set()}")
    time.sleep(seconds)
    print(f"PICKED={','.join(picked) or '-'}")
    tray.stop()
    print("TRAY_STOPPED=1")


def open_own_notepad():
    """Свой Блокнот (если чужих нет) на передний план; вернёт hwnd или None."""
    import subprocess
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from learner_probe import notepad_windows
    before = notepad_windows()
    if before:
        print("NOTEPAD=busy")
        return None
    subprocess.Popen(["notepad.exe"])
    for _ in range(50):
        new = notepad_windows() - before
        if new:
            hwnd = new.pop()
            time.sleep(0.8)
            from learner_probe import bring_to_front
            print(f"NOTEPAD_HWND={hwnd} NOTEPAD_FOREGROUND={int(bring_to_front(hwnd))}")
            return hwnd
        time.sleep(0.2)
    return None


def probe_overlay(seconds: float, with_notepad: bool = False) -> None:
    from diktovka.overlay import Overlay
    notepad = open_own_notepad() if with_notepad else None
    overlay = Overlay()
    overlay.start()
    before = foreground()
    overlay.show("hold")
    time.sleep(seconds / 2)
    after_show = foreground()
    from ctypes import wintypes
    rect = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(overlay.hwnd, ctypes.byref(rect))
    center = wintypes.POINT((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
    ctypes.windll.user32.WindowFromPoint.restype = wintypes.HWND
    under = ctypes.windll.user32.WindowFromPoint(center)
    print(f"CLICK_THROUGH={int(under != overlay.hwnd)} UNDER_CENTER={under}")
    print(f"OVERLAY_HWND={overlay.hwnd} FG_BEFORE={before} FG_AFTER_SHOW={after_show} "
          f"FOCUS_KEPT={int(before == after_show)} LABEL={overlay.clock.label()}")
    overlay.show("continuous")
    time.sleep(seconds / 2)
    print(f"CONTINUOUS_LABEL={overlay.clock.label()}")
    overlay.reset_timer()
    time.sleep(0.3)
    print(f"AFTER_RESET_LABEL={overlay.clock.label()} FG_NOW={foreground()} "
          f"FOCUS_KEPT={int(before == foreground())}")
    time.sleep(seconds / 2)
    overlay.hide()
    time.sleep(0.3)
    visible = ctypes.windll.user32.IsWindowVisible(overlay.hwnd)
    print(f"HIDDEN_VISIBLE={visible}")
    overlay.stop()
    if notepad:
        ctypes.windll.user32.PostMessageW(notepad, 0x0010, 0, 0)
        time.sleep(1)
        print(f"NOTEPAD_CLOSED={int(not ctypes.windll.user32.IsWindow(notepad))}")


def probe_autostart() -> None:
    from diktovka import autostart
    name = "SkazalProbe"
    print(f"BEFORE={autostart.is_enabled(name)}")
    autostart.enable('"C:\\probe.exe"', name)
    print(f"AFTER_ENABLE={autostart.is_enabled(name)} VALUE={autostart.current_command(name)}")
    autostart.disable(name)
    print(f"AFTER_DISABLE={autostart.is_enabled(name)}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["tray", "overlay", "autostart"])
    parser.add_argument("--seconds", type=float, default=6)
    parser.add_argument("--menu", action="store_true")
    parser.add_argument("--quiet", action="store_true", help="без всплывающего уведомления")
    parser.add_argument("--promote", action="store_true", help="показать значок вне «^» (Win11)")
    parser.add_argument("--notepad", action="store_true", help="плашка поверх своего Блокнота")
    args = parser.parse_args()
    dpi_aware()
    {"tray": lambda: probe_tray(args.seconds, args.menu, args.promote, args.quiet), "overlay": lambda: probe_overlay(args.seconds, args.notepad),
     "autostart": probe_autostart}[args.what]()


if __name__ == "__main__":
    main()
