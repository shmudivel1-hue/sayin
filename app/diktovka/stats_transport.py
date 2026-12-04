"""Один POST со статистикой и разбор ответа на три исхода.

SENT — 204, записано. STOP_TODAY — 400/413/429: в этот день не повторять. RETRY_LATER — нет сети, таймаут,
5xx и всё прочее: попробовать в следующий раз. Ответ не читаем, ничего кроме кода не нужно.
"""
from __future__ import annotations

import http.client
import logging
import urllib.error
import urllib.request

from . import VERSION
from .stats_payload import encode_body

log = logging.getLogger("diktovka.stats_transport")

SENT = "sent"
STOP_TODAY = "stop_today"
RETRY_LATER = "retry_later"
POST_TIMEOUT_SEC = 10.0
_STOP_CODES = {400, 413, 429}


def post_stats(url: str, payload: dict, timeout: float = POST_TIMEOUT_SEC) -> str:
    request = urllib.request.Request(
        url, data=encode_body(payload), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": f"Skazal/{VERSION}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            code = response.status
    except urllib.error.HTTPError as error:
        code = error.code
    except (OSError, ValueError, http.client.HTTPException) as error:
        log.info("STATS_POST=no_connection ERROR=%s", type(error).__name__)
        return RETRY_LATER
    outcome = SENT if code == 204 else STOP_TODAY if code in _STOP_CODES else RETRY_LATER
    log.info("STATS_POST CODE=%d OUTCOME=%s", code, outcome)
    return outcome
