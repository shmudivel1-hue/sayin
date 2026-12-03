"""Автозапуск при входе в Windows: значение «Skazal» в HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run."""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

log = logging.getLogger("diktovka.autostart")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Skazal"


def default_command() -> str:
    """Собранная программа — путь к exe; из исходников — pythonw -m diktovka."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    interpreter = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{interpreter}" -m diktovka'


def _winreg():
    import winreg  # только Windows
    return winreg


def current_command(value_name: str = VALUE_NAME) -> Optional[str]:
    winreg = _winreg()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
            return str(value)
    except FileNotFoundError:
        return None


def is_enabled(value_name: str = VALUE_NAME) -> bool:
    return current_command(value_name) is not None


def enable(command: Optional[str] = None, value_name: str = VALUE_NAME) -> str:
    winreg = _winreg()
    command = command or default_command()
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, command)
    log.info("AUTOSTART=on COMMAND=%s", command)
    return command


def disable(value_name: str = VALUE_NAME) -> bool:
    winreg = _winreg()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, value_name)
    except FileNotFoundError:
        return False
    log.info("AUTOSTART=off")
    return True


def set_enabled(enabled: bool) -> None:
    enable() if enabled else disable()
