"""Модель меню трея (чистая): пункты, галочки, подменю, разделители; раздача номеров команд."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class MenuItem:
    label: str
    action: Optional[Callable[[], None]] = None
    checked: bool = False
    enabled: bool = True
    submenu: list["MenuItem"] = field(default_factory=list)

    @property
    def is_separator(self) -> bool:
        return self.label == "-"


SEPARATOR = MenuItem("-")


def number_actions(items: list[MenuItem], start: int = 1) -> dict[int, Callable[[], None]]:
    """Номер команды → действие (обход в глубину, в том же порядке, что и построение меню)."""
    actions: dict[int, Callable[[], None]] = {}
    counter = [start]

    def walk(level: list[MenuItem]) -> None:
        for item in level:
            if item.is_separator:
                continue
            if item.submenu:
                walk(item.submenu)
                continue
            if item.action:
                actions[counter[0]] = item.action
            counter[0] += 1

    walk(items)
    return actions
