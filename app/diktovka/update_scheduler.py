"""Обновления в работающей программе: проверка при запуске и раз в 6 часов + пункт «Обновить» в трее.

Нашлась новая версия → уведомление «Доступна версия 1.1 — что нового: …» и пункт «Обновить до 1.1».
Клик по уведомлению или пункту → окно «Обновление» (список изменений, «Обновить» / «Позже»); ставится
только по кнопке, не посреди диктовки. Скачанный установщик сверяется (размер + SHA256) в updater;
после запуска установщика программа выходит, установщик сам запустит новую версию.
Без сети / 404 / лимит API при тихой проверке — молча.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from typing import Callable, Optional

from . import VERSION, updater
from .update_source import resolve_api_base, resolve_repo

log = logging.getLogger("diktovka.update_scheduler")

FIRST_CHECK_DELAY_SEC = 20
RECHECK_EVERY_SEC = 600


class UpdateScheduler:
    def __init__(self, get_settings: Callable, save_settings: Callable[[], None], notify: Callable,
                 quit_app: Callable[[], None], open_window: Optional[Callable] = None) -> None:
        self.get_settings, self.save_settings = get_settings, save_settings
        self.notify, self.quit_app = notify, quit_app
        self.open_window = open_window or _open_update_window
        self.available: Optional[updater.UpdateInfo] = None
        self._busy = threading.Lock()
        self._stop = threading.Event()

    def start(self) -> None:
        self._cleanup()
        threading.Thread(target=self._loop, name="UpdateScheduler", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    @staticmethod
    def _cleanup() -> None:
        try:
            updater.cleanup_downloads()
        except Exception:
            log.exception("UPDATE_CLEANUP_FAILED")

    def menu_label(self) -> str:
        return f"Обновить до {self.available.short_version}" if self.available else "Проверить обновления"

    def on_menu_click(self) -> None:
        """Пункт трея или клик по уведомлению → окно «Обновление» (если есть что ставить)."""
        # Всегда свежий ответ API: релиз могли перезалить под тем же тегом (другой SHA), кэш устарел бы.
        info = self.check(silent=False)
        if info:
            self.open_window(info, lambda on_progress: self.install(info, on_progress))

    on_toast_click = on_menu_click

    @staticmethod
    def toast_text(info: updater.UpdateInfo) -> str:
        text = f"Доступна версия {info.short_version}"
        return f"{text} — что нового: {info.first_change}" if info.first_change else text

    # ---------- проверка ----------
    def _loop(self) -> None:
        if self._stop.wait(FIRST_CHECK_DELAY_SEC):
            return
        self._cleanup()   # ещё раз: сразу после обновления установщик прошлой версии мог быть занят (п.R)
        first = True   # при запуске проверяем всегда, дальше — раз в 6 часов
        while not self._stop.is_set():
            if first or updater.due_for_check(self.get_settings().last_update_check):
                first = False
                info = self.check(silent=True)
                if info:
                    self.notify("Сказал", self.toast_text(info), "info")
            if self._stop.wait(RECHECK_EVERY_SEC):
                return

    def check(self, silent: bool) -> Optional[updater.UpdateInfo]:
        settings = self.get_settings()
        repo = resolve_repo(settings)
        if not repo:
            return None
        try:
            info = updater.check(repo, resolve_api_base(settings))
        except updater.UpdateError as error:
            log.warning("UPDATE_CHECK_FAILED=%s", error)
            if not silent:
                self.notify("Сказал", "Не удалось проверить обновления — нет связи с GitHub, попробую позже", "warning")
            return None
        settings.last_update_check = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        self.save_settings()
        self.available = info
        if not info and not silent:
            self.notify("Сказал", f"Установлена последняя версия {VERSION}", "info")
        return info

    # ---------- установка ----------
    def install(self, info: updater.UpdateInfo, on_progress: Optional[Callable[[int, int], None]] = None) -> bool:
        """Скачать, сверить, запустить установщик и выйти. False — не скачалось (старая версия работает)."""
        if not self._busy.acquire(blocking=False):
            return False
        try:
            setup = updater.download(info, on_progress=on_progress)
            updater.run_installer(setup)
        except updater.UpdateError as error:
            log.error("UPDATE_FAILED=%s", error)
            self.notify("Сказал", updater.DOWNLOAD_FAILED_MESSAGE, "warning")
            return False
        except OSError:
            log.exception("UPDATE_INSTALLER_START_FAILED")
            self.notify("Сказал", updater.DOWNLOAD_FAILED_MESSAGE, "warning")
            return False
        finally:
            self._busy.release()
        log.info("UPDATE_INSTALLER_STARTED VERSION=%s QUIT=1", info.version)
        self.quit_app()
        return True


def _open_update_window(info, install) -> None:
    from .update_window import open_update_window
    open_update_window(info, install)
