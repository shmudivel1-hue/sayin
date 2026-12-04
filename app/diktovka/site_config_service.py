"""Держит актуальные настройки сайта: кэш читается сразу, обновление — в фоне при запуске и раз в сутки.

Не удалось скачать (сеть ещё не поднялась после входа в Windows, сайт лёг) — повтор через 1, 5, 15, 60 минут и дальше
раз в час, пока не получится; потом снова раз в сутки."""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable, Optional

from . import site_config
from .site_config import SiteConfig
from .site_links import APP_CONFIG_URL

log = logging.getLogger("diktovka.site_config_service")

FIRST_REFRESH_DELAY_SEC = 5
REFRESH_EVERY_SEC = 24 * 3600
RETRY_AFTER_FAILURE_SEC = (60, 300, 900, 3600)


def wait_after_attempt(succeeded: bool, failures_in_row: int, every_sec: float = REFRESH_EVERY_SEC) -> float:
    """Сколько ждать до следующей попытки; failures_in_row — сколько неудач подряд уже было (с этой)."""
    if succeeded:
        return every_sec
    steps = RETRY_AFTER_FAILURE_SEC
    return min(steps[min(failures_in_row, len(steps)) - 1], every_sec)


class SiteConfigService:
    def __init__(self, url: str = APP_CONFIG_URL, path: Optional[Path] = None,
                 refresh: Callable[..., tuple[SiteConfig, bool]] = site_config.refresh_with_status,
                 first_delay_sec: float = FIRST_REFRESH_DELAY_SEC, every_sec: float = REFRESH_EVERY_SEC) -> None:
        self._url, self._path, self._refresh = url, path, refresh
        self._first_delay_sec, self._every_sec = first_delay_sec, every_sec
        self._config = site_config.load_cached(path)     # быстрый файл с диска: запуск не ждёт сеть
        self._stop = threading.Event()

    def current(self) -> SiteConfig:
        return self._config

    def start(self) -> None:
        threading.Thread(target=self._loop, name="SiteConfig", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        wait, failures_in_row = self._first_delay_sec, 0
        while not self._stop.wait(wait):
            try:
                self._config, succeeded = self._refresh(self._url, self._path)
            except Exception:
                log.exception("SITE_CONFIG_REFRESH_FAILED")
                succeeded = False
            failures_in_row = 0 if succeeded else failures_in_row + 1
            wait = wait_after_attempt(succeeded, failures_in_row, self._every_sec)
