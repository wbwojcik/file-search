"""File categories, defined in one place: key -> label, extension -> category, archive kinds."""

from __future__ import annotations

# key -> label, in display order (GUI checkboxes, sort order, CLI --types keys)
CATEGORIES: dict[str, str] = {
    "text": "Text & code",
    "csv": "CSV/TSV",
    "excel": "Excel",
    "word": "Word",
    "pdf": "PDF",
    "powerpoint": "PowerPoint",
    "email": "Email",
    "archive": "Archives",
    "other": "Other text",
}
ALL_TYPES: frozenset[str] = frozenset(CATEGORIES)
_ORDER = {key: i for i, key in enumerate(CATEGORIES)}

_BY_EXT: dict[str, str] = {}


def _register(category: str, extensions: str) -> None:
    for ext in extensions.split():
        _BY_EXT[ext] = category


_register(
    "text",
    "txt log md markdown rst json jsonl ndjson xml html htm xhtml yaml yml toml ini cfg conf "
    "properties env py js mjs ts tsx jsx sh bash zsh bat cmd ps1 psm1 c h cpp hpp cc cs java kt "
    "go rs rb php pl lua swift sql css scss vue tex srt",
)
_register("csv", "csv tsv")
_register("excel", "xlsx xlsm xls")
_register("word", "docx")
_register("pdf", "pdf")
_register("powerpoint", "pptx")
_register("email", "eml")

# archive suffix (lowercase, longest first) -> kind
ARCHIVE_SUFFIXES: tuple[tuple[str, str], ...] = (
    (".tar.gz", "tar"),
    (".tar.bz2", "tar"),
    (".tar.xz", "tar"),
    (".tgz", "tar"),
    (".tbz2", "tar"),
    (".txz", "tar"),
    (".tar", "tar"),
    (".zip", "zip"),
    (".7z", "7z"),
    (".rar", "rar"),
    (".gz", "gz"),
    (".bz2", "gz"),
    (".xz", "gz"),
)  # "gz" kind = a single compressed file (gz, bz2 or xz)


def archive_kind(name: str) -> tuple[str, str] | None:
    """(kind, short label such as 'tar.gz') if `name` is an archive, else None."""
    low = name.lower()
    for suffix, kind in ARCHIVE_SUFFIXES:
        if low.endswith(suffix):
            return kind, suffix[1:]
    return None


def extension(name: str) -> str:
    """Lowercase extension without the dot ('' when none)."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[1].lower() if "." in base.strip(".") else ""


def category_for_name(name: str) -> str:
    if archive_kind(name):
        return "archive"
    return _BY_EXT.get(extension(name), "other")


def type_label(name: str, container: str = "") -> str:
    """Short text for the Type column: 'xlsx', or 'zip › csv' for a member of an archive."""
    kind = archive_kind(name)
    own = kind[1] if kind else (extension(name) or "-")
    return f"{container} › {own}" if container else own


def category_order(category: str) -> int:
    return _ORDER.get(category, len(_ORDER))


def parse_types(raw: str) -> frozenset[str]:
    """'excel,csv' -> frozenset; raises ValueError listing the valid keys."""
    keys = [k.strip().lower() for k in raw.split(",") if k.strip()]
    bad = [k for k in keys if k not in CATEGORIES]
    if bad or not keys:
        raise ValueError(
            f"unknown file type {', '.join(bad) or raw!r}; valid: {', '.join(CATEGORIES)}"
        )
    return frozenset(keys)
