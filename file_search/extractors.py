"""Per-type extractors. Each yields Unit(location, text, cells) for one searchable piece.

Extractors only read the file. Any problem raises; the caller records the file as skipped.
"""

from __future__ import annotations

import contextlib
import csv
import email
import email.policy
import io
import re
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import BinaryIO, NamedTuple

from .archives import MAX_COMPRESSION_RATIO, RATIO_MIN_BYTES
from .filetypes import extension

# An extractor reads either a file on disk or an in-memory file (an archive member).
Source = Path | BinaryIO

SNIFF_BYTES = 8192

# Office files are zips whose parts the libraries read whole into memory: check the real
# uncompressed size first (limits for one document, one place).
OOXML_MAX_PART_BYTES = 300 * 1024 * 1024  # real-world sheets expand ~10-20x
OOXML_MAX_TOTAL_BYTES = 600 * 1024 * 1024


class Unit(NamedTuple):
    location: str
    text: str
    # Optional per-cell breakdown [(coordinate, text)], used to name the matching cell.
    cells: tuple[tuple[str, str], ...] | None = None


class SkipFile(Exception):
    """File should be skipped for a known, non-error reason (e.g. binary)."""


@contextlib.contextmanager
def _binary(src: Source) -> Iterator[BinaryIO]:
    """Binary stream of the source; an in-memory stream is rewound and left open."""
    if isinstance(src, Path):
        with src.open("rb") as fh:
            yield fh
    else:
        src.seek(0)
        yield src


def _arg(src: Source):
    """What libraries take: a path string, or the rewound in-memory stream."""
    if isinstance(src, Path):
        return str(src)
    src.seek(0)
    return src


def check_ooxml_size(src: Source) -> None:
    """Skip an xlsx/docx/pptx that expands too much; sizes are counted while reading."""
    mb = OOXML_MAX_TOTAL_BYTES // (1024 * 1024)
    total = 0
    try:
        with zipfile.ZipFile(_arg(src)) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                ratio = info.file_size / max(info.compress_size, 1)
                if info.file_size > RATIO_MIN_BYTES and ratio > MAX_COMPRESSION_RATIO:
                    raise SkipFile(f"document expands to more than {mb} MB (ratio {ratio:.0f}:1)")
                size = 0
                with zf.open(info) as fh:
                    while chunk := fh.read(64 * 1024):
                        size += len(chunk)
                        if size > OOXML_MAX_PART_BYTES or total + size > OOXML_MAX_TOTAL_BYTES:
                            raise SkipFile(f"document expands to more than {mb} MB")
                total += size
    except zipfile.BadZipFile:
        return  # let the library report its own error
    finally:
        if not isinstance(src, Path):
            src.seek(0)


def col_letters(index: int) -> str:
    """1 -> A, 27 -> AA."""
    out = ""
    while index > 0:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def _cell_text(value: object) -> str:
    return "" if value is None else str(value)


def _row_unit(location: str, values: list[object], row_no: int) -> Unit | None:
    cells = tuple(
        (f"{col_letters(i)}{row_no}", _cell_text(v))
        for i, v in enumerate(values, start=1)
        if _cell_text(v).strip()
    )
    if not cells:
        return None
    return Unit(location, " | ".join(t for _, t in cells), cells)


# --- plain text -------------------------------------------------------------------------


def _decode_head(head: bytes) -> str | None:
    """Return the encoding to use, or None if the file looks binary."""
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if b"\x00" in head:
        return None
    try:
        head.decode("utf-8")
        return "utf-8-sig"
    except UnicodeDecodeError as exc:
        # A multi-byte character cut at the sniff boundary is not an error.
        if exc.start >= len(head) - 3:
            return "utf-8-sig"
    text = head.decode("utf-8", errors="replace")
    if text.count("�") > max(5, len(text) // 10):
        return None
    return "utf-8-sig"


def extract_text(src: Source, name: str = "") -> Iterator[Unit]:
    with _binary(src) as raw:
        encoding = _decode_head(raw.read(SNIFF_BYTES))
        if encoding is None:
            raise SkipFile("binary file")
        raw.seek(0)
        wrapper = io.TextIOWrapper(raw, encoding=encoding, errors="replace", newline=None)
        try:
            for n, line in enumerate(wrapper, start=1):
                line = line.rstrip("\r\n")
                if line.strip():
                    yield Unit(f"line {n}", line)
        finally:
            wrapper.detach()  # leave the underlying stream open for the caller


# --- csv / tsv --------------------------------------------------------------------------


def extract_csv(src: Source, name: str = "") -> Iterator[Unit]:
    csv.field_size_limit(2**31 - 1)
    with _binary(src) as raw:
        if b"\x00" in raw.read(SNIFF_BYTES):
            raise SkipFile("binary file")
        raw.seek(0)
        fh = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        try:
            sample = fh.read(SNIFF_BYTES)
            fh.seek(0)
            if (name or getattr(src, "name", "")).lower().endswith(".tsv"):
                delimiter = "\t"
            else:
                try:
                    delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
                except csv.Error:
                    delimiter = ","
            for n, row in enumerate(csv.reader(fh, delimiter=delimiter), start=1):
                unit = _row_unit(f"row {n}", list(row), n)
                if unit:
                    yield unit
        finally:
            fh.detach()


# --- spreadsheets -----------------------------------------------------------------------


def extract_xlsx(src: Source, name: str = "") -> Iterator[Unit]:
    import openpyxl

    check_ooxml_size(src)
    wb = openpyxl.load_workbook(_arg(src), read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            for n, row in enumerate(ws.iter_rows(values_only=True), start=1):
                unit = _row_unit(f"Sheet '{ws.title}', row {n}", list(row), n)
                if unit:
                    yield unit
    finally:
        wb.close()


def extract_xls(src: Source, name: str = "") -> Iterator[Unit]:
    import xlrd

    if isinstance(src, Path):
        book = xlrd.open_workbook(str(src), on_demand=True)
    else:
        src.seek(0)
        book = xlrd.open_workbook(file_contents=src.read(), on_demand=True)
    try:
        for sheet in book.sheets():
            for r in range(sheet.nrows):
                unit = _row_unit(f"Sheet '{sheet.name}', row {r + 1}", sheet.row_values(r), r + 1)
                if unit:
                    yield unit
    finally:
        book.release_resources()


# --- office documents -------------------------------------------------------------------


def extract_docx(src: Source, name: str = "") -> Iterator[Unit]:
    import docx

    check_ooxml_size(src)
    doc = docx.Document(_arg(src))
    for n, para in enumerate(doc.paragraphs, start=1):
        if para.text.strip():
            yield Unit(f"paragraph {n}", para.text)
    for t, table in enumerate(doc.tables, start=1):
        for r, row in enumerate(table.rows, start=1):
            values: list[str] = []
            for cell in row.cells:
                if not values or cell.text != values[-1]:  # merged cells repeat
                    values.append(cell.text)
            unit = _row_unit(f"table {t}, row {r}", list(values), r)
            if unit:
                yield Unit(unit.location, unit.text)


def _shape_paragraphs(shape) -> Iterator[str]:
    if getattr(shape, "shapes", None) is not None:  # group
        for sub in shape.shapes:
            yield from _shape_paragraphs(sub)
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        for p in shape.text_frame.paragraphs:
            yield "".join(run.text for run in p.runs) or p.text
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            yield " | ".join(c.text for c in row.cells if c.text.strip())


def extract_pptx(src: Source, name: str = "") -> Iterator[Unit]:
    from pptx import Presentation

    check_ooxml_size(src)
    prs = Presentation(_arg(src))
    for n, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            for text in _shape_paragraphs(shape):
                if text.strip():
                    yield Unit(f"slide {n}", text)
        if slide.has_notes_slide:
            for text in _shape_paragraphs_notes(slide.notes_slide):
                yield Unit(f"slide {n} notes", text)


def _shape_paragraphs_notes(notes) -> Iterator[str]:
    frame = notes.notes_text_frame
    if frame is not None:
        for p in frame.paragraphs:
            if p.text.strip():
                yield p.text


def extract_pdf(src: Source, name: str = "") -> Iterator[Unit]:
    from pypdf import PdfReader

    reader = PdfReader(_arg(src))
    if reader.is_encrypted and not reader.decrypt(""):
        raise SkipFile("encrypted PDF")
    for p, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        for n, line in enumerate(text.splitlines(), start=1):
            if line.strip():
                yield Unit(f"page {p}, line {n}", line)


# --- email ------------------------------------------------------------------------------


def extract_eml(src: Source, name: str = "") -> Iterator[Unit]:
    with _binary(src) as fh:
        msg = email.message_from_binary_file(fh, policy=email.policy.default)
    for name in ("Subject", "From", "To", "Cc", "Date"):
        value = msg.get(name)
        if value:
            yield Unit(f"header {name}", str(value))
    parts = [p for p in msg.walk() if not p.is_multipart() and not p.get_filename()]
    plain = [p for p in parts if p.get_content_type() == "text/plain"]
    html = [p for p in parts if p.get_content_type() == "text/html"]
    for part in plain or html:
        body = part.get_content()
        if part in html:
            body = re.sub(r"<[^>]+>", " ", body)
        for n, line in enumerate(str(body).splitlines(), start=1):
            if line.strip():
                yield Unit(f"body line {n}", line.strip())


# --- dispatch ---------------------------------------------------------------------------

EXTRACTORS: dict[str, Callable[[Source, str], Iterator[Unit]]] = {
    ".csv": extract_csv,
    ".tsv": extract_csv,
    ".xlsx": extract_xlsx,
    ".xlsm": extract_xlsx,
    ".xls": extract_xls,
    ".docx": extract_docx,
    ".pptx": extract_pptx,
    ".pdf": extract_pdf,
    ".eml": extract_eml,
}


def is_streamed(name: str) -> bool:
    """True if the file is read line by line (plain text, CSV/TSV), never whole into memory.

    Such files on disk need no size limit; everything else is loaded whole by its library.
    """
    return EXTRACTORS.get("." + extension(name), extract_text) in (extract_text, extract_csv)


def extract(src: Source, name: str | None = None) -> Iterator[Unit]:
    """Pick the extractor by the file name's extension, falling back to plain text."""
    name = name or (src.name if isinstance(src, Path) else "")
    func = EXTRACTORS.get("." + extension(name), extract_text)
    return func(src, name)
