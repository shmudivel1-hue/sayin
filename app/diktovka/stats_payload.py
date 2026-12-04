"""Тело анонимной статистики: РОВНО четыре ключа, целые 0..1 000 000, версия ≤ 20 знаков, ОС ≤ 40, тело ≤ 1 КБ."""
from __future__ import annotations

import json

MAX_COUNT = 1_000_000
MAX_VERSION_LENGTH = 20
MAX_OS_LENGTH = 40
MAX_BODY_BYTES = 1024


def clamp_count(value: int) -> int:
    return max(0, min(MAX_COUNT, int(value)))


def build_payload(version: str, os_name: str, words_inserted: int, words_corrected: int) -> dict:
    return {
        "version": version[:MAX_VERSION_LENGTH],
        "os": os_name[:MAX_OS_LENGTH],
        "words_inserted": clamp_count(words_inserted),
        "words_corrected": clamp_count(words_corrected),
    }


def encode_body(payload: dict) -> bytes:
    body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    if len(body) > MAX_BODY_BYTES:
        raise ValueError("stats body too large")
    return body
