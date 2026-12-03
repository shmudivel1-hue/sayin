"""Словарь «слышится → пишется»: базовый слой (data/base_dictionary.json, у всех) + личный файл пользователя.

Личный файл %APPDATA%\\Skazal\\dictionary.json:
  {"version": 1, "rules": [{"heard", "written", "enabled", "source"}], "suggestions": [{"heard", "written", "count"}]}
Предложение от обучалки: 1-й раз → в «Предложенные», 2-й раз то же → правило включается само (source=learned).
Потокобезопасно; изменения файла снаружи подхватываются по mtime.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import paths
from .dictionary_rules import Rule, RuleSet, normalize_heard
from .json_file import read_json, write_json_atomic

log = logging.getLogger("diktovka.dictionary")

AUTO_ENABLE_AFTER = 2


@dataclass
class Suggestion:
    heard: str
    written: str
    count: int = 1


def _rules_from(raw, default_source: str) -> list[Rule]:
    rules = []
    for item in (raw or {}).get("rules", []) if isinstance(raw, dict) else []:
        if isinstance(item, dict) and item.get("heard") and item.get("written"):
            rules.append(Rule(str(item["heard"]).strip(), str(item["written"]).strip(),
                              bool(item.get("enabled", True)), str(item.get("source") or default_source)))
    return rules


def _suggestions_from(raw) -> list[Suggestion]:
    result = []
    for item in (raw or {}).get("suggestions", []) if isinstance(raw, dict) else []:
        if isinstance(item, dict) and item.get("heard") and item.get("written"):
            result.append(Suggestion(str(item["heard"]), str(item["written"]), int(item.get("count") or 1)))
    return result


class Dictionary:
    def __init__(self, base_path: Optional[Path] = None, user_path: Optional[Path] = None):
        self.base_path = Path(base_path or paths.data_file("base_dictionary.json"))
        self.user_path = Path(user_path or paths.user_dictionary_path())
        self._lock = threading.RLock()
        self._user_mtime: Optional[float] = None
        self.base_rules: list[Rule] = _rules_from(read_json(self.base_path, {}), "base")
        self.user_rules: list[Rule] = []
        self.suggestions: list[Suggestion] = []
        self._compiled = RuleSet([])
        self._load_user()

    # ---------- чтение / запись ----------
    def _file_mtime(self) -> Optional[float]:
        try:
            return self.user_path.stat().st_mtime
        except OSError:
            return None

    def _load_user(self) -> None:
        raw = read_json(self.user_path, {})
        self.user_rules = _rules_from(raw, "user")
        self.suggestions = _suggestions_from(raw)
        self._user_mtime = self._file_mtime()
        self._recompile()

    def _recompile(self) -> None:
        self._compiled = RuleSet(self.base_rules + self.user_rules)

    def _save(self) -> None:
        data = {
            "version": 1,
            "rules": [vars(rule) for rule in self.user_rules],
            "suggestions": [vars(s) for s in self.suggestions],
        }
        write_json_atomic(self.user_path, data)
        self._user_mtime = self._file_mtime()
        self._recompile()

    def reload_if_changed(self) -> bool:
        with self._lock:
            if self._file_mtime() != self._user_mtime:
                self._load_user()
                log.info("DICTIONARY_RELOADED=%s RULES=%d", self.user_path, len(self._compiled))
                return True
            return False

    # ---------- применение ----------
    def apply(self, text: str) -> str:
        with self._lock:
            self.reload_if_changed()
            return self._compiled.apply(text)

    # ---------- правка правил ----------
    def _find_user(self, heard: str) -> Optional[Rule]:
        key = normalize_heard(heard)
        return next((r for r in self.user_rules if normalize_heard(r.heard) == key), None)

    def set_rule(self, heard: str, written: str, enabled: bool = True, source: str = "user") -> Rule:
        """Добавить или изменить личное правило (личное перекрывает базовое с тем же «слышится»)."""
        heard, written = " ".join(heard.split()), written.strip()
        if not heard or not written:
            raise ValueError("пустое правило")
        with self._lock:
            rule = self._find_user(heard)
            if rule:
                rule.heard, rule.written, rule.enabled = heard, written, enabled
            else:
                rule = Rule(heard, written, enabled, source)
                self.user_rules.append(rule)
            self._drop_suggestion(heard)
            self._save()
            return rule

    def remove_rule(self, heard: str) -> bool:
        """Удалить личное правило; базовое — выключить личным перекрытием."""
        with self._lock:
            rule = self._find_user(heard)
            if rule:
                self.user_rules.remove(rule)
            base = next((r for r in self.base_rules if normalize_heard(r.heard) == normalize_heard(heard)), None)
            if base:
                self.user_rules.append(Rule(base.heard, base.written, False, "user"))
            if rule or base:
                self._save()
            return bool(rule or base)

    def all_rules(self) -> list[Rule]:
        """Итоговый список для окна: базовые, перекрытые личными, плюс личные."""
        with self._lock:
            merged: dict[str, Rule] = {}
            for rule in self.base_rules + self.user_rules:
                merged[normalize_heard(rule.heard)] = rule
            return list(merged.values())

    # ---------- предложенные ----------
    def _drop_suggestion(self, heard: str) -> None:
        key = normalize_heard(heard)
        self.suggestions = [s for s in self.suggestions if normalize_heard(s.heard) != key]

    def add_suggestion(self, heard: str, written: str) -> str:
        """Исправление от обучалки. Возвращает 'suggested' | 'enabled' | 'known'."""
        heard, written = " ".join(heard.split()), written.strip()
        with self._lock:
            self.reload_if_changed()
            current = self._find_user(heard)
            if current and current.enabled and current.written == written:
                return "known"
            key = normalize_heard(heard)
            match = next((s for s in self.suggestions
                          if normalize_heard(s.heard) == key and s.written == written), None)
            if match:
                match.count += 1
            else:
                match = Suggestion(heard, written, 1)
                self.suggestions.append(match)
            if match.count >= AUTO_ENABLE_AFTER:
                self.set_rule(heard, written, True, "learned")
                log.info("RULE_LEARNED HEARD=%r WRITTEN=%r", heard, written)
                return "enabled"
            self._save()
            log.info("RULE_SUGGESTED HEARD=%r WRITTEN=%r", heard, written)
            return "suggested"

    def accept_suggestion(self, heard: str, written: str) -> None:
        self.set_rule(heard, written, True, "learned")

    def reject_suggestion(self, heard: str) -> None:
        with self._lock:
            self._drop_suggestion(heard)
            self._save()

    # ---------- импорт / экспорт ----------
    def export_to(self, path: Path) -> int:
        with self._lock:
            rules = [vars(r) for r in self.user_rules]
        write_json_atomic(Path(path), {"version": 1, "rules": rules})
        return len(rules)

    def import_from(self, path: Path) -> int:
        """Добавить правила из файла (формат как у личного словаря); одинаковые «слышится» заменяются."""
        imported = _rules_from(read_json(Path(path), {}), "user")
        with self._lock:
            for rule in imported:
                existing = self._find_user(rule.heard)
                if existing:
                    existing.written, existing.enabled = rule.written, rule.enabled
                else:
                    self.user_rules.append(Rule(rule.heard, rule.written, rule.enabled, "user"))
            self._save()
        return len(imported)
