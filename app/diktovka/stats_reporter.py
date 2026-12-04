"""Раз в день отправляет накопленную статистику, если пользователь разрешил и сайт не против.

Условия: галочка включена, stats_enabled=true и stats_url не пустой в настройках сайта, сегодня ещё не отправляли
и не получали отказ, и есть что отправлять. 204 — счётчики с нуля; 400/413/429 — сегодня больше не пробуем (счётчики
целы); нет сети или 5xx — повтор не чаще раза в 6 часов (не больше 4 запросов в сутки в лежащий приёмник). Нет галочки — ни одного сетевого вызова.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable

from . import stats_transport
from .site_config import SiteConfig
from .stats_payload import build_payload
from .usage_stats import UsageStats, today_key

log = logging.getLogger("diktovka.stats_reporter")

FIRST_CHECK_DELAY_SEC = 120
CHECK_EVERY_SEC = 3600
RETRY_AFTER_FAILURE_SEC = 6 * 3600


def wait_after_check(outcome: str) -> float:
    return RETRY_AFTER_FAILURE_SEC if outcome == stats_transport.RETRY_LATER else CHECK_EVERY_SEC


class StatsReporter:
    def __init__(self, stats: UsageStats, is_enabled: Callable[[], bool], get_config: Callable[[], SiteConfig],
                 version: str, os_name: str, post: Callable[[str, dict], str] = stats_transport.post_stats,
                 today: Callable[[], str] = today_key) -> None:
        self.stats, self._is_enabled, self._get_config = stats, is_enabled, get_config
        self.version, self.os_name, self._post, self._today = version, os_name, post, today
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, name="StatsReporter", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        wait = FIRST_CHECK_DELAY_SEC
        while not self._stop.wait(wait):
            try:
                wait = wait_after_check(self.send_if_due())
            except Exception:
                log.exception("STATS_REPORT_FAILED")
                wait = CHECK_EVERY_SEC

    def send_if_due(self) -> str:
        """Одна проверка. Возвращает причину/итог: off | no_address | done_today | nothing | sent | stop_today | retry_later."""
        config = self._get_config()
        if not self._is_enabled():
            return "off"
        if not config.stats_enabled or not config.stats_url:
            return "no_address"
        day = self._today()
        if self.stats.is_done_for_day(day):
            return "done_today"
        inserted, corrected = self.stats.totals()
        if inserted == 0 and corrected == 0:
            return "nothing"
        outcome = self._post(config.stats_url, build_payload(self.version, self.os_name, inserted, corrected))
        if outcome == stats_transport.SENT:
            self.stats.mark_sent(day, inserted, corrected)
        elif outcome == stats_transport.STOP_TODAY:
            self.stats.mark_stopped_for_day(day)
        return outcome
