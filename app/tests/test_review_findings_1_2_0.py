"""По одному тесту на каждую находку проверки 1.2.0 (12-check-1). Имя теста = номер находки."""
import http.client
import json
import socket
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from diktovka import site_config, stats_transport
from diktovka.feedback_link import build_feedback_url
from diktovka.site_config import SiteConfig
from diktovka.site_config_service import SiteConfigService, wait_after_attempt
from diktovka.stats_payload import build_payload
from diktovka.stats_reporter import CHECK_EVERY_SEC, RETRY_AFTER_FAILURE_SEC, wait_after_check

REPO = Path(__file__).resolve().parent.parent


class GarbageServer:
    """Отвечает не по HTTP: «NOTHTTP garbage»."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}/x"
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            conn.recv(4096)
            conn.sendall(b"NOTHTTP garbage\r\n\r\n")
            conn.close()

    def close(self):
        self.sock.close()


def test_finding_1_failed_refresh_is_retried_soon_not_in_24_hours():
    assert wait_after_attempt(True, 0) == 24 * 3600
    assert [wait_after_attempt(False, n) for n in (1, 2, 3, 4, 9)] == [60, 300, 900, 3600, 3600]
    assert wait_after_attempt(False, 1, every_sec=0.05) == 0.05            # не длиннее обычного периода


def test_finding_1_service_calls_refresh_again_after_a_failure(tmp_path):
    answers = [(SiteConfig(), False), (SiteConfig(stats_url="https://ok.example/in", stats_enabled=True), True)]
    calls, done = [], threading.Event()

    def refresh(url, path):
        calls.append(url)
        result = answers[min(len(calls), 2) - 1]
        if result[1]:
            done.set()
        return result

    import diktovka.site_config_service as module
    original = module.wait_after_attempt
    module.wait_after_attempt = lambda ok, n, every: 0.02 if not ok else 3600
    try:
        service = SiteConfigService("https://x.invalid/c", tmp_path / "c.json", refresh=refresh, first_delay_sec=0.01)
        service.start()
        assert done.wait(3)
        service.stop()
    finally:
        module.wait_after_attempt = original
    assert len(calls) == 2 and service.current().stats_url == "https://ok.example/in"


def test_finding_1_refresh_with_status_reports_failure_without_network(tmp_path):
    config, ok = site_config.refresh_with_status("http://127.0.0.1:9/c.json", tmp_path / "c.json", timeout=1)
    assert ok is False and config == SiteConfig()


def test_finding_2_garbage_http_answer_is_retry_later_for_stats():
    server = GarbageServer()
    try:
        assert stats_transport.post_stats(server.url, build_payload("1.2.0", "win11", 5, 1), timeout=3) \
            == stats_transport.RETRY_LATER
    finally:
        server.close()


def test_finding_2_garbage_http_answer_is_none_for_site_config():
    server = GarbageServer()
    try:
        assert site_config.fetch(server.url, timeout=3) is None
    finally:
        server.close()


def test_finding_2_http_exception_classes_are_caught(monkeypatch):
    def broken(*args, **kwargs):
        raise http.client.IncompleteRead(b"abc")
    monkeypatch.setattr("urllib.request.urlopen", broken)
    assert stats_transport.post_stats("https://x.example/in", build_payload("1.2.0", "win11", 5, 1)) \
        == stats_transport.RETRY_LATER
    assert site_config.fetch("https://x.example/c.json") is None


def test_finding_3_site_app_config_in_repo_is_usable_and_ready_to_publish():
    # Наш репо: site/app-config.json; публичный репо: исходники в app/, конфиг в корне (../app-config.json).
    found = [p for p in (REPO / "site" / "app-config.json", REPO.parent / "app-config.json") if p.is_file()]
    if not found:
        pytest.skip("app-config.json нет ни в site/, ни уровнем выше")
    raw = json.loads(found[0].read_text(encoding="utf-8"))
    config = site_config.parse_config(raw)
    assert config is not None and config.stats_enabled is True and config.stats_url.startswith("https://")
    assert "{version}" in config.feedback_url and "{os}" in config.feedback_url


def test_finding_4_bad_site_template_keeps_the_os_in_the_fallback_link():
    for bad in ("https://t.me/b?start=fb-{version}-{os}-ж", "https://t.me/b?start=fb {version} {os}",
                "https://t.me/b?start=" + "z" * 70 + "{os}"):
        assert build_feedback_url(bad, "1.2.0", "win11").endswith("start=fb-1-2-0-win11"), bad


def test_finding_5_unreachable_receiver_is_tried_at_most_four_times_a_day():
    assert wait_after_check(stats_transport.RETRY_LATER) == RETRY_AFTER_FAILURE_SEC
    assert 24 * 3600 // RETRY_AFTER_FAILURE_SEC <= 4
    for outcome in ("sent", "stop_today", "nothing", "off", "done_today", "no_address"):
        assert wait_after_check(outcome) == CHECK_EVERY_SEC


@pytest.mark.skipif(sys.platform != "win32", reason="настоящее меню Windows (HMENU) есть только на Windows")
def test_finding_6_real_windows_menu_has_the_new_items_in_order(monkeypatch):
    """Настоящее меню Windows строится тем же кодом, что и значок в трее, и читается обратно — без окон и без экрана."""
    import ctypes
    from ctypes import wintypes
    from diktovka import tray as tray_module
    from diktovka.app_menu import build_menu
    from diktovka.settings import Settings
    from tests.test_app_menu_items import fake_app
    monkeypatch.setattr("diktovka.app_menu._mic_items", lambda app: [])
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.GetMenuItemCount.argtypes = [wintypes.HMENU]
    user32.GetMenuStringW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT]
    user32.GetMenuState.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    menu = user32.CreatePopupMenu()
    fake_tray = SimpleNamespace()
    fake_tray._build = lambda m, items, counter: tray_module.Tray._build(fake_tray, m, items, counter)
    fake_tray._build(menu, build_menu(fake_app(Settings(share_anonymous_stats=True))), [1])
    labels, checked = [], {}
    for index in range(user32.GetMenuItemCount(menu)):
        buffer = ctypes.create_unicode_buffer(256)
        user32.GetMenuStringW(menu, index, buffer, 256, 0x400)                          # MF_BYPOSITION
        labels.append(buffer.value)
        checked[buffer.value] = bool(user32.GetMenuState(menu, index, 0x400) & 0x8)     # MF_CHECKED
    user32.DestroyMenu(menu)
    assert labels.index("? Как пользоваться") == labels.index("Открыть журнал") + 1
    assert labels.index("Сообщить об ошибке / идея") == labels.index("? Как пользоваться") + 1
    assert checked["Помогать улучшать точность (анонимно)"] is True
