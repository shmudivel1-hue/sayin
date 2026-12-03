"""Команды жестов → микрофон, отрез в сессии распознавания, плашка, значок трея.

Команды (gestures.py) приходят из потока обработчиков хука. Здесь только быстрое: старт/стоп микрофона
(~5 мс), отметка отреза в сессии (request_cut — порядок «звук до отпускания → этот кусок» держится здесь),
плашка. Ожидание текста, словарь и вставка — в PasteWorker (один рабочий поток).
"""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("diktovka.controller")

MIC_FAILED_TEXT = ("Микрофон недоступен. Параметры → Конфиденциальность и защита → Микрофон → "
                   "«Разрешить классическим приложениям доступ к микрофону»")


class DictationController:
    def __init__(self, mic, session, paste_worker, overlay, tray, notify) -> None:
        self.mic, self.session, self.paste_worker = mic, session, paste_worker
        self.overlay, self.tray, self.notify = overlay, tray, notify
        self.continuous = False
        self._lock = threading.Lock()

    def handle(self, command: str) -> None:
        handler = getattr(self, "_on_" + command, None)
        if handler is None:
            log.warning("UNKNOWN_COMMAND=%s", command)
            return
        with self._lock:
            log.info("GESTURE=%s", command)
            handler()

    # ---------- команды ----------
    def _on_mic_open(self) -> None:
        self._start_mic()

    def _on_hold_start(self) -> None:
        if self.mic.is_running:
            self.overlay.show("hold")
            self.tray.set_state("recording")

    def _on_mic_discard(self) -> None:
        if self.continuous:
            return
        self.mic.stop()
        self.session.discard()
        self.overlay.hide()
        self.refresh_tray()

    def _on_hold_end(self) -> None:
        self.mic.stop()
        self.overlay.hide()
        self._submit("piece")

    def _on_continuous_on(self) -> None:
        self.continuous = True
        self.paste_worker.begin_session()
        if self._start_mic():
            self.overlay.show("continuous")
            self.tray.set_state("recording")

    def _on_cut(self) -> None:
        self.overlay.reset_timer()
        self._submit("session_piece" if self.continuous else "piece")

    def _on_continuous_off(self) -> None:
        self.continuous = False
        self.mic.stop()
        self.overlay.hide()
        self._submit("session_end")

    # ---------- общее ----------
    def _start_mic(self) -> bool:
        if self.mic.is_running:
            return True
        try:
            self.mic.start()
            return True
        except Exception:
            log.exception("MIC_START_FAILED")
            self.overlay.hide()
            self.notify("Сказал", MIC_FAILED_TEXT, "error")
            return False

    def _submit(self, kind: str) -> None:
        released_at = time.perf_counter()
        wait_text = self.session.request_cut()   # всё, что микрофон отдал до этого мига, — в этот кусок
        self.paste_worker.submit(wait_text, released_at, kind)
        self.tray.set_state("recording" if self.mic.is_running else "recognizing")

    def refresh_tray(self) -> None:
        self.tray.set_state("recording" if self.mic.is_running else "idle")
