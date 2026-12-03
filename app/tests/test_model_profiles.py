import json
import os

from diktovka import model_profiles as mp


def install(tmp_path, name):
    prof = mp.CATALOGUE[name]
    d = tmp_path / prof.subdir
    d.mkdir(parents=True, exist_ok=True)
    for f in prof.files.values():
        (d / f).write_text("x")


def test_auto_threads():
    assert mp.auto_threads(1) == 1
    assert mp.auto_threads(2) == 1
    assert mp.auto_threads(8) == 4
    assert mp.auto_threads(32) == mp.MAX_AUTO_THREADS


def test_decide_profile_name():
    assert mp.decide_profile_name(0.08, mp.LIGHT_PROFILE) == mp.MAIN_PROFILE
    assert mp.decide_profile_name(mp.SLOW_RTF + 0.1, mp.LIGHT_PROFILE) == mp.LIGHT_PROFILE
    assert mp.decide_profile_name(mp.SLOW_RTF + 0.1, None) == mp.MAIN_PROFILE
    assert mp.decide_profile_name(None, mp.LIGHT_PROFILE) == mp.MAIN_PROFILE


def test_find_models_dir_env(tmp_path, monkeypatch):
    install(tmp_path, mp.MAIN_PROFILE)
    monkeypatch.setenv("DIKTOVKA_MODELS_DIR", str(tmp_path))
    assert mp.find_models_dir() == str(tmp_path)


def test_choose_profile_benchmarks_once_and_caches(tmp_path):
    install(tmp_path, mp.MAIN_PROFILE)
    install(tmp_path, mp.LIGHT_PROFILE)
    cal = tmp_path / "cal" / "asr_calibration.json"
    calls = []

    def slow(profile):
        calls.append(profile.name)
        return 0.5

    p = mp.choose_profile({"threads": 1}, models_dir=str(tmp_path), calibration_path=str(cal), measure=slow, app_version="1")
    assert p.name == mp.LIGHT_PROFILE and p.num_threads == 1
    p2 = mp.choose_profile({"threads": 1}, models_dir=str(tmp_path), calibration_path=str(cal), measure=slow, app_version="1")
    assert p2.name == mp.LIGHT_PROFILE and calls == [mp.MAIN_PROFILE]
    saved = json.loads(cal.read_text())
    assert saved["main_rtf"] == 0.5 and saved["profile"] == mp.LIGHT_PROFILE
    # new app version -> re-measure
    mp.choose_profile({"threads": 1}, models_dir=str(tmp_path), calibration_path=str(cal), measure=lambda p: 0.05, app_version="2")
    assert json.loads(cal.read_text())["profile"] == mp.MAIN_PROFILE


def test_choose_profile_fast_cpu_or_missing_light_keeps_main(tmp_path):
    install(tmp_path, mp.MAIN_PROFILE)
    p = mp.choose_profile(None, models_dir=str(tmp_path), measure=lambda p: 0.9)
    assert p.name == mp.MAIN_PROFILE and p.is_installed()


def test_explicit_profile_and_failed_benchmark(tmp_path):
    install(tmp_path, mp.MAIN_PROFILE)
    install(tmp_path, mp.LIGHT_PROFILE)
    p = mp.choose_profile({"model_profile": mp.LIGHT_PROFILE, "threads": 2}, models_dir=str(tmp_path))
    assert p.name == mp.LIGHT_PROFILE and p.num_threads == 2

    def broken(profile):
        raise RuntimeError("no dll")

    assert mp.choose_profile({}, models_dir=str(tmp_path), measure=broken).name == mp.MAIN_PROFILE


def test_settings_object_attributes(tmp_path):
    install(tmp_path, mp.MAIN_PROFILE)

    class S:
        model_profile = "auto"
        threads = 3

    p = mp.choose_profile(S(), models_dir=str(tmp_path), measure=lambda p: 0.1)
    assert p.num_threads == 3
    assert os.path.basename(p.path("encoder")) == "encoder.int8.onnx"


def test_tiny_model_used_when_only_it_is_installed(tmp_path):
    install(tmp_path, mp.MAIN_PROFILE)
    install(tmp_path, mp.TINY_PROFILE)
    p = mp.choose_profile({}, models_dir=str(tmp_path), measure=lambda p: 0.5)
    assert p.name == mp.TINY_PROFILE
