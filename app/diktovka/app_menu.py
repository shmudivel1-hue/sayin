"""Меню значка в трее: состояние, микрофон, клавиша, Enter, исправления, анонимная статистика, словарь, обновления,
автозапуск, журнал, «? Как пользоваться», «Сообщить об ошибке / идея», выход.
Собирается заново при каждом открытии (галочки и список микрофонов всегда свежие)."""
from __future__ import annotations

import logging

from . import VERSION
from .tray_menu import SEPARATOR, MenuItem

log = logging.getLogger("diktovka.app_menu")

HOTKEY_LABELS = {
    "right_ctrl": "Правый Ctrl",
    "right_alt": "Правый Alt",
    "caps_lock": "Caps Lock",
    "scroll_lock": "Scroll Lock",
    "pause": "Pause",
}


def build_menu(app) -> list[MenuItem]:
    """app — SkazalApp: settings, status_text(), set_mic(), set_hotkey(), toggle_*(), open_dictionary(), quit()."""
    settings = app.settings
    return [
        MenuItem(f"Сказал {VERSION} — {app.status_text()}", enabled=False),
        SEPARATOR,
        MenuItem("Микрофон", submenu=_mic_items(app)),
        MenuItem("Клавиша", submenu=[
            MenuItem(label, (lambda name=name: app.set_hotkey(name)), checked=settings.hotkey == name)
            for name, label in HOTKEY_LABELS.items()]),
        MenuItem("Enter после вставки", app.toggle_press_enter, checked=settings.press_enter),
        MenuItem("Учиться на моих исправлениях", app.toggle_learning, checked=settings.learn_corrections),
        MenuItem("Помогать улучшать точность (анонимно)", app.toggle_anonymous_stats,
                 checked=settings.share_anonymous_stats),
        MenuItem("Словарь…", app.open_dictionary),
        SEPARATOR,
        MenuItem(app.updates.menu_label(), app.updates.on_menu_click),
        MenuItem("Запускать при входе в Windows", app.toggle_autostart, checked=settings.autostart),
        MenuItem("Открыть журнал", app.open_log),
        MenuItem("? Как пользоваться", app.open_how_to),
        MenuItem("Сообщить об ошибке / идея", app.report_problem),
        SEPARATOR,
        MenuItem("Выход", app.quit),
    ]


def _mic_items(app) -> list[MenuItem]:
    current = app.settings.mic_device
    items = [MenuItem("Системный по умолчанию", lambda: app.set_mic(None), checked=current is None)]
    try:
        from .audio_capture import list_input_devices
        names = [name for _, name in list_input_devices()]
    except Exception:
        log.exception("MIC_LIST_FAILED")
        names = []
    for name in names:
        items.append(MenuItem(name, (lambda n=name: app.set_mic(n)), checked=current == name))
    return items
