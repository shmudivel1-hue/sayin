"""Windows 11 прячет новые значки трея под «^». Делаем свой значок видимым всегда:
HKCU\\Control Panel\\NotifyIconSettings\\<id> с ExecutablePath == наш exe → IsPromoted=1.

Запись появляется у Windows не сразу после первого показа значка — звать через несколько секунд после старта
(и при каждом старте: дёшево). Ставим только если IsPromoted ещё нет: выбор пользователя не перебиваем.
"""
from __future__ import annotations

import logging
import os
import sys

log = logging.getLogger("diktovka.tray_promote")

SETTINGS_KEY = r"Control Panel\NotifyIconSettings"


def promote_own_icon(executable: str | None = None) -> int:
    """Вернёт число записей, где выставлен IsPromoted=1."""
    try:
        import winreg
    except ImportError:
        return 0
    target = os.path.normcase(os.path.abspath(executable or sys.executable))
    promoted = 0
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, SETTINGS_KEY)
    except FileNotFoundError:
        return 0
    with root:
        index = 0
        while True:
            try:
                name = winreg.EnumKey(root, index)
            except OSError:
                break
            index += 1
            try:
                with winreg.OpenKey(root, name, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as entry:
                    path, _ = winreg.QueryValueEx(entry, "ExecutablePath")
                    if not _same_executable(str(path), target):
                        continue
                    try:
                        winreg.QueryValueEx(entry, "IsPromoted")
                        continue  # значение уже есть — это выбор пользователя (или наш прошлый), не трогаем
                    except FileNotFoundError:
                        pass
                    winreg.SetValueEx(entry, "IsPromoted", 0, winreg.REG_DWORD, 1)
                    promoted += 1
            except OSError:
                continue
    log.info("TRAY_PROMOTED=%d EXE=%s", promoted, target)
    return promoted



def _same_executable(stored: str, target: str) -> bool:
    """Windows хранит путь полностью или как «{GUID известной папки}\\хвост» — сравниваем по хвосту."""
    if stored.startswith("{") and "}" in stored:
        tail = os.path.normcase(stored.split("}", 1)[1])
        return target.endswith(tail)
    return os.path.normcase(os.path.abspath(os.path.expandvars(stored))) == target
