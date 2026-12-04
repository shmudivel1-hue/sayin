from types import SimpleNamespace

from diktovka import VERSION
from diktovka.app import SkazalApp
from diktovka.app_menu import build_menu
from diktovka.settings import Settings
from diktovka.site_config import SiteConfig
from diktovka.tray_menu import number_actions

STATS_LABEL = "Помогать улучшать точность (анонимно)"


def labels(items):
    return [item.label for item in items]


def fake_app(settings=None):
    calls = []
    app = SimpleNamespace(
        settings=settings or Settings(), calls=calls, opened=[], status_text=lambda: "готов",
        updates=SimpleNamespace(menu_label=lambda: "Проверить обновления", on_menu_click=lambda: None),
        site_config=SimpleNamespace(current=lambda: SiteConfig()),
        usage_stats=SimpleNamespace(reset=lambda: calls.append("reset")),
        save_settings=lambda: calls.append("save"), notify=lambda *a: calls.append(("notify",) + a),
        open_dictionary=lambda: None, open_log=lambda: None, quit=lambda: None, set_mic=lambda n: None,
        set_hotkey=lambda n: None, toggle_press_enter=lambda: None, toggle_learning=lambda: None,
        toggle_autostart=lambda: None)
    app.open_url = app.opened.append
    for name in ("toggle_anonymous_stats", "report_problem", "open_how_to"):
        setattr(app, name, getattr(SkazalApp, name).__get__(app))
    return app


def test_new_menu_items_exist_in_the_right_places(monkeypatch):
    monkeypatch.setattr("diktovka.app_menu._mic_items", lambda app: [])
    items = build_menu(fake_app())
    names = labels(items)
    assert names.index("? Как пользоваться") == names.index("Открыть журнал") + 1
    assert "Сообщить об ошибке / идея" in names and STATS_LABEL in names


def test_stats_checkbox_is_off_by_default_and_follows_setting(monkeypatch):
    monkeypatch.setattr("diktovka.app_menu._mic_items", lambda app: [])
    item = next(i for i in build_menu(fake_app()) if i.label == STATS_LABEL)
    assert item.checked is False
    item = next(i for i in build_menu(fake_app(Settings(share_anonymous_stats=True))) if i.label == STATS_LABEL)
    assert item.checked is True


def test_how_to_item_opens_the_site_section(monkeypatch):
    monkeypatch.setattr("diktovka.app_menu._mic_items", lambda app: [])
    app = fake_app()
    items = build_menu(app)
    assert number_actions(items)                 # у пунктов есть номера команд
    next(i for i in items if i.label == "? Как пользоваться").action()
    assert app.opened == ["https://shmudivel1-hue.github.io/skazal/#how"]


def test_report_problem_opens_template_link_with_version_and_os(monkeypatch):
    monkeypatch.setattr("diktovka.feedback_link.os_label", lambda build=None: "win11")
    app = fake_app()
    app.report_problem()
    assert app.opened == [f"https://t.me/skazal_support_bot?start=fb-{VERSION.replace('.', '-')}-win11"]


def test_report_problem_uses_template_from_site_config(monkeypatch):
    monkeypatch.setattr("diktovka.feedback_link.os_label", lambda build=None: "win10")
    app = fake_app()
    app.site_config = SimpleNamespace(current=lambda: SiteConfig(feedback_url="https://t.me/other_bot?start=x-{os}"))
    app.report_problem()
    assert app.opened == ["https://t.me/other_bot?start=x-win10"]


def test_toggle_on_notifies_what_is_sent_and_off_erases_counters():
    app = fake_app()
    app.toggle_anonymous_stats()
    assert app.settings.share_anonymous_stats is True and "reset" not in app.calls
    notice = next(c for c in app.calls if isinstance(c, tuple))
    assert "Ни текста, ни имён" in notice[2]
    app.toggle_anonymous_stats()
    assert app.settings.share_anonymous_stats is False and "reset" in app.calls
