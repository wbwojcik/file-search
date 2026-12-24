"""Folder walk, keyword matching and snippet building."""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, NamedTuple

from .archives import (
    ArchiveAbort,
    ArchiveLimits,
    Budget,
    StopSearch,
    iter_members,
)
from .extractors import SkipFile, Unit, extract, is_streamed
from .filetypes import ALL_TYPES, archive_kind, category_for_name, type_label

SNIPPET_MAX = 300  # the table shows this much of the matching line
TEXT_MAX = 5000  # full text kept per result (detail pane and exports)
ARCHIVE_SEP = " \u203a "  # "›" between an archive and the member inside it
_WS = str.maketrans("\n\r\t", "   ")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass
class SearchOptions:
    case_sensitive: bool = False
    whole_word: bool = False
    regex: bool = False
    all_keywords: bool = False  # a file qualifies only if every keyword occurs in it
    include_hidden: bool = False
    max_size_mb: float = 50  # per file (not text/CSV on disk), and per archive member
    max_results: int = 100_000
    types: frozenset[str] | None = None  # file categories to search; None = all
    archive_limits: ArchiveLimits = field(default_factory=ArchiveLimits)


class Result(NamedTuple):
    """One hit location. `path` is what the File column, exports and CLI show: it starts at the
    searched folder's name, never at the full path (`/reports/sub/a.csv`; for a member of an
    archive `/reports/backup.zip › inner/file.xlsx`). `file_path` is the real file on disk (the
    archive itself for a member), used for Open / Open folder."""

    path: str
    location: str
    snippet: str  # shortened line around the first match (table)
    keywords: tuple[str, ...]  # every keyword found here, in chip order
    text: str = ""  # full unit text, capped at TEXT_MAX (detail pane, CSV, MD)
    ftype: str = ""  # short text for the Type column
    category: str = "other"  # key from filetypes.CATEGORIES
    file_path: str = ""  # real absolute file on disk; "" means `path` itself

    @property
    def disk_path(self) -> str:
        return self.file_path or self.path


@dataclass
class SearchStats:
    files_scanned: int = 0
    hits: int = 0
    too_large: int = 0
    filtered_out: int = 0  # files left out because their type is unchecked
    skipped: list[tuple[str, str]] = field(default_factory=list)
    truncated: bool = False  # stopped because max_results was reached


def parse_keywords(raw: str) -> list[str]:
    """Split on commas/whitespace; "double quotes" keep a phrase together."""
    found = re.findall(r'"([^"]*)"|([^\s,]+)', raw)
    return [a or b for a, b in found if (a or b).strip()]


def compile_keywords(keywords: list[str], opts: SearchOptions) -> list[tuple[str, re.Pattern]]:
    flags = 0 if opts.case_sensitive else re.IGNORECASE
    out = []
    for kw in keywords:
        body = kw if opts.regex else re.escape(kw)
        if opts.whole_word:
            body = rf"(?<!\w)(?:{body})(?!\w)"
        try:
            out.append((kw, re.compile(body, flags)))
        except re.error as exc:
            raise ValueError(f"invalid pattern {kw!r}: {exc}") from exc
    return out


def _window(text: str, start: int, end: int, limit: int) -> str:
    """Cut text to about `limit` chars centred on the match."""
    if len(text) <= limit:
        return text
    mid = (start + end) // 2
    lo = max(0, min(mid - limit // 2, len(text) - limit))
    hi = lo + limit
    return ("..." if lo else "") + text[lo:hi] + ("..." if hi < len(text) else "")


def _sentence(text: str, start: int, end: int) -> tuple[str, int, int]:
    """Sentence containing the match start, with match offsets inside it."""
    lo = 0
    for boundary in SENTENCE_END.finditer(text):
        if boundary.end() > start:
            hi = boundary.start()
            return text[lo:hi], start - lo, min(end, hi) - lo
        lo = boundary.end()
    return text[lo:], start - lo, end - lo


def build_snippet(text: str, start: int, end: int) -> str:
    # one-for-one replacement keeps the match offsets valid
    text = text.translate(_WS)
    if len(text) > SNIPPET_MAX:
        text, start, end = _sentence(text, start, end)
    return _window(text, start, end, SNIPPET_MAX)


def cap_text(text: str, start: int = 0, end: int = 0) -> str:
    """Full unit text, at most TEXT_MAX chars; a longer one is a window holding the match
    (at `start`..`end`), with an ellipsis on each cut side."""
    if len(text) <= TEXT_MAX:
        return text
    width = TEXT_MAX - 2  # room for both ellipses
    mid = (start + end) // 2
    lo = max(0, min(mid - width // 2, start, len(text) - width))
    hi = lo + width
    if lo == 0:  # no ellipsis in front: use its room (the result is always TEXT_MAX long)
        hi += 1
    elif hi >= len(text):
        lo -= 1
    return ("\u2026" if lo else "") + text[lo:hi] + ("\u2026" if hi < len(text) else "")


def iter_files(root: Path, opts: SearchOptions) -> Iterator[Path]:
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        if not opts.include_hidden:
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        dirnames.sort()
        for name in sorted(filenames):
            if not opts.include_hidden and name.startswith("."):
                continue
            path = Path(dirpath) / name
            if path.is_symlink():
                continue
            yield path


def _hit(unit: Unit, patterns: list[tuple[str, re.Pattern]]) -> tuple | None:
    """(keywords in chip order, snippet, location, capped text) if any keyword occurs in the unit."""
    found: list[tuple[str, re.Match]] = []
    for kw, pat in patterns:
        m = pat.search(unit.text)
        if m:
            found.append((kw, m))
    if not found:
        return None
    first = min((m for _, m in found), key=lambda m: m.start())
    location = unit.location
    names = {kw for kw, _ in found}
    matched = [pat for kw, pat in patterns if kw in names]
    cell = next(
        (coord for coord, value in unit.cells or () if any(p.search(value) for p in matched)),
        None,
    )
    if cell:
        location += f", cell {cell}"
    snippet = build_snippet(unit.text, first.start(), first.end())
    text = cap_text(unit.text, first.start(), first.end())
    return tuple(kw for kw, _ in found), snippet, location, text


class _Scanner:
    """One search run: walks files, opens archives, yields merged results."""

    def __init__(self, patterns, opts: SearchOptions, stop, stats: SearchStats, root: Path) -> None:
        self.patterns, self.opts, self.stop, self.stats = patterns, opts, stop, stats
        self.root = root
        self.root_name = root.resolve().name  # "" for a filesystem root
        self.types = ALL_TYPES if opts.types is None else frozenset(opts.types)
        self.max_bytes = int(opts.max_size_mb * 1024 * 1024)
        self.budget: Budget | None = None

    def _check_stop(self) -> None:
        if self.stop is not None and self.stop.is_set():
            raise StopSearch

    def _skip(self, shown: str, reason: str) -> None:
        self.stats.skipped.append((shown, f"skipped: {reason}"))

    def display_path(self, path: Path) -> str:
        """`/<root folder name>/<path below root>`, forward slashes, never the full root path."""
        parts = [self.root_name] if self.root_name else []
        parts.extend(path.relative_to(self.root).parts)
        return "/" + "/".join(parts)

    def top_file(self, path: Path) -> Iterator[Result]:
        shown = self.display_path(path)
        disk = str(path)
        category = category_for_name(path.name)
        if category not in self.types:
            self.stats.filtered_out += 1
            return
        try:
            size = path.stat().st_size
        except OSError as exc:
            self._skip(shown, exc.strerror or str(exc))
            return
        if category == "archive":
            yield from self._archive_file(path, shown, disk)
            return
        # Text and CSV files on disk are read line by line, so the size limit (which protects
        # memory) does not apply to them; it still does for archive members (held in memory).
        if size > self.max_bytes and not is_streamed(path.name):
            self.stats.too_large += 1
            self._skip(shown, f"larger than {self.opts.max_size_mb:g} MB")
            return
        yield from self._leaf(path, shown, path.name, category, "", disk)

    def _archive_file(self, path: Path, shown: str, disk: str) -> Iterator[Result]:
        self.budget = Budget(self.opts.archive_limits, self.stop)
        try:
            with path.open("rb") as fh:
                yield from self._archive(fh, shown, path.name, 1, disk)
        except OSError as exc:
            self._skip(shown, exc.strerror or str(exc))

    def _archive(
        self, fh: BinaryIO, shown: str, name: str, level: int, disk: str
    ) -> Iterator[Result]:
        label = (archive_kind(name) or ("", ""))[1]
        assert self.budget is not None

        def wanted(member: str) -> bool:
            category = category_for_name(member)
            if category not in self.types:
                self.stats.filtered_out += 1
                return False
            if category == "archive" and level >= self.opts.archive_limits.max_depth:
                self._skip(shown + ARCHIVE_SEP + member, "nested archive too deep")
                return False
            return True

        try:
            for m in iter_members(fh, name, self.budget, self.max_bytes, wanted):
                member_shown = shown + ARCHIVE_SEP + m.name
                if m.data is None:
                    if m.skip:
                        if m.skip.startswith("larger than"):
                            self.stats.too_large += 1
                        self._skip(member_shown, m.skip)
                    continue
                category = category_for_name(m.name)
                if category == "archive":
                    yield from self._archive(m.data, member_shown, m.name, level + 1, disk)
                else:
                    yield from self._leaf(m.data, member_shown, m.name, category, label, disk)
        except ArchiveAbort as exc:
            self._skip(shown, str(exc))

    def _leaf(
        self, src, shown: str, name: str, category: str, container: str, disk: str
    ) -> Iterator[Result]:
        """Extract one file (on disk or in memory) and yield merged results."""
        self.stats.files_scanned += 1
        ftype = type_label(name, container)
        file_path = disk
        found: list[Result] = []
        try:
            for unit in extract(src, name):
                self._check_stop()
                hit = _hit(unit, self.patterns)
                if hit is None:
                    continue
                kws, snippet, location, text = hit
                res = Result(shown, location, snippet, kws, text, ftype, category, file_path)
                if self.opts.all_keywords:
                    found.append(res)
                else:
                    yield res
        except StopSearch:
            raise
        except SkipFile as exc:
            self.stats.files_scanned -= 1
            self._skip(shown, str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - one bad file must never stop the run
            self.stats.files_scanned -= 1
            self._skip(shown, f"{type(exc).__name__}: {exc}")
            return
        if self.opts.all_keywords:
            wanted = {k for k, _ in self.patterns}
            if {k for r in found for k in r.keywords} >= wanted:
                yield from found


def search(
    root: str | Path,
    keywords: list[str],
    opts: SearchOptions | None = None,
    stop: threading.Event | None = None,
    stats: SearchStats | None = None,
) -> Iterator[Result]:
    """Yield results lazily, one per (file, location) with every keyword found there.

    `Result.path` (and `stats.skipped` paths) start at the name of `root`, e.g. root
    `/home/u/docs/reports` gives `/reports/sub/a.csv` and `/reports/x.zip › inner/a.txt`; the full
    root path is never shown. `Result.file_path` keeps the real file.

    `stats` (if given) is updated as the search proceeds.
    """
    opts = opts or SearchOptions()
    stats = stats if stats is not None else SearchStats()
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"not a folder: {root}")
    keywords = list(dict.fromkeys(keywords))  # repeated keywords count once, order kept
    if not keywords:
        raise ValueError("no keywords given")
    patterns = compile_keywords(keywords, opts)
    scanner = _Scanner(patterns, opts, stop, stats, root)

    try:
        for path in iter_files(root, opts):
            scanner._check_stop()
            for res in scanner.top_file(path):
                stats.hits += 1
                yield res
                if stats.hits >= opts.max_results:
                    stats.truncated = True
                    return
    except StopSearch:
        return
