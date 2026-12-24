"""Keyword chip list model for the GUI (no Qt, so it is unit-testable)."""

from __future__ import annotations

from .search import parse_keywords


class KeywordList:
    """Ordered keywords without duplicates (exact match, order of first insert)."""

    def __init__(self) -> None:
        self._items: list[str] = []

    def add_text(self, raw: str) -> list[str]:
        """Parse raw text (commas/spaces, "quoted phrases") and add; return the new ones."""
        added = []
        for kw in parse_keywords(raw):
            kw = kw.strip()
            if kw and kw not in self._items:
                self._items.append(kw)
                added.append(kw)
        return added

    def remove(self, keyword: str) -> None:
        if keyword in self._items:
            self._items.remove(keyword)

    def clear(self) -> None:
        self._items.clear()

    @property
    def items(self) -> list[str]:
        return list(self._items)

    def __len__(self) -> int:
        return len(self._items)
