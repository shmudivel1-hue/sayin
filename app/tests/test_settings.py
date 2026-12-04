import json

from diktovka import settings as st


def test_defaults_when_missing(tmp_path):
    s = st.load(tmp_path / "none.json")
    assert s.hotkey == "right_ctrl" and s.press_enter is False and s.autostart is True


def test_roundtrip_keeps_unknown_keys(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"press_enter": True, "model_choice": {"threads": 2}}), encoding="utf-8")
    s = st.load(path)
    assert s.press_enter is True and s.extra == {"model_choice": {"threads": 2}}
    s.hotkey = "caps_lock"
    st.save(s, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["hotkey"] == "caps_lock" and data["model_choice"] == {"threads": 2}
    assert not list(tmp_path.glob("*.tmp"))


def test_bad_types_and_hotkey_fall_back(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"threads": "four", "hotkey": "left_shift", "mic_device": "USB"}),
                    encoding="utf-8")
    s = st.load(path)
    assert s.threads == 0 and s.hotkey == "right_ctrl" and s.mic_device == "USB"


def test_broken_file_gives_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{oops", encoding="utf-8")
    assert st.load(path) == st.Settings()


def test_broken_settings_reset_with_warning_and_backup(tmp_path, caplog):
    import logging
    from diktovka import settings as settings_store
    path = tmp_path / "settings.json"
    path.write_text("{broken", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        loaded = settings_store.load(path)
    assert loaded.press_enter is False
    assert (tmp_path / "settings.json.broken").read_text(encoding="utf-8") == "{broken"
    assert "SETTINGS_BROKEN" in caplog.text


def test_anonymous_stats_is_off_by_default_and_saved(tmp_path):
    path = tmp_path / "settings.json"
    s = st.load(path)
    assert s.share_anonymous_stats is False
    s.share_anonymous_stats = True
    st.save(s, path)
    assert st.load(path).share_anonymous_stats is True
