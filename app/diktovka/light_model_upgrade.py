"""Slow PC: the self-benchmark says the main model is too slow and no light model is installed → download the
light one in the background, then switch the running session to it. The main model keeps working meanwhile;
no network → stay on the main model silently (only the log)."""
from __future__ import annotations

import logging
from typing import Callable

from . import model_profiles as mp
from .light_model_fetcher import FetchError, fetch_light_model

log = logging.getLogger("diktovka.light_model_upgrade")

DOWNLOADING_TEXT = "Компьютер медленный — скачиваю лёгкую модель (130 МБ)…"
SWITCHED_TEXT = "Лёгкая модель включена — текст будет появляться быстрее"


def upgrade_if_slow(session, settings, profile, calibration_path: str, user_models_dir: str,
                    notify: Callable[[str, str, str], None], make_recognizer: Callable,
                    fetch: Callable = fetch_light_model) -> str:
    """Returns what happened: main_ok | already_light | downloaded_and_switched | download_failed."""
    if profile.name != mp.MAIN_PROFILE:
        return "already_light"
    main_rtf = mp.load_calibration(calibration_path).get("main_rtf")
    threshold = mp.slow_rtf_threshold(settings)
    installed = mp.find_light([profile.models_dir, user_models_dir], profile.num_threads)
    if not mp.needs_light_download(main_rtf, installed.name if installed else None, threshold):
        return "main_ok"
    log.info("LIGHT_MODEL_DOWNLOAD_START MAIN_RTF=%s THRESHOLD=%s", main_rtf, threshold)
    notify("Сказал", DOWNLOADING_TEXT, "info")
    try:
        fetch(user_models_dir)
    except FetchError as error:
        log.warning("LIGHT_MODEL_STAY_MAIN ERROR=%s", error)
        return "download_failed"
    light = mp.get_profile(mp.LIGHT_PROFILE, user_models_dir, profile.num_threads)
    if not light.is_installed():
        log.warning("LIGHT_MODEL_STAY_MAIN ERROR=files_missing")
        return "download_failed"
    session.recognizer = make_recognizer(light)
    cal = mp.load_calibration(calibration_path)
    cal["profile"] = light.name
    mp.save_calibration(calibration_path, cal)
    log.info("LIGHT_MODEL_SWITCHED PROFILE=%s", light.name)
    notify("Сказал", SWITCHED_TEXT, "info")
    return "downloaded_and_switched"
