import json

from diktovka import paths, site_config
from diktovka.site_config import DEFAULT_FEEDBACK_URL, SiteConfig
from diktovka.site_config_service import SiteConfigService

GOOD = {"schema": 1, "feedback_url": "https://t.me/some_bot?start=fb-{version}-{os}",
        "stats_url": "https://stats.example.org/in", "stats_enabled": True}


def test_defaults_have_no_stats_address():
    config = SiteConfig()
    assert config.feedback_url == DEFAULT_FEEDBACK_URL and config.stats_url == "" and config.stats_enabled is False


def test_parse_good_config():
    config = site_config.parse_config(GOOD)
    assert config == SiteConfig(GOOD["feedback_url"], GOOD["stats_url"], True)


def test_schema_other_than_1_is_rejected():
    assert site_config.parse_config({**GOOD, "schema": 2}) is None
    assert site_config.parse_config({**GOOD, "schema": True}) is None
    assert site_config.parse_config({"feedback_url": "x"}) is None
    assert site_config.parse_config(["not", "a", "dict"]) is None


def test_bad_fields_fall_back_one_by_one():
    config = site_config.parse_config({"schema": 1, "feedback_url": "file:///etc/passwd", "stats_url": "http://evil.example/x",
                                       "stats_enabled": "yes"})
    assert config == SiteConfig(DEFAULT_FEEDBACK_URL, "", False)   # http не на этом компьютере — отказ


def test_local_http_stats_address_is_allowed_for_tests():
    config = site_config.parse_config({"schema": 1, "stats_url": "http://127.0.0.1:5000/s", "stats_enabled": True})
    assert config.stats_url == "http://127.0.0.1:5000/s"


def test_cache_roundtrip_and_broken_cache(tmp_path):
    path = tmp_path / "app-config.json"
    assert site_config.load_cached(path) == SiteConfig()              # нет файла
    path.write_text(json.dumps(GOOD), encoding="utf-8")
    assert site_config.load_cached(path).stats_enabled is True
    path.write_text("{broken", encoding="utf-8")
    assert site_config.load_cached(path) == SiteConfig()              # битый кэш
    path.write_text(json.dumps({**GOOD, "schema": 7}), encoding="utf-8")
    assert site_config.load_cached(path) == SiteConfig()              # чужая schema


def test_refresh_saves_good_answer(tmp_path, monkeypatch):
    path = tmp_path / "app-config.json"
    monkeypatch.setattr(site_config, "fetch", lambda url, timeout: GOOD)
    config = site_config.refresh("https://x.invalid/c.json", path)
    assert config.stats_enabled and json.loads(path.read_text(encoding="utf-8")) == GOOD


def test_refresh_without_network_keeps_last_cache(tmp_path, monkeypatch):
    path = tmp_path / "app-config.json"
    path.write_text(json.dumps(GOOD), encoding="utf-8")
    monkeypatch.setattr(site_config, "fetch", lambda url, timeout: None)      # нет сети / не JSON
    assert site_config.refresh("https://x.invalid/c.json", path).stats_url == GOOD["stats_url"]


def test_refresh_with_bad_answer_does_not_overwrite_cache(tmp_path, monkeypatch):
    path = tmp_path / "app-config.json"
    path.write_text(json.dumps(GOOD), encoding="utf-8")
    monkeypatch.setattr(site_config, "fetch", lambda url, timeout: {"schema": 3, "stats_url": "https://other.example/"})
    assert site_config.refresh("https://x.invalid/c.json", path).stats_url == GOOD["stats_url"]
    assert json.loads(path.read_text(encoding="utf-8")) == GOOD


def test_refresh_without_cache_and_network_gives_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(site_config, "fetch", lambda url, timeout: None)
    assert site_config.refresh("https://x.invalid/c.json", tmp_path / "none.json") == SiteConfig()


def test_fetch_failure_returns_none():
    assert site_config.fetch("http://127.0.0.1:9/app-config.json", timeout=1) is None   # порт закрыт


def test_cache_lives_in_app_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DIKTOVKA_DATA_DIR", str(tmp_path))
    assert site_config.cache_path() == paths.app_data_dir() / "app-config.json"


def test_service_starts_from_cache_then_refreshes_in_background(tmp_path):
    path = tmp_path / "app-config.json"
    path.write_text(json.dumps(GOOD), encoding="utf-8")
    fresh = SiteConfig(stats_url="https://fresh.example/in", stats_enabled=False)
    calls = []
    service = SiteConfigService("https://x.invalid/c.json", path, refresh=lambda url, p: calls.append(url) or (fresh, True),
                                first_delay_sec=0.05, every_sec=3600)
    assert service.current().stats_url == GOOD["stats_url"]          # сразу кэш, без сети
    service.start()
    import time
    deadline = time.time() + 2
    while service.current() is not fresh and time.time() < deadline:
        time.sleep(0.02)
    service.stop()
    assert service.current() is fresh and calls == ["https://x.invalid/c.json"]
