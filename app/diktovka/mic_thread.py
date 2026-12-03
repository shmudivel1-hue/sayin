"""Микрофон, которым управляют из одного долгоживущего потока.

PortAudio (WASAPI) создаёт COM-объекты в потоке, где инициализирован и где открыт поток записи. В приложении
модель грузится в потоке, который потом завершается, а нажатия приходят из потока жестов: старт записи в
таком случае падает («Unanticipated host error -9999», и повторное открытие тоже). Здесь все вызовы
MicCapture (импорт sounddevice, prepare, start, stop, set_device, close) идут в одном потоке «Mic», который
живёт столько же, сколько программа; вызывающий ждёт результата (start ~5 мс).
"""
from __future__ import annotations

import logging
import queue
import threading
from typing import Callable

log = logging.getLogger("diktovka.mic_thread")

CALL_TIMEOUT_SEC = 5.0


class MicOnOwnThread:
    def __init__(self, mic) -> None:
        self.mic = mic
        self._calls: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="Mic", daemon=True)
        self._thread.start()

    @property
    def is_running(self) -> bool:
        return self.mic.is_running

    def prepare(self) -> None:
        self._call(self.mic.prepare)

    def start(self) -> None:
        self._call(self.mic.start)

    def stop(self) -> None:
        self._call(self.mic.stop)

    def set_device(self, device) -> None:
        self._call(lambda: self.mic.set_device(device))

    def close(self) -> None:
        self._call(self.mic.close)
        self._calls.put(None)

    def _call(self, func: Callable[[], None]) -> None:
        if threading.current_thread() is self._thread:
            func()
            return
        box: dict = {"done": threading.Event()}
        self._calls.put((func, box))
        if not box["done"].wait(CALL_TIMEOUT_SEC):
            raise TimeoutError("микрофон не ответил за %.0f с" % CALL_TIMEOUT_SEC)
        if "error" in box:
            raise box["error"]

    def _run(self) -> None:
        while True:
            job = self._calls.get()
            if job is None:
                return
            func, box = job
            try:
                func()
            except Exception as error:  # отдаём вызывающему: он покажет «микрофон недоступен»
                box["error"] = error
            finally:
                box["done"].set()
