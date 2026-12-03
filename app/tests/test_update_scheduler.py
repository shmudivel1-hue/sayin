"""Клик «Обновить до X» спрашивает API заново: релиз могли перезалить под тем же тегом с другим SHA."""
from types import SimpleNamespace

from diktovka import update_scheduler, updater
from diktovka.update_scheduler import UpdateScheduler


def test_menu_click_uses_fresh_release_info(monkeypatch):
    settings = SimpleNamespace(last_update_check="", update_repo="", update_api_base="")
    stale = updater.UpdateInfo("1.1.1", "https://example.invalid/old", "0" * 64, 10)
    fresh = updater.UpdateInfo("1.1.1", "https://example.invalid/new", "a" * 64, 12)
    answers = [fresh]
    monkeypatch.setattr(update_scheduler, "resolve_repo", lambda s: "owner/repo")
    monkeypatch.setattr(update_scheduler, "resolve_api_base", lambda s: "https://api.example.invalid")
    monkeypatch.setattr(updater, "check", lambda repo, base: answers.pop(0))
    scheduler = UpdateScheduler(lambda: settings, lambda: None, lambda *a: None, lambda: None)
    scheduler.available = stale                       # прошлая тихая проверка
    opened = []
    scheduler.open_window = lambda info, install: opened.append(info)
    scheduler.on_menu_click()
    assert opened == [fresh]



def test_toast_text_and_menu_label_use_short_version():
    info = updater.UpdateInfo("1.1.0", "https://x.invalid/a", "a" * 64, 1, first_change="Весь текст сессии")
    scheduler = UpdateScheduler(lambda: None, lambda: None, lambda *a: None, lambda: None, open_window=lambda *a: None)
    scheduler.available = info
    assert scheduler.menu_label() == "Обновить до 1.1"
    assert scheduler.toast_text(info) == "Доступна версия 1.1 — что нового: Весь текст сессии"


def test_window_install_callback_downloads_and_quits(monkeypatch):
    info = updater.UpdateInfo("1.1.0", "https://x.invalid/a", "a" * 64, 1)
    quits, opened = [], []
    scheduler = UpdateScheduler(lambda: None, lambda: None, lambda *a: None, lambda: quits.append(1),
                                open_window=lambda i, install: opened.append(install))
    monkeypatch.setattr(update_scheduler, "resolve_repo", lambda s: "owner/repo")
    monkeypatch.setattr(update_scheduler, "resolve_api_base", lambda s: "https://api.example.invalid")
    monkeypatch.setattr(updater, "check", lambda repo, base: info)
    monkeypatch.setattr(updater, "download", lambda i, on_progress=None: (on_progress(1, 1), "setup.exe")[1])
    monkeypatch.setattr(updater, "run_installer", lambda path: None)
    scheduler.get_settings = lambda: SimpleNamespace(last_update_check="")
    scheduler.on_menu_click()
    progress = []
    assert opened[0](lambda d, t: progress.append((d, t))) is True
    assert quits == [1] and progress == [(1, 1)]


def test_failed_download_keeps_app_running(monkeypatch):
    info = updater.UpdateInfo("1.1.0", "https://x.invalid/a", "a" * 64, 1)
    quits, notes = [], []
    scheduler = UpdateScheduler(lambda: None, lambda: None, lambda *a: notes.append(a), lambda: quits.append(1),
                                open_window=lambda *a: None)

    def broken(i, on_progress=None):
        raise updater.UpdateError("sha")
    monkeypatch.setattr(updater, "download", broken)
    assert scheduler.install(info) is False
    assert quits == [] and updater.DOWNLOAD_FAILED_MESSAGE in notes[0]


def test_release_notes_sections_and_display_text():
    from diktovka.release_notes import parse_release_notes
    body = ("Сказал 1.1.0\nSHA256: " + "a" * 64 + "\nSize: 5\nЧто нового:\n- Весь текст сессии\n- Окно\n"
            "What's new:\n- Whole session text\n")
    notes = parse_release_notes(body)
    assert notes.whats_new == "- Весь текст сессии\n- Окно"
    assert notes.whats_new_en == "- Whole session text"
    assert notes.first_change == "Весь текст сессии"
    assert "SHA256" not in notes.display_text and "Size" not in notes.display_text
    assert notes.display_text.startswith("Сказал 1.1.0") and "What's new:" in notes.display_text


def test_check_interval_is_six_hours():
    import datetime as dt
    now = dt.datetime(2026, 12, 3, 12, tzinfo=dt.timezone.utc)
    assert not updater.due_for_check((now - dt.timedelta(hours=5)).isoformat(), now)
    assert updater.due_for_check((now - dt.timedelta(hours=6)).isoformat(), now)
