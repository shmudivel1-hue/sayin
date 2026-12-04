"""Настройки с сайта (app-config.json): разбор, проверка, кэш на диске, загрузка.

Файл читается при запуске и раз в сутки (site_config_service). Нет сети, битый JSON или schema ≠ 1 —
остаётся последний сохранённый кэш, а если его нет — умолчания (адрес отчёта об ошибке как в коде, статистика выключена).
Адрес приёмника статистики живёт ТОЛЬКО в этом файле на сайте: в программе его нет.
"""
from __future__ import annotations

import http.client
import json
import logging
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from . import VERSION, paths
from .json_file import read_json, write_json_atomic
from .site_links import APP_CONFIG_URL

log = logging.getLogger("diktovka.site_config")

SUPPORTED_SCHEMA = 1
DEFAULT_FEEDBACK_URL = "https://t.me/skazal_support_bot?start=fb-{version}-{os}"
FETCH_TIMEOUT_SEC = 5.0
MAX_CONFIG_BYTES = 64 * 1024
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass(frozen=True)
class SiteConfig:
    feedback_url: str = DEFAULT_FEEDBACK_URL
    stats_url: str = ""
    stats_enabled: bool = False


def cache_path() -> Path:
    return paths.app_data_dir() / "app-config.json"


def _is_allowed_url(url: Any) -> bool:
    """https везде; http — только на этом же компьютере (тесты с поддельным сервером)."""
    if not isinstance(url, str):
        return False
    parts = urllib.parse.urlparse(url)
    return bool(parts.hostname) and (parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS))


def parse_config(raw: Any) -> Optional[SiteConfig]:
    """Словарь с сайта → SiteConfig; не словарь или schema ≠ 1 → None. Негодное поле → его умолчание."""
    if not isinstance(raw, dict):
        return None
    schema = raw.get("schema")
    if isinstance(schema, bool) or schema != SUPPORTED_SCHEMA:
        return None
    defaults = SiteConfig()
    feedback_url = raw.get("feedback_url")
    stats_url = raw.get("stats_url")
    stats_enabled = raw.get("stats_enabled")
    return SiteConfig(
        feedback_url=feedback_url if _is_allowed_url(feedback_url) else defaults.feedback_url,
        stats_url=stats_url if _is_allowed_url(stats_url) else "",
        stats_enabled=stats_enabled if isinstance(stats_enabled, bool) else defaults.stats_enabled,
    )


def load_cached(path: Optional[Path] = None) -> SiteConfig:
    """Последний сохранённый кэш; нет файла или он негодный — умолчания."""
    return parse_config(read_json(path or cache_path(), None)) or SiteConfig()


def fetch(url: str = APP_CONFIG_URL, timeout: float = FETCH_TIMEOUT_SEC) -> Optional[dict]:
    """Скачать JSON с сайта; любой сбой (нет сети, не JSON, слишком большой) → None."""
    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": f"Skazal/{VERSION}"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(MAX_CONFIG_BYTES + 1)
        if len(body) > MAX_CONFIG_BYTES:
            return None
        data = json.loads(body.decode("utf-8"))
    except (OSError, ValueError, http.client.HTTPException):
        return None
    return data if isinstance(data, dict) else None


def refresh_with_status(url: str = APP_CONFIG_URL, path: Optional[Path] = None,
                        timeout: float = FETCH_TIMEOUT_SEC) -> tuple[SiteConfig, bool]:
    """Скачать и, если файл годный, положить в кэш. (настройки, удалось ли): не удалось — вернётся кэш или умолчания."""
    target = path or cache_path()
    raw = fetch(url, timeout)
    config = parse_config(raw)
    if config is None:
        log.info("SITE_CONFIG=unchanged")
        return load_cached(target), False
    write_json_atomic(target, raw)
    log.info("SITE_CONFIG=updated")
    return config, True


def refresh(url: str = APP_CONFIG_URL, path: Optional[Path] = None, timeout: float = FETCH_TIMEOUT_SEC) -> SiteConfig:
    return refresh_with_status(url, path, timeout)[0]
