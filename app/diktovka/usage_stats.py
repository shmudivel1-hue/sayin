"""Счётчики для анонимной статистики: сколько слов вставлено и сколько исправлено, и когда это отправляли.

Лежат в %APPDATA%\\Skazal\\stats.json. Только два числа и даты — никакого текста и никаких идентификаторов.
Пока галочка «Помогать улучшать точность» выключена, ничего не считается (add_* молча выходят), а при выключении
накопленное стирается.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from pathlib import Path
from typing import Callable, Optional

from . import paths
from .json_file import read_json, write_json_atomic
from .stats_payload import clamp_count as _clamp

log = logging.getLogger("diktovka.usage_stats")


def stats_path() -> Path:
    return paths.app_data_dir() / "stats.json"


class UsageStats:
    def __init__(self, is_enabled: Callable[[], bool], path: Optional[Path] = None) -> None:
        self._is_enabled = is_enabled
        self._path = path
        self._lock = threading.Lock()
        raw = read_json(self._file(), {})
        raw = raw if isinstance(raw, dict) else {}
        self.words_inserted = _clamp(_int_or_zero(raw.get("words_inserted")))
        self.words_corrected = _clamp(_int_or_zero(raw.get("words_corrected")))
        self.last_sent_day = _day_or_empty(raw.get("last_sent_day"))
        self.stopped_day = _day_or_empty(raw.get("stopped_day"))

    def _file(self) -> Path:
        return self._path or stats_path()

    # ---------- счётчики ----------
    def add_inserted(self, words: int) -> None:
        self._add("words_inserted", words)

    def add_corrected(self, words: int) -> None:
        self._add("words_corrected", words)

    def _add(self, field: str, words: int) -> None:
        if words <= 0 or not self._is_enabled():
            return
        with self._lock:
            setattr(self, field, _clamp(getattr(self, field) + words))
            self._save()

    def totals(self) -> tuple[int, int]:
        with self._lock:
            return self.words_inserted, self.words_corrected

    # ---------- отметки отправки ----------
    def mark_sent(self, day: str, sent_inserted: int, sent_corrected: int) -> None:
        """204: записано — отправленное вычитается (всё накопленное → с нуля), день отмечен."""
        with self._lock:
            self.words_inserted = _clamp(self.words_inserted - sent_inserted)
            self.words_corrected = _clamp(self.words_corrected - sent_corrected)
            self.last_sent_day = day
            self._save()

    def mark_stopped_for_day(self, day: str) -> None:
        """400/413/429: в этот день больше не слать; счётчики остаются."""
        with self._lock:
            self.stopped_day = day
            self._save()

    def is_done_for_day(self, day: str) -> bool:
        return day in (self.last_sent_day, self.stopped_day)

    def reset(self) -> None:
        """Галочку выключили: накопленное стереть."""
        with self._lock:
            self.words_inserted = self.words_corrected = 0
            self._save()

    def _save(self) -> None:
        try:
            write_json_atomic(self._file(), {
                "words_inserted": self.words_inserted, "words_corrected": self.words_corrected,
                "last_sent_day": self.last_sent_day, "stopped_day": self.stopped_day})
        except OSError:
            log.exception("STATS_SAVE_FAILED")


def today_key(now: Optional[dt.datetime] = None) -> str:
    """Сегодняшний день по часам компьютера: «2026-12-04»."""
    return (now or dt.datetime.now()).date().isoformat()


def _int_or_zero(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _day_or_empty(value) -> str:
    try:
        return dt.date.fromisoformat(value).isoformat() if isinstance(value, str) else ""
    except ValueError:
        return ""
