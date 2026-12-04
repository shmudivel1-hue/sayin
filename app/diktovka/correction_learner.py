"""Обучалка словаря: после вставки до ~60 с смотрит поле и ловит ручные исправления слов.

watch(inserted_text) — звать сразу после вставки (фокус ещё в поле). Каждые 15 с до 60 с читаем поле,
находим замены (correction_diff), каждую новую пару — в словарь (1-й раз «предложено», 2-й — правило включено),
on_event(result, heard, written) — для уведомления в трее; on_words_corrected(n) — сколько слов исправил пользователь
(для анонимной статистики, только число). Поле не читается — тихо ничего.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable, Optional

from .correction_diff import find_corrections

log = logging.getLogger("diktovka.learner")

WATCH_SECONDS = 60.0
POLL_SECONDS = 15.0


class CorrectionLearner:
    def __init__(self, dictionary, on_event: Optional[Callable[[str, str, str], None]] = None,
                 capture=None, watch_seconds: float = WATCH_SECONDS, poll_seconds: float = POLL_SECONDS,
                 clock: Callable[[], float] = time.monotonic,
                 on_words_corrected: Optional[Callable[[int], None]] = None):
        self.dictionary = dictionary
        self.on_event = on_event
        self.on_words_corrected = on_words_corrected
        self._capture = capture
        self.watch_seconds, self.poll_seconds = watch_seconds, poll_seconds
        self._clock = clock
        self._jobs: "queue.Queue[Optional[str]]" = queue.Queue()
        self._watches: list[dict] = []
        self._thread = threading.Thread(target=self._run, name="CorrectionLearner", daemon=True)
        self._thread.start()

    def watch(self, inserted_text: str) -> None:
        if inserted_text and len(inserted_text.split()) >= 2:
            self._jobs.put(inserted_text)

    def stop(self) -> None:
        self._jobs.put(None)

    # ---------- рабочий поток (все COM-вызовы здесь) ----------
    def _capture_field(self):
        if self._capture is None:
            from .field_text_reader import capture_focused
            self._capture = capture_focused
        return self._capture()

    def _run(self) -> None:
        while True:
            timeout = self._next_poll_in()
            try:
                job = self._jobs.get(timeout=timeout)
            except queue.Empty:
                job = ""
            if job is None:
                return
            if job:
                self._start_watch(job)
            self._poll_due()

    def _next_poll_in(self) -> Optional[float]:
        if not self._watches:
            return None
        return max(0.05, min(item["next"] for item in self._watches) - self._clock())

    def _start_watch(self, text: str) -> None:
        try:
            field = self._capture_field()
        except Exception:
            log.exception("LEARNER_CAPTURE_FAILED")
            field = None
        if not field:
            log.info("LEARNER_FIELD=none")
            return
        now = self._clock()
        self._watches.append({"text": text, "field": field, "until": now + self.watch_seconds,
                              "next": now + self.poll_seconds, "seen": set()})

    def _poll_due(self) -> None:
        now = self._clock()
        for item in list(self._watches):
            if item["next"] > now:
                continue
            self._check(item)
            item["next"] = now + self.poll_seconds
            if now >= item["until"]:
                self._watches.remove(item)

    def _check(self, item: dict) -> None:
        try:
            current = item["field"].read()
        except Exception:
            log.exception("LEARNER_READ_FAILED")
            current = None
        if current is None:
            return
        for heard, written in find_corrections(item["text"], current):
            if (heard, written) in item["seen"]:
                continue
            item["seen"].add((heard, written))
            if self.on_words_corrected:
                self.on_words_corrected(len(heard.split()))
            result = self.dictionary.add_suggestion(heard, written)
            log.info("LEARNER_CORRECTION HEARD=%r WRITTEN=%r RESULT=%s", heard, written, result)
            if self.on_event and result != "known":
                try:
                    self.on_event(result, heard, written)
                except Exception:
                    log.exception("LEARNER_EVENT_FAILED")
