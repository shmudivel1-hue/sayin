"""Разбор release-notes.txt (тело релиза GitHub).

Формат:
    Сказал X.Y.Z
    SHA256: <64 hex>
    Size: <байты>
    Что нового:
    - …
    What's new:
    - …
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SERVICE_LINE = re.compile(r"^\s*(SHA256|Size)\s*:.*$")
RU_HEADER = re.compile(r"^\s*Что нового\s*:?\s*$")
EN_HEADER = re.compile(r"^\s*What'?s new\s*:?\s*$", re.IGNORECASE)


@dataclass
class ReleaseNotes:
    sha256: str = ""
    size: int = 0
    whats_new: str = ""
    whats_new_en: str = ""
    display_text: str = ""

    @property
    def first_change(self) -> str:
        """Первая строка «Что нового» без маркера списка — для уведомления."""
        for line in (self.whats_new or self.whats_new_en).splitlines():
            line = line.strip().lstrip("-•* ").strip()
            if line:
                return line
        return ""


def _section(lines: list[str], header: re.Pattern, stop: re.Pattern) -> str:
    out, inside = [], False
    for line in lines:
        if header.match(line):
            inside = True
            continue
        if inside and stop.match(line):
            break
        if inside:
            out.append(line)
    return "\n".join(out).strip()


def parse_release_notes(body: str) -> ReleaseNotes:
    """Тело релиза → SHA256 (нижний регистр), Size (байты), «Что нового» (ru), «What's new» (en)
    и текст для окна «Обновление» (тело без служебных строк SHA256/Size). Чего нет — пусто/0."""
    text = (body or "").replace("\r\n", "\n")
    lines = text.split("\n")
    sha = re.search(r"^\s*SHA256\s*:\s*([0-9a-fA-F]{64})\s*$", text, re.MULTILINE)
    size = re.search(r"^\s*Size\s*:\s*(\d+)\s*$", text, re.MULTILINE)
    display = "\n".join(line for line in lines if not SERVICE_LINE.match(line)).strip()
    return ReleaseNotes(
        sha256=sha.group(1).lower() if sha else "",
        size=int(size.group(1)) if size else 0,
        whats_new=_section(lines, RU_HEADER, EN_HEADER),
        whats_new_en=_section(lines, EN_HEADER, RU_HEADER),
        display_text=display,
    )
