"""Откуда брать обновления: ОДНА константа адреса репо GitHub.

Пока репо нет, releases/latest отвечает 404 → updater.check() возвращает None («обновлений нет»), без ошибок.
Переопределение без пересборки: settings.update_repo / settings.update_api_base.
"""
from __future__ import annotations

UPDATE_REPO = "shmudivel1-hue/skazal"   # пока релизов нет — API 404 → «обновлений нет»
GITHUB_API_BASE = "https://api.github.com"
PLACEHOLDER_REPO = "OWNER/REPO"


def resolve_repo(settings=None) -> str | None:
    """Адрес репо из настроек или константы; заглушка/пусто → None (проверять нечего)."""
    repo = (getattr(settings, "update_repo", "") or UPDATE_REPO).strip()
    if not repo or repo == PLACEHOLDER_REPO or repo.count("/") != 1:
        return None
    return repo


def resolve_api_base(settings=None) -> str:
    return (getattr(settings, "update_api_base", "") or GITHUB_API_BASE).rstrip("/")
