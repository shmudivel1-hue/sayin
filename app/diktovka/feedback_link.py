"""Ссылка «Сообщить об ошибке / идея»: шаблон из настроек сайта + версия и ОС программы.

Итог после «start=» — только [A-Za-z0-9_-] и не длиннее 64 знаков (правило Telegram для deep link);
иначе запасной вариант fb-<версия>-<ОС> (шаблон из кода). Пример: …?start=fb-1-2-0-win11.
"""
from __future__ import annotations

import re
import sys
from typing import Optional

from .site_config import DEFAULT_FEEDBACK_URL

MAX_PAYLOAD_LENGTH = 64
WINDOWS_11_FIRST_BUILD = 22000
_PAYLOAD_IN_URL = re.compile(r"start=([^&#]*)")
_VALID_PAYLOAD = re.compile(r"[A-Za-z0-9_-]+")


def os_label(build: Optional[int] = None) -> str:
    """«win11» (сборка Windows ≥ 22000) или «win10». Не Windows (тесты на другой системе) — «other»."""
    if build is None:
        if sys.platform != "win32":
            return "other"
        build = sys.getwindowsversion().build
    return "win11" if build >= WINDOWS_11_FIRST_BUILD else "win10"


def version_with_dashes(version: str) -> str:
    """«1.2.0» → «1-2-0»."""
    return version.replace(".", "-")


def build_feedback_url(template: str, version: str, os_name: str) -> str:
    template = template if _PAYLOAD_IN_URL.search(template or "") else DEFAULT_FEEDBACK_URL
    dashed = version_with_dashes(version)
    payload_template = _PAYLOAD_IN_URL.search(template).group(1)
    payload = payload_template.replace("{version}", dashed).replace("{os}", os_name)
    if len(payload) > MAX_PAYLOAD_LENGTH or not _VALID_PAYLOAD.fullmatch(payload):
        payload = _fallback_payload(dashed, os_name)
    return _PAYLOAD_IN_URL.sub(lambda _: f"start={payload}", template, count=1)


def _fallback_payload(dashed_version: str, os_name: str) -> str:
    """Шаблон из кода (fb-{version}-{os}), но только из безопасных знаков; нет ОС или версии — без неё."""
    parts = ["fb"] + [clean for clean in (_only_safe_chars(dashed_version), _only_safe_chars(os_name)) if clean]
    return "-".join(parts)[:MAX_PAYLOAD_LENGTH]


def _only_safe_chars(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", text or "")
