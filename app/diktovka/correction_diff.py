"""Чистый дифф «что вставили» ↔ «что стало в поле»: находит замены 1–3 слов похожими словами.

Пример: вставили «открой клод и проверь», в поле «открой Claude и проверь» → [("клод", "Claude")].
Переписанный текст (мало общего, много правок) — не исправление, вернётся [].
"""
from __future__ import annotations

import difflib
import re

MAX_WORDS = 3
MAX_CORRECTIONS = 3
MIN_KEPT_SHARE = 0.5
MIN_SIMILARITY = 0.3

_TRANSLIT = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t",
     "u", "f", "h", "c", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"],
))
_EDGE_PUNCT = "«»\"'()[]{}.,!?;:…—–-"


def _words(text: str) -> list[str]:
    return text.split()


def _core(word: str) -> str:
    return word.strip(_EDGE_PUNCT)


def _latin(text: str) -> str:
    return "".join(_TRANSLIT.get(ch, ch) for ch in text.lower())


def _sounds_alike(heard: str, written: str) -> bool:
    """Похожи по буквам (с транслитом кириллицы): «клод»~«Claude», «гитхаб»~«GitHub»."""
    a, b = _latin(heard).replace(" ", ""), _latin(written).replace(" ", "")
    a = re.sub(r"[^a-z0-9]", "", a)
    b = re.sub(r"[^a-z0-9]", "", b.replace("c", "k").replace("q", "k")) if b else b
    a = a.replace("c", "k").replace("q", "k")
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= MIN_SIMILARITY


def find_corrections(inserted: str, field_text: str) -> list[tuple[str, str]]:
    """Список (слышится, пишется) — правки пользователя внутри вставленного куска."""
    ins = _words(inserted)
    cur = _words(field_text)
    if len(ins) < 2 or not cur:
        return []
    ins_key = [_core(w).lower() for w in ins]
    cur_key = [_core(w).lower() for w in cur]
    matcher = difflib.SequenceMatcher(None, ins_key, cur_key, autojunk=False)
    blocks = [b for b in matcher.get_matching_blocks() if b.size]
    if not blocks:
        return []
    kept = sum(b.size for b in blocks)
    if kept / len(ins) < MIN_KEPT_SHARE:
        return []
    corrections: list[tuple[str, str]] = []
    for prev, nxt in zip(blocks, blocks[1:]):
        ins_gap = ins[prev.a + prev.size:nxt.a]
        cur_gap = cur[prev.b + prev.size:nxt.b]
        if not ins_gap and not cur_gap:
            continue
        if not ins_gap or not cur_gap or len(ins_gap) > MAX_WORDS or len(cur_gap) > MAX_WORDS:
            return []  # вставка/удаление/большая правка — это не исправление слова
        heard = " ".join(_core(w) for w in ins_gap).strip()
        written = " ".join(_core(w) for w in cur_gap).strip()
        if not heard or not written or heard.lower() == written.lower():
            continue
        if not _sounds_alike(heard, written):
            return []
        corrections.append((heard, written))
    return corrections if len(corrections) <= MAX_CORRECTIONS else []
