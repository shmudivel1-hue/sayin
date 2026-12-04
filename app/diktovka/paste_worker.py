"""Один рабочий поток: дождаться текста куска → словарь → вставка в активное окно → обучалка / уведомления.

Непрерывная запись (с 1.1.0): каждый отрез вставляет свой кусок сразу, а завершение (второе двойное)
вставляет ВЕСЬ текст сессии — все куски от включения до выключения и хвост, по порядку, через пробел.
Пустая сессия — ничего. Порядок «начало сессии → куски → конец» держит очередь заданий.
Первое нажатие закрывающего двойного — тоже отрез; его кусок не вставляется отдельно, если за
SESSION_END_GRACE_SEC пришло завершение: он войдёт в текст сессии (иначе вышел бы дважды).

Правила: окно администратора: не вставляем, текст в буфере + уведомление; вставка
не подтвердилась (окно не забрало текст): текст оставить в буфере + уведомление; подтвердилась:
буфер вернулся как был (это делает text_inserter).
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable

from .last_paste_window import LastPasteWindow

log = logging.getLogger("diktovka.paste_worker")

CUT_TIMEOUT_SEC = 30.0
SESSION_END_GRACE_SEC = 0.6   # отпускание 1-го нажатия → отпускание 2-го у двойного (порог двойного 0,45 с + само нажатие)
NOT_CONFIRMED_TEXT = "Вставка не подтвердилась — текст в буфере, нажмите Ctrl+V"
ADMIN_WINDOW_TEXT = "Окно запущено от администратора — вставка невозможна, текст в буфере обмена"
REASON_SHORT_RU = {
    "no_window": "нет активного окна",
    "clipboard_busy": "буфер обмена занят другой программой",
    "send_input_failed": "Windows не приняла нажатие Ctrl+V",
}
TEXT_IN_CLIPBOARD_TEXT = "Вставить не удалось ({reason}) — текст в буфере обмена, нажмите Ctrl+V"


class PasteWorker:
    def __init__(self, dictionary, get_settings: Callable, notify: Callable, learner=None,
                 on_idle: Callable[[], None] = lambda: None, insert=None, current_window=None,
                 last_window=None, on_words_inserted: Callable[[int], None] = lambda words: None) -> None:
        self.dictionary, self.get_settings, self.notify = dictionary, get_settings, notify
        self.on_words_inserted = on_words_inserted
        if insert is None:                                  # Windows-модули — только на Windows (тесты на маке)
            from .text_inserter import insert_text as insert
        if current_window is None:
            from .foreground_window import active_window as current_window
        self.learner, self.on_idle, self.insert, self.current_window = learner, on_idle, insert, current_window
        # окно прошлой удачной вставки (помнит и после перезапуска): следующий кусок туда же — через пробел
        self._last_window = last_window or LastPasteWindow(None, lambda hwnd: 0)
        self._session: list[str] = []   # куски текущей непрерывной записи (уже после словаря)
        self._pending = None            # задание, вынутое из очереди при ожидании закрывающего двойного
        self._jobs: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="PasteWorker", daemon=True)
        self._thread.start()

    def submit(self, wait_text: Callable[[float], str], released_at: float, kind: str = "piece") -> None:
        """kind: 'piece' — вставить кусок; 'session_piece' — кусок непрерывной записи (вставить и запомнить);
        'session_end' — хвост: вставить весь текст сессии."""
        self._jobs.put((wait_text, released_at, kind))

    def begin_session(self) -> None:
        self._jobs.put("begin_session")

    def stop(self) -> None:
        self._jobs.put(None)
        self._thread.join(3)

    def _run(self) -> None:
        while True:
            job, self._pending = (self._pending if self._pending is not None else self._jobs.get()), None
            if job is None:
                return
            if job == "begin_session":
                self._session = []
                continue
            try:
                self._paste_piece(*job)
            except Exception:
                log.exception("PASTE_JOB_FAILED")
            if self._jobs.empty():
                self.on_idle()

    def _paste_piece(self, wait_text, released_at: float, kind: str = "piece") -> None:
        heard = (wait_text(CUT_TIMEOUT_SEC) or "").strip()
        text_ms = int((time.perf_counter() - released_at) * 1000)
        if heard:
            self.dictionary.reload_if_changed()
            heard = self.dictionary.apply(heard)
        if kind == "session_piece" and heard:
            self._session.append(heard)
            if self._session_end_follows(released_at):
                log.info("PIECE KIND=session_piece HELD_FOR_SESSION_END=1 TEXT_MS=%d", text_ms)
                return
        if kind == "session_end":
            heard = " ".join(self._session + ([heard] if heard else []))
            log.info("SESSION_END PIECES=%d", len(self._session))
            self._session = []
        if not heard:
            log.info("PIECE=empty KIND=%s TEXT_MS=%d", kind, text_ms)
            return
        text = heard
        settings = self.get_settings()
        window = self.current_window()
        if self._last_window.is_same(window) and not settings.press_enter:
            text = " " + text       # продолжение в том же окне: «…блокноте. Первый…», а не «…блокноте.Первый…»
        result = self.insert(text, press_enter=bool(settings.press_enter))
        self._last_window.remember(window if result.ok else None)
        log.info("PIECE KIND=%s CHARS=%d TEXT_MS=%d PASTED_MS=%d OK=%d READ=%d REASON=%s", kind, len(text), text_ms,
                 int((time.perf_counter() - released_at) * 1000), result.ok, result.read_by_target,
                 result.reason or "-")
        self._after_insert(text, result, settings)

    def _session_end_follows(self, released_at: float) -> bool:
        """Подождать до released_at + SESSION_END_GRACE_SEC: следующее задание — завершение сессии?"""
        try:
            job = self._jobs.get(timeout=max(0.001, released_at + SESSION_END_GRACE_SEC - time.perf_counter()))
        except queue.Empty:
            return False
        self._pending = job
        return isinstance(job, tuple) and job[2] == "session_end"

    def _after_insert(self, text: str, result, settings) -> None:
        if result.ok and result.read_by_target:
            self.on_words_inserted(len(text.split()))
            if self.learner and settings.learn_corrections:
                self.learner.watch(text.strip())
            return
        if result.ok:                                   # п.Q: окно не забрало текст
            self._leave_in_clipboard(text)
            self.notify("Сказал", NOT_CONFIRMED_TEXT, "warning")
        elif result.reason == "admin_window":           # п.H: text_inserter уже оставил текст в буфере
            self.notify("Сказал", ADMIN_WINDOW_TEXT, "warning")
        else:
            if result.reason != "no_window":            # no_window: текст уже в буфере
                self._leave_in_clipboard(text)
            reason = REASON_SHORT_RU.get(result.reason, result.reason)
            self.notify("Сказал", TEXT_IN_CLIPBOARD_TEXT.format(reason=reason), "warning")

    @staticmethod
    def _leave_in_clipboard(text: str) -> None:
        from . import clipboard_guard
        try:
            clipboard_guard.put_text(text.strip())
        except OSError:
            log.exception("LEAVE_IN_CLIPBOARD_FAILED")
