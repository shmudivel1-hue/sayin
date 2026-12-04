"""Сказал — композитор: собирает готовые модули в программу, сам ничего не распознаёт и не вставляет.

Хук клавиши → жесты (gesture_listener) → микрофон + сессия (dictation_controller) → словарь → вставка
в АКТИВНОЕ окно в одном рабочем потоке (paste_worker) → обучалка. Плашка с таймером, значок трея по
состоянию, уведомления, обновления (update_scheduler). Один экземпляр, DPI-aware, журнал %APPDATA%\\Skazal\\skazal.log.
Запуск: Skazal.exe | python -m diktovka; проверка сборки без окон: --selftest [--out файл].
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import webbrowser

from . import VERSION, paths, settings as settings_store

log = logging.getLogger("diktovka.app")

READY_TOOLTIP = "Сказал — удерживайте {key} и говорите"
WELCOME_TEXT = ("Удерживайте {key} и говорите — отпустили, текст вставится. Двойное нажатие — непрерывная запись. "
                "Меню — правой кнопкой по значку.")
ALREADY_RUNNING_TEXT = "Сказал уже работает — значок микрофона в трее. Удерживайте {key} и говорите."
ENGINE_FAILED_TEXT = "Не удалось загрузить распознавание речи. Переустановите Сказал; подробности — в журнале."
STATS_ON_TEXT = ("Спасибо! Раз в день уйдут только четыре значения: версия, Windows и два числа — сколько слов "
                 "вставлено и сколько исправлено. Ни текста, ни имён. Выключить можно в том же пункте меню.")
TRAY_PROMOTE_DELAYS_SEC = (8, 30, 90, 300)   # паузы между попытками: Windows заводит запись значка не сразу


class SkazalApp:
    def __init__(self, single_instance, test_audio_dir: str | None = None) -> None:
        from .dictionary import Dictionary
        from .overlay import Overlay
        from .tray import Tray
        from .update_scheduler import UpdateScheduler
        from .app_menu import build_menu
        from .feedback_link import os_label
        from .site_config_service import SiteConfigService
        from .stats_reporter import StatsReporter
        from .usage_stats import UsageStats

        self.single_instance = single_instance
        self.test_audio_dir = test_audio_dir
        self.settings = settings_store.load()
        self.dictionary = Dictionary()
        self.overlay = Overlay()
        self.tray = Tray("Сказал — загружаю распознавание…", lambda: build_menu(self))
        self.updates = UpdateScheduler(lambda: self.settings, self.save_settings, self.notify, self.quit)
        self.tray.on_balloon_click = self._on_toast_click
        self.open_url = webbrowser.open     # подменяется в тестах: браузер там не открываем
        self.site_config = SiteConfigService()
        self.usage_stats = UsageStats(lambda: self.settings.share_anonymous_stats)
        self.stats_reporter = StatsReporter(self.usage_stats, lambda: self.settings.share_anonymous_stats,
                                            self.site_config.current, VERSION, os_label())
        self.ready = False
        self.quit_event = threading.Event()
        self.mic = self.session = self.listener = self.learner = self.paste_worker = self.controller = None

    # ---------- жизненный цикл ----------
    def run(self) -> int:
        self.tray.start()
        self.overlay.start()
        self.single_instance.on_second_launch(
            lambda: self.notify("Сказал", ALREADY_RUNNING_TEXT.format(key=self.key_label()), "info"))
        if getattr(sys, "frozen", False):
            self._sync_autostart()
            threading.Thread(target=self._promote_tray_icon, args=(self.quit_event,), name="TrayPromote",
                             daemon=True).start()
        self.updates.start()
        self.site_config.start()
        self.stats_reporter.start()
        threading.Thread(target=self._start_engine, name="EngineLoad", daemon=True).start()
        self.quit_event.wait()
        self._shutdown()
        return 0

    def _start_engine(self) -> None:
        from . import model_profiles as mp
        from .audio_capture import MicCapture
        from .correction_learner import CorrectionLearner
        from .dictation_controller import DictationController
        from .gesture_listener import GestureListener
        from .last_paste_window import LastPasteWindow
        from .mic_thread import MicOnOwnThread
        from .paste_worker import PasteWorker
        from .recognizer import get_recognizer
        from .speech_segmenter import SpeechSession

        try:
            calibration_path = str(paths.app_data_dir() / "model_choice.json")
            user_models = str(paths.user_models_dir())
            profile = mp.choose_profile(self.settings, calibration_path=calibration_path, app_version=VERSION,
                                        extra_models_dir=user_models)
            recognizer = get_recognizer(profile)
            self.session = SpeechSession(recognizer, on_error=lambda e: log.error("SESSION_ERROR=%s", e),
                                         vad_model=mp.vad_model_path(mp.find_models_dir() or profile.models_dir))
        except Exception:
            log.exception("ENGINE_LOAD_FAILED")
            self.tray.set_tooltip("Сказал — ошибка загрузки распознавания")
            self.notify("Сказал", ENGINE_FAILED_TEXT, "error")
            return
        if self.test_audio_dir:
            from .wav_playlist_source import WavPlaylistSource
            source = WavPlaylistSource(self.test_audio_dir, on_audio=self.session.feed)
            log.warning("TEST_AUDIO_DIR=%s FILES=%d (микрофон заменён файлами)", self.test_audio_dir, len(source.files))
        else:
            source = MicCapture(device=self.settings.mic_device, on_audio=self.session.feed)
        self.mic = MicOnOwnThread(source)
        try:
            self.mic.prepare()
        except Exception:
            log.exception("MIC_PREPARE_FAILED")   # нет микрофона сейчас — попробуем на нажатии
        self.learner = CorrectionLearner(self.dictionary, on_event=self._on_learned,
                                         on_words_corrected=self.usage_stats.add_corrected)
        from . import win32_api
        last_window = LastPasteWindow(paths.last_paste_window_path(),
                                      lambda hwnd: win32_api.window_thread_and_pid(hwnd)[1])
        self.paste_worker = PasteWorker(self.dictionary, lambda: self.settings, self.notify, self.learner,
                                        on_idle=lambda: self.controller and self.controller.refresh_tray(),
                                        last_window=last_window, on_words_inserted=self.usage_stats.add_inserted)
        self.controller = DictationController(self.mic, self.session, self.paste_worker, self.overlay, self.tray,
                                              self.notify)
        self.listener = GestureListener(self.settings.hotkey, self.controller.handle)
        self.listener.start()
        self.ready = True
        self.tray.set_tooltip(READY_TOOLTIP.format(key=self.key_label()))
        log.info("READY PROFILE=%s THREADS=%d HOTKEY=%s", profile.name, profile.num_threads, self.settings.hotkey)
        from .light_model_upgrade import upgrade_if_slow
        threading.Thread(target=upgrade_if_slow, name="LightModel", daemon=True,
                         args=(self.session, self.settings, profile, calibration_path, user_models, self.notify,
                               get_recognizer)).start()
        if not self.settings.extra.get("welcomed"):
            self.notify("Сказал работает", WELCOME_TEXT.format(key=self.key_label()), "info")
            self.settings.extra["welcomed"] = True
            self.save_settings()

    def _shutdown(self) -> None:
        log.info("QUIT")
        for stop in (lambda: self.listener and self.listener.stop(), self.updates.stop, self.site_config.stop,
                     self.stats_reporter.stop,
                     lambda: self.mic and self.mic.close(), lambda: self.learner and self.learner.stop(),
                     self.overlay.stop, self.tray.stop):
            try:
                stop()
            except Exception:
                log.exception("SHUTDOWN_STEP_FAILED")

    def quit(self) -> None:
        self.quit_event.set()

    def _on_toast_click(self) -> None:
        """Клик по уведомлению: если это было «Доступна версия …» — окно «Обновление»."""
        if self.updates.available:
            self.updates.on_toast_click()

    # ---------- для меню и модулей ----------
    def notify(self, title: str, text: str, level: str = "info") -> None:
        log.info("NOTIFY LEVEL=%s TEXT=%s", level, text)
        self.tray.notify(title, text, level)

    def save_settings(self) -> None:
        settings_store.save(self.settings)

    def key_label(self) -> str:
        from .app_menu import HOTKEY_LABELS
        return HOTKEY_LABELS.get(self.settings.hotkey, self.settings.hotkey).replace("Правый", "правый")

    def status_text(self) -> str:
        return "готов" if self.ready else "загружаю распознавание…"

    def set_hotkey(self, name: str) -> None:
        self.settings.hotkey = name
        self.save_settings()
        if self.listener:
            self.listener.set_key(name)
        self.tray.set_tooltip(READY_TOOLTIP.format(key=self.key_label()))

    def set_mic(self, name) -> None:
        self.settings.mic_device = name
        self.save_settings()
        if self.mic:
            self.mic.set_device(name)

    def toggle_press_enter(self) -> None:
        self.settings.press_enter = not self.settings.press_enter
        self.save_settings()

    def toggle_learning(self) -> None:
        self.settings.learn_corrections = not self.settings.learn_corrections
        self.save_settings()

    def toggle_anonymous_stats(self) -> None:
        self.settings.share_anonymous_stats = not self.settings.share_anonymous_stats
        self.save_settings()
        if self.settings.share_anonymous_stats:
            self.notify("Сказал", STATS_ON_TEXT, "info")
        else:
            self.usage_stats.reset()

    def report_problem(self) -> None:
        from .feedback_link import build_feedback_url, os_label
        self.open_url(build_feedback_url(self.site_config.current().feedback_url, VERSION, os_label()))

    def open_how_to(self) -> None:
        from .site_links import HOW_TO_URL
        self.open_url(HOW_TO_URL)

    def toggle_autostart(self) -> None:
        self.settings.autostart = not self.settings.autostart
        self.save_settings()
        self._sync_autostart()

    def open_dictionary(self) -> None:
        from .dictionary_editor import open_editor
        open_editor(self.dictionary)

    def open_log(self) -> None:
        os.startfile(str(paths.log_path()))  # noqa: S606 — открыть журнал в Блокноте пользователя

    def _on_learned(self, result: str, heard: str, written: str) -> None:
        if result == "enabled":
            self.notify("Словарь", f"Правило включено: «{heard}» → «{written}»", "info")
        else:
            self.notify("Словарь", f"Предложено: «{heard}» → «{written}» (Словарь… → Предложенные)", "info")

    def _sync_autostart(self) -> None:
        from . import autostart
        try:
            if self.settings.autostart != autostart.is_enabled():
                autostart.set_enabled(self.settings.autostart)
        except OSError:
            log.exception("AUTOSTART_SYNC_FAILED")

    @staticmethod
    def _promote_tray_icon(stop: threading.Event) -> None:
        """Запись значка в реестре Windows заводит не сразу (бывает, через минуты) — пробуем несколько раз."""
        from .tray_promote import promote_own_icon
        for delay in TRAY_PROMOTE_DELAYS_SEC:
            if stop.wait(delay):
                return
            try:
                if promote_own_icon() > 0:
                    return
            except Exception:
                log.exception("TRAY_PROMOTE_FAILED")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="Skazal", description="Сказал — голосовой ввод в активное окно")
    parser.add_argument("--selftest", action="store_true", help="проверить сборку без окон и выйти (KEY=value)")
    parser.add_argument("--out", help="куда записать отчёт --selftest")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--test-audio", help=argparse.SUPPRESS)  # проверки сборки: *.wav вместо микрофона
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.version:
        print(f"VERSION={VERSION}")
        return 0
    if args.selftest:
        from .selftest import run_selftest
        return run_selftest(args.out)
    from . import win32_api
    from .app_logging import setup_logging
    from .single_instance import SingleInstance

    win32_api.make_process_dpi_aware()
    setup_logging()
    single_instance = SingleInstance()
    if not single_instance.acquire():
        return 0
    return SkazalApp(single_instance, test_audio_dir=args.test_audio).run()
