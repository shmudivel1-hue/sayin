"""Чистая логика замен «слышится → пишется»: без учёта регистра, по границам слов, длинные фразы раньше."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Rule:
    heard: str
    written: str
    enabled: bool = True
    source: str = "user"    # base | user | learned


def normalize_heard(text: str) -> str:
    return " ".join((text or "").split()).lower()


def _pattern_for(heard: str) -> str:
    words = [re.escape(word) for word in heard.split()]
    return r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)"


def _match_case(original: str, written: str) -> str:
    """Начало фразы с заглавной («Клод сказал») → «Claude сказал»; написанное с заглавной не трогаем."""
    if original[:1].isupper() and written[:1].islower():
        return written[:1].upper() + written[1:]
    return written


class RuleSet:
    """Скомпилированный набор правил. Поздний слой побеждает ранний при одинаковом «слышится»."""

    def __init__(self, rules: list[Rule]):
        merged: dict[str, Rule] = {}
        for rule in rules:
            key = normalize_heard(rule.heard)
            if key:
                merged[key] = rule
        active = {key: rule.written for key, rule in merged.items() if rule.enabled and rule.written.strip()}
        self._targets = active
        ordered = sorted(active, key=lambda key: (-len(key.split()), -len(key)))
        self._regex = (re.compile("|".join(f"({_pattern_for(key)})" for key in ordered), re.IGNORECASE)
                       if ordered else None)
        self._ordered = ordered

    def apply(self, text: str) -> str:
        if not self._regex or not text:
            return text

        def replace(match: re.Match) -> str:
            index = match.lastindex - 1
            return _match_case(match.group(0), self._targets[self._ordered[index]])

        return self._regex.sub(replace, text)

    def __len__(self) -> int:
        return len(self._targets)
