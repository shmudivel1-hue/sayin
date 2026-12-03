"""Где лежат данные пользователя, ресурсы программы и модели.

Переопределения для тестов: DIKTOVKA_DATA_DIR, DIKTOVKA_RESOURCE_DIR, DIKTOVKA_MODELS_DIR.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Skazal"


def app_data_dir() -> Path:
    """%APPDATA%\\Skazal (создаётся при первом обращении)."""
    override = os.environ.get("DIKTOVKA_DATA_DIR")
    if override:
        folder = Path(override)
    elif os.environ.get("APPDATA"):
        folder = Path(os.environ["APPDATA"]) / APP_NAME
    else:
        folder = Path.home() / ".skazal"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def resource_dir() -> Path:
    """Корень ресурсов: внутри сборки PyInstaller (_MEIPASS) или корень репо."""
    override = os.environ.get("DIKTOVKA_RESOURCE_DIR")
    if override:
        return Path(override)
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return Path(bundled)
    return Path(__file__).resolve().parent.parent


def data_file(name: str) -> Path:
    """Файл из ресурсной папки data/ (базовый словарь, значки)."""
    return resource_dir() / "data" / name


def models_dir() -> Path:
    """Папка моделей: переопределение → models/ рядом с ресурсами → %USERPROFILE%\\.skazal\\models."""
    override = os.environ.get("DIKTOVKA_MODELS_DIR")
    if override:
        return Path(override)
    bundled = resource_dir() / "models"
    if bundled.is_dir():
        return bundled
    return Path.home() / ".skazal" / "models"


def user_models_dir() -> Path:
    """%APPDATA%\\Skazal\\models: модели, скачанные по требованию (лёгкая на медленном ПК)."""
    return app_data_dir() / "models"


def settings_path() -> Path:
    return app_data_dir() / "settings.json"


def user_dictionary_path() -> Path:
    return app_data_dir() / "dictionary.json"


def log_path() -> Path:
    return app_data_dir() / "skazal.log"


def last_paste_window_path() -> Path:
    return app_data_dir() / "last_paste_window.json"
