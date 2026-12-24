"""Read archive members in memory (zip, tar*, gz/bz2/xz, 7z), with zip-bomb limits.

Safety by design:
- Members are never written to disk and member names are only ever used as labels, so a name
  such as `../evil` cannot reach the filesystem.
- Every byte is counted while it is actually read (not trusted from headers): a member over the
  size limit is dropped, and the archive stops when the total or the member count is exceeded.
- Symlinks, devices and directories are skipped. Encrypted members are skipped, never prompted.
"""

from __future__ import annotations

import bz2
import gzip
import io
import lzma
import tarfile
import threading
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import BinaryIO, NamedTuple

from .filetypes import ARCHIVE_SUFFIXES, archive_kind

# --- limits (one place) ---------------------------------------------------------------------
MAX_ARCHIVE_DEPTH = 2  # archive inside archive: levels opened (a third level is skipped)
MAX_ARCHIVE_TOTAL_BYTES = 500 * 1024 * 1024  # uncompressed bytes read per top-level archive
MAX_ARCHIVE_MEMBERS = 10_000  # members per top-level archive (nested ones count too)
MAX_COMPRESSION_RATIO = 1000.0  # zip header check: uncompressed / compressed
RATIO_MIN_BYTES = 1024 * 1024  # the ratio check only applies above this size
# The per-member limit is the "max file size" setting of the search (default 50 MB).
CHUNK = 64 * 1024


@dataclass(frozen=True)
class ArchiveLimits:
    max_depth: int = MAX_ARCHIVE_DEPTH
    max_total_bytes: int = MAX_ARCHIVE_TOTAL_BYTES
    max_members: int = MAX_ARCHIVE_MEMBERS
    max_ratio: float = MAX_COMPRESSION_RATIO


class StopSearch(Exception):
    """The user pressed Stop."""


class ArchiveAbort(Exception):
    """The rest of this archive is not read; the message is the reason shown to the user."""


class MemberSkip(Exception):
    """One member is skipped; the message is the reason."""


class Member(NamedTuple):
    name: str
    data: io.BytesIO | None  # None when skipped
    skip: str | None = None  # reason


class Budget:
    """Counts what is read from one top-level archive (nested archives share it)."""

    def __init__(self, limits: ArchiveLimits, stop: threading.Event | None = None) -> None:
        self.limits = limits
        self.stop = stop
        self.total = 0
        self.members = 0

    def check_stop(self) -> None:
        if self.stop is not None and self.stop.is_set():
            raise StopSearch

    def consume(self, n: int) -> None:
        self.check_stop()
        self.total += n
        if self.total > self.limits.max_total_bytes:
            mb = self.limits.max_total_bytes / (1024 * 1024)
            raise ArchiveAbort(f"more than {mb:g} MB uncompressed in total, rest not read")

    def count_member(self) -> None:
        self.members += 1
        if self.members > self.limits.max_members:
            raise ArchiveAbort(f"more than {self.limits.max_members} members, rest not read")


def _mb(n: int) -> str:
    return f"{n / (1024 * 1024):g} MB"


def read_member(fh: BinaryIO, max_bytes: int, budget: Budget, count: bool = True) -> io.BytesIO:
    """Read a member in chunks, stopping at `max_bytes` (MemberSkip) or the archive budget."""
    out = io.BytesIO()
    size = 0
    while True:
        budget.check_stop()
        chunk = fh.read(CHUNK)
        if not chunk:
            return out
        size += len(chunk)
        if size > max_bytes:
            raise MemberSkip(f"larger than {_mb(max_bytes)} uncompressed")
        if count:
            budget.consume(len(chunk))
        out.write(chunk)


class _Counting:
    """Reader wrapper that charges every byte read to the budget (decompressed tar streams)."""

    def __init__(self, fh, budget: Budget) -> None:
        self.fh, self.budget = fh, budget

    def read(self, size: int = -1) -> bytes:
        data = self.fh.read(size)
        self.budget.consume(len(data))
        return data


def _decompressor(fobj: BinaryIO) -> BinaryIO | None:
    fobj.seek(0)
    magic = fobj.read(6)
    fobj.seek(0)
    if magic[:2] == b"\x1f\x8b":
        return gzip.GzipFile(fileobj=fobj)  # type: ignore[return-value]
    if magic[:3] == b"BZh":
        return bz2.BZ2File(fobj)  # type: ignore[return-value]
    if magic[:6] == b"\xfd7zXZ\x00":
        return lzma.LZMAFile(fobj)  # type: ignore[return-value]
    return None


# --- zip ------------------------------------------------------------------------------------


def _iter_zip(fobj, budget, max_member, wanted) -> Iterator[Member]:
    with zipfile.ZipFile(fobj) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > budget.limits.max_members:
            raise ArchiveAbort(f"more than {budget.limits.max_members} members ({len(infos)})")
        for info in infos:
            budget.count_member()
            if (info.external_attr >> 16) & 0o170000 == 0o120000:  # symlink
                continue
            if not wanted(info.filename):
                continue
            if info.flag_bits & 0x1:
                yield Member(info.filename, None, "encrypted")
                continue
            if info.file_size > max_member:
                yield Member(info.filename, None, f"larger than {_mb(max_member)} uncompressed")
                continue
            ratio = info.file_size / max(info.compress_size, 1)
            if info.file_size > RATIO_MIN_BYTES and ratio > budget.limits.max_ratio:
                yield Member(info.filename, None, f"suspicious compression ratio ({ratio:.0f}:1)")
                continue
            try:
                with zf.open(info) as fh:
                    yield Member(info.filename, read_member(fh, max_member, budget))
            except MemberSkip as exc:
                yield Member(info.filename, None, str(exc))
            except (ArchiveAbort, StopSearch):
                raise
            except NotImplementedError as exc:
                yield Member(info.filename, None, f"unsupported ({exc})")
            except Exception as exc:  # noqa: BLE001 - bad CRC, truncated member, ...
                yield Member(info.filename, None, f"{type(exc).__name__}: {exc}")


# --- tar ------------------------------------------------------------------------------------


def _iter_tar(fobj, budget, max_member, wanted) -> Iterator[Member]:
    decomp = _decompressor(fobj)
    if decomp is None:  # plain tar: seekable, unread members cost nothing
        tar = tarfile.open(fileobj=fobj, mode="r:")  # noqa: SIM115
        count = True
    else:  # compressed: stream it, every decompressed byte is charged at the stream
        tar = tarfile.open(fileobj=_Counting(decomp, budget), mode="r|")  # noqa: SIM115
        count = False
    with tar:
        for ti in tar:
            tar.members = []  # tarfile keeps every header otherwise; memory must not grow
            budget.count_member()  # every header counts, also directories, links and devices
            if not ti.isfile():  # directories, symlinks, hard links, devices, fifos
                continue
            if not wanted(ti.name):
                continue
            if ti.size > max_member:
                yield Member(ti.name, None, f"larger than {_mb(max_member)} uncompressed")
                continue
            fh = tar.extractfile(ti)
            if fh is None:
                continue
            try:
                sparse = ti.issparse()  # holes expand when read: always charge them
                yield Member(ti.name, read_member(fh, max_member, budget, count or sparse))
            except MemberSkip as exc:
                yield Member(ti.name, None, str(exc))


# --- single compressed file (gz, bz2, xz) -----------------------------------------------------


def _iter_single(fobj, name, budget, max_member, wanted) -> Iterator[Member]:
    decomp = _decompressor(fobj)
    if decomp is None:
        raise ArchiveAbort("not valid compressed data")
    inner = name
    for suffix, _ in ARCHIVE_SUFFIXES:
        if name.lower().endswith(suffix):
            inner = name[: -len(suffix)] or name
            break
    budget.count_member()
    if not wanted(inner):
        return
    try:
        yield Member(inner, read_member(decomp, max_member, budget))
    except MemberSkip as exc:
        yield Member(inner, None, str(exc))


# --- 7z ---------------------------------------------------------------------------------------


def _iter_7z(fobj, budget, max_member, wanted) -> Iterator[Member]:
    import py7zr
    from py7zr.io import Py7zIO, WriterFactory

    class Slot(Py7zIO):
        def __init__(self, keep: bool) -> None:
            self.keep = keep  # False: bytes are counted and thrown away
            self.buf = io.BytesIO()
            self.seen = 0
            self.overflow = False
            self.done = False

        def write(self, s) -> int:
            budget.consume(len(s))  # may raise ArchiveAbort / StopSearch
            self.seen += len(s)
            if not self.keep:
                return len(s)
            if self.seen > max_member:
                self.overflow = True
                self.buf = io.BytesIO()
            elif not self.overflow:
                self.buf.write(s)
            return len(s)

        def read(self, size=None) -> bytes:
            return self.buf.read() if size is None else self.buf.read(size)

        def seek(self, offset: int, whence: int = 0) -> int:
            return self.buf.seek(offset, whence)

        def flush(self) -> None:
            return None

        def size(self) -> int:
            return self.seen

        def close(self) -> None:
            self.done = True

    class Factory(WriterFactory):
        def __init__(self, keep: set[str]) -> None:
            self.keep = keep
            self.slots: dict[str, Slot] = {}

        def create(self, filename: str) -> Py7zIO:
            # every member gets a slot, so py7zr never decompresses into an uncounted sink
            self.slots[filename] = Slot(filename in self.keep)
            return self.slots[filename]

    try:
        sz = py7zr.SevenZipFile(fobj)
    except py7zr.exceptions.PasswordRequired as exc:
        raise ArchiveAbort("encrypted") from exc
    with sz:
        if sz.needs_password():
            raise ArchiveAbort("encrypted")
        infos = [f for f in sz.list() if not f.is_directory and not f.is_symlink]
        if len(infos) > budget.limits.max_members:
            raise ArchiveAbort(f"more than {budget.limits.max_members} members ({len(infos)})")
        if sum(i.uncompressed for i in infos) > budget.limits.max_total_bytes:
            mb = budget.limits.max_total_bytes / (1024 * 1024)
            raise ArchiveAbort(f"more than {mb:g} MB uncompressed in total, rest not read")
        names = []
        for info in infos:
            budget.count_member()
            if not wanted(info.filename):
                continue
            if info.uncompressed > max_member:
                yield Member(info.filename, None, f"larger than {_mb(max_member)} uncompressed")
                continue
            names.append(info.filename)
        factory = Factory(set(names))
        error: Exception | None = None
        if names:
            try:
                sz.extract(factory=factory)
            except (StopSearch, ArchiveAbort):
                raise
            except Exception as exc:  # noqa: BLE001
                error = exc
    for name in names:
        slot = factory.slots.get(name)
        if slot is None or not slot.done:
            continue
        if slot.overflow:
            yield Member(name, None, f"larger than {_mb(max_member)} uncompressed")
        else:
            yield Member(name, slot.buf)
    if error is not None:
        raise error


# --- entry point ------------------------------------------------------------------------------


def iter_members(
    fobj: BinaryIO,
    name: str,
    budget: Budget,
    max_member: int,
    wanted: Callable[[str], bool],
) -> Iterator[Member]:
    """Yield the members of the archive `fobj` (named `name`) as in-memory files.

    `wanted(member_name)` is asked before a member is read; False drops it unread. Raises
    ArchiveAbort (rest of the archive not read) or StopSearch.
    """
    kind = archive_kind(name)
    if kind is None:
        raise ArchiveAbort("not an archive")
    if kind[0] == "rar":
        raise ArchiveAbort("rar not supported")
    try:
        if kind[0] == "zip":
            yield from _iter_zip(fobj, budget, max_member, wanted)
        elif kind[0] == "tar":
            yield from _iter_tar(fobj, budget, max_member, wanted)
        elif kind[0] == "gz":
            yield from _iter_single(fobj, name, budget, max_member, wanted)
        else:
            yield from _iter_7z(fobj, budget, max_member, wanted)
    except (ArchiveAbort, StopSearch):
        raise
    except Exception as exc:  # noqa: BLE001 - corrupt/truncated archive, library errors
        if type(exc).__name__ == "PasswordRequired":
            raise ArchiveAbort("encrypted") from exc
        raise ArchiveAbort(f"corrupt or unreadable archive ({type(exc).__name__}: {exc})") from exc
