"""Настройки программы: dataclass + load()/save() в %APPDATA%\\Skazal\\settings.json.

Незнакомые ключи (их пишут другие модули, например замер модели) сохраняются в `extra` и не теряются.
"""
from __future__ import annotations

import dataclasses
import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from . import paths
from .json_file import read_json, write_json_atomic

log = logging.getLogger("diktovka.settings")

HOTKEYS = ("right_ctrl", "right_alt", "caps_lock", "scroll_lock", "pause")


@dataclass
class Settings:
    hotkey: str = "right_ctrl"
    press_enter: bool = False
    mic_device: Optional[str] = None
    autostart: bool = True
    model_profile: str = "auto"
    threads: int = 0
    last_update_check: str = ""
    update_repo: str = ""          # пусто → UPDATE_REPO из update_source.py
    update_api_base: str = ""      # пусто → https://api.github.com
    learn_corrections: bool = True
    share_anonymous_stats: bool = False   # «Помогать улучшать точность (анонимно)»: по умолчанию выкл
    extra: dict[str, Any] = field(default_factory=dict)


def _known_fields() -> dict[str, dataclasses.Field]:
    return {f.name: f for f in dataclasses.fields(Settings) if f.name != "extra"}


def from_dict(raw: dict[str, Any]) -> Settings:
    """Собрать Settings из словаря: неверные типы → значение по умолчанию, незнакомое → extra."""
    defaults = Settings()
    known = _known_fields()
    values: dict[str, Any] = {}
    extra: dict[str, Any] = dict(raw.get("extra") or {}) if isinstance(raw.get("extra"), dict) else {}
    for key, value in raw.items():
        if key == "extra":
            continue
        if key not in known:
            extra[key] = value
            continue
        default = getattr(defaults, key)
        if default is None or value is None or isinstance(value, type(default)):
            if isinstance(default, int) and not isinstance(default, bool) and isinstance(value, bool):
                continue
            values[key] = value
        else:
            log.warning("SETTING_IGNORED=%s VALUE=%r", key, value)
    settings = Settings(**values, extra=extra)
    if settings.hotkey not in HOTKEYS:
        settings.hotkey = defaults.hotkey
    return settings


def to_dict(settings: Settings) -> dict[str, Any]:
    data = {name: getattr(settings, name) for name in _known_fields()}
    data.update(settings.extra)
    return data


def load(path: Optional[Path] = None) -> Settings:
    """Битый файл → умолчания, но не молча: WARN в журнал и копия рядом (settings.json.broken)."""
    path = Path(path or paths.settings_path())
    raw = read_json(path, None)
    if raw is None or not isinstance(raw, dict):
        if path.exists():
            backup = path.with_name(path.name + ".broken")
            try:
                shutil.copyfile(path, backup)
            except OSError:
                backup = None
            log.warning("SETTINGS_BROKEN=%s RESET_TO_DEFAULTS=1 BACKUP=%s", path, backup)
        raw = {}
    return from_dict(raw)


def save(settings: Settings, path: Optional[Path] = None) -> None:
    write_json_atomic(path or paths.settings_path(), to_dict(settings))
