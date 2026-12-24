import bz2
import gzip
import io
import lzma
import tarfile
import threading
import zipfile

import pytest

from file_search.archives import ArchiveLimits
from file_search.search import SearchOptions, SearchStats, search

SEP = " › "


def run(root, kws=("needle",), **opts):
    stats = SearchStats()
    return list(search(root, list(kws), SearchOptions(**opts), stats=stats)), stats


def make_xlsx() -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    wb.active["B3"] = "an Excel needle"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def make_tar(members: dict[str, bytes], mode: str = "w") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as tf:
        for name, data in members.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def reasons(stats):
    return {p: r for p, r in stats.skipped}


def test_zip_members_path_and_location(tmp_path):
    z = tmp_path / "backup.zip"
    z.write_bytes(make_zip({"folder/inner.xlsx": make_xlsx(), "readme.txt": b"x\nthe needle\n"}))
    results, stats = run(tmp_path)
    got = {r.path: r for r in results}
    xl = got[f"/{tmp_path.name}/backup.zip{SEP}folder/inner.xlsx"]
    assert xl.location == "Sheet 'Sheet', row 3, cell B3"
    assert xl.ftype == "zip › xlsx" and xl.category == "excel"
    assert xl.file_path == str(z) and xl.disk_path == str(z)
    assert got[f"/{tmp_path.name}/backup.zip{SEP}readme.txt"].location == "line 2"
    assert stats.skipped == [] and stats.files_scanned == 2


@pytest.mark.parametrize(
    ("name", "build"),
    [
        ("a.tar", lambda m: make_tar(m)),
        ("a.tar.gz", lambda m: make_tar(m, "w:gz")),
        ("a.tgz", lambda m: make_tar(m, "w:gz")),
        ("a.tar.bz2", lambda m: make_tar(m, "w:bz2")),
        ("a.tbz2", lambda m: make_tar(m, "w:bz2")),
        ("a.tar.xz", lambda m: make_tar(m, "w:xz")),
        ("a.txz", lambda m: make_tar(m, "w:xz")),
    ],
)
def test_tar_flavours(tmp_path, name, build):
    (tmp_path / name).write_bytes(build({"d/x.txt": b"one\nneedle two\n", "y.csv": b"a,needle\n"}))
    results, stats = run(tmp_path)
    assert sorted(r.path.split(SEP, 1)[1] for r in results) == ["d/x.txt", "y.csv"]
    assert stats.skipped == []


@pytest.mark.parametrize(
    ("name", "packer", "inner"),
    [
        ("data.csv.gz", gzip.compress, "data.csv"),
        ("data.csv.bz2", bz2.compress, "data.csv"),
        ("note.txt.xz", lzma.compress, "note.txt"),
    ],
)
def test_single_compressed_file(tmp_path, name, packer, inner):
    (tmp_path / name).write_bytes(packer(b"a,b\n1,needle\n"))
    results, _ = run(tmp_path)
    assert [r.path for r in results] == [f"/{tmp_path.name}/{name}{SEP}{inner}"]


def test_7z(tmp_path):
    py7zr = pytest.importorskip("py7zr")
    with py7zr.SevenZipFile(tmp_path / "a.7z", "w") as z:
        z.writestr(b"one\nneedle here\n", "dir/n.txt")
        z.writestr(b"other", "o.txt")
        z.writestr(make_xlsx(), "x.xlsx")
    results, stats = run(tmp_path)
    assert sorted(r.path.split(SEP, 1)[1] for r in results) == ["dir/n.txt", "x.xlsx"]
    assert stats.skipped == []


def test_7z_member_too_large_and_type_filter(tmp_path):
    py7zr = pytest.importorskip("py7zr")
    with py7zr.SevenZipFile(tmp_path / "a.7z", "w") as z:
        z.writestr(b"needle " * 200_000, "big.txt")
        z.writestr(b"needle", "small.txt")
        z.writestr(b"a,needle\n", "t.csv")
    results, stats = run(tmp_path, max_size_mb=1, types=frozenset({"archive", "text"}))
    assert [r.path.split(SEP, 1)[1] for r in results] == ["small.txt"]
    assert any("big.txt" in p and "larger than 1 MB" in r for p, r in stats.skipped)
    assert stats.filtered_out == 1


def test_7z_encrypted(tmp_path):
    py7zr = pytest.importorskip("py7zr")
    with py7zr.SevenZipFile(tmp_path / "e.7z", "w", password="secret") as z:
        z.writestr(b"needle", "a.txt")
    results, stats = run(tmp_path)
    assert results == []
    assert [r for _, r in stats.skipped] == ["skipped: encrypted"]


def test_rar_is_skipped_with_reason(tmp_path):
    (tmp_path / "a.rar").write_bytes(b"Rar!\x1a\x07\x00 whatever")
    results, stats = run(tmp_path)
    assert results == []
    assert reasons(stats) == {f"/{tmp_path.name}/a.rar": "skipped: rar not supported"}


def test_archive_checkbox_controls_opening(tmp_path):
    (tmp_path / "a.zip").write_bytes(make_zip({"x.txt": b"needle"}))
    (tmp_path / "b.txt").write_bytes(b"needle")
    results, stats = run(tmp_path, types=frozenset({"text"}))
    assert [r.path.rsplit("/", 1)[1] for r in results] == ["b.txt"]
    assert stats.filtered_out == 1 and stats.skipped == []


def test_member_type_filter(tmp_path):
    (tmp_path / "a.zip").write_bytes(
        make_zip({"b.xlsx": make_xlsx(), "t.txt": b"needle", "c.csv": b"1,needle"})
    )
    results, stats = run(tmp_path, types=frozenset({"archive", "excel"}))
    assert [r.path.split(SEP, 1)[1] for r in results] == ["b.xlsx"]
    assert stats.filtered_out == 2 and stats.skipped == []


def test_nested_zip(tmp_path):
    inner = make_zip({"deep.txt": b"a needle"})
    (tmp_path / "outer.zip").write_bytes(make_zip({"in/inner.zip": inner}))
    results, _ = run(tmp_path)
    assert [r.path for r in results] == [
        f"/{tmp_path.name}/outer.zip{SEP}in/inner.zip{SEP}deep.txt"
    ]
    assert results[0].file_path == str(tmp_path / "outer.zip")


def test_depth_limit(tmp_path):
    level3 = make_zip({"deep.txt": b"needle"})
    level2 = make_zip({"l3.zip": level3, "ok.txt": b"needle"})
    (tmp_path / "l1.zip").write_bytes(make_zip({"l2.zip": level2}))
    results, stats = run(tmp_path)
    assert [r.path.rsplit(SEP, 1)[1] for r in results] == ["ok.txt"]
    (reason,) = [r for p, r in stats.skipped if p.endswith("l3.zip")]
    assert reason == "skipped: nested archive too deep"
    assert len(run(tmp_path, archive_limits=ArchiveLimits(max_depth=3))[0]) == 2


def test_encrypted_zip_member_skipped(tmp_path):
    raw = bytearray(make_zip({"secret.txt": b"cipher", "plain.txt": b"needle"}))
    # Python cannot write encrypted zips: set the "encrypted" flag bit (general purpose bit 0)
    # in the local and central headers of the first member, as a password-protected zip has it.
    for sig, off in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        raw[raw.index(sig) + off] |= 0x1
    (tmp_path / "e.zip").write_bytes(bytes(raw))
    results, stats = run(tmp_path)
    assert [r.path.rsplit(SEP, 1)[1] for r in results] == ["plain.txt"]
    assert reasons(stats) == {f"/{tmp_path.name}/e.zip{SEP}secret.txt": "skipped: encrypted"}


def test_oversize_member_skipped_rest_continues(tmp_path):
    (tmp_path / "a.zip").write_bytes(
        make_zip({"big.txt": b"needle " * 300_000, "small.txt": b"needle"})
    )
    results, stats = run(tmp_path, max_size_mb=1)
    assert [r.path.rsplit(SEP, 1)[1] for r in results] == ["small.txt"]
    assert stats.too_large == 1
    assert reasons(stats)[f"/{tmp_path.name}/a.zip{SEP}big.txt"].startswith("skipped: larger than")


def test_big_archive_itself_is_not_size_limited(tmp_path):
    (tmp_path / "a.zip").write_bytes(make_zip({"x.txt": b"needle", "pad.bin": b"\x01" * 2_000_000}))
    results, _ = run(tmp_path, max_size_mb=1)
    assert len(results) == 1


def test_header_size_is_not_trusted_for_zip(tmp_path):
    """A member whose header claims a small size but holds more is stopped while reading."""
    data = make_zip({"liar.txt": b"needle " * 300_000})
    raw = bytearray(data)
    # patch uncompressed size (offset 22 in local header, 24 in the central header) to 10
    for sig, off in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):
        i = raw.index(sig)
        raw[i + off : i + off + 4] = (10).to_bytes(4, "little")
    (tmp_path / "a.zip").write_bytes(bytes(raw))
    results, stats = run(tmp_path, max_size_mb=1)
    assert results == [] and len(stats.skipped) == 1  # read stopped or CRC/size mismatch


def test_total_bytes_limit(tmp_path):
    members = {f"{i}.txt": b"needle " + b"x" * 5000 for i in range(10)}
    (tmp_path / "a.zip").write_bytes(make_zip(members))
    results, stats = run(tmp_path, archive_limits=ArchiveLimits(max_total_bytes=20_000))
    assert 0 < len(results) < 10
    (reason,) = [r for p, r in stats.skipped if p == f"/{tmp_path.name}/a.zip"]
    assert "in total" in reason


def test_total_bytes_limit_on_compressed_tar(tmp_path):
    (tmp_path / "a.tar.gz").write_bytes(make_tar({"z.txt": b"0" * 3_000_000}, "w:gz"))
    results, stats = run(tmp_path, archive_limits=ArchiveLimits(max_total_bytes=100_000))
    assert results == []
    assert "in total" in stats.skipped[0][1]


def test_too_many_members_zip(tmp_path):
    (tmp_path / "a.zip").write_bytes(make_zip({f"{i}.txt": b"needle" for i in range(20)}))
    results, stats = run(tmp_path, archive_limits=ArchiveLimits(max_members=5))
    assert results == []
    assert "more than 5 members" in stats.skipped[0][1]


def test_too_many_members_tar(tmp_path):
    (tmp_path / "a.tar").write_bytes(make_tar({f"{i}.txt": b"needle" for i in range(20)}))
    results, stats = run(tmp_path, archive_limits=ArchiveLimits(max_members=5))
    assert len(results) == 5
    assert "more than 5 members" in stats.skipped[0][1]


def test_suspicious_ratio(tmp_path):
    (tmp_path / "a.zip").write_bytes(make_zip({"z.txt": b"\0" * 5_000_000, "ok.txt": b"needle"}))
    results, stats = run(tmp_path)
    assert [r.path.rsplit(SEP, 1)[1] for r in results] == ["ok.txt"]
    assert "compression ratio" in stats.skipped[0][1]


@pytest.mark.parametrize("name", ["bad.zip", "bad.tar.gz", "bad.7z", "bad.tar", "bad.csv.gz"])
def test_corrupt_archive_is_skipped_not_fatal(tmp_path, name):
    (tmp_path / name).write_bytes(b"this is definitely not an archive" * 10)
    (tmp_path / "good.txt").write_text("needle")
    results, stats = run(tmp_path)
    assert [r.path.rsplit("/", 1)[1] for r in results] == ["good.txt"]
    assert len(stats.skipped) == 1 and stats.skipped[0][0].endswith(name)


def test_truncated_gzip_tar(tmp_path):
    data = make_tar({"a.txt": b"needle\n" * 10, "b.txt": b"x" * 100_000}, "w:gz")
    (tmp_path / "t.tar.gz").write_bytes(data[: len(data) // 2])
    results, stats = run(tmp_path)
    assert len(stats.skipped) == 1  # reported, no crash


def test_tar_traversal_name_and_symlink_member(tmp_path):
    base = tmp_path / "sandbox"
    root = base / "scan"
    root.mkdir(parents=True)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in (("../evil.txt", b"needle evil"), ("/abs/evil2.txt", b"needle abs")):
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))
        link = tarfile.TarInfo("link.txt")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        tf.addfile(link)
        dev = tarfile.TarInfo("dev")
        dev.type = tarfile.CHRTYPE
        tf.addfile(dev)
        d = tarfile.TarInfo("adir")
        d.type = tarfile.DIRTYPE
        tf.addfile(d)
    (root / "a.tar.gz").write_bytes(buf.getvalue())
    before = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    results, stats = run(root)
    after = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    assert before == after  # nothing extracted anywhere
    assert not (base / "evil.txt").exists() and not (tmp_path / "abs").exists()
    names = sorted(r.path.split(SEP, 1)[1] for r in results)
    assert names == ["../evil.txt", "/abs/evil2.txt"]  # only labels
    assert stats.skipped == []  # symlink, device and dir silently ignored


def test_zip_symlink_member_ignored(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link.txt")
        info.external_attr = 0o120777 << 16
        zf.writestr(info, b"needle in link target")
        zf.writestr("../up.txt", b"needle")
    (tmp_path / "a.zip").write_bytes(buf.getvalue())
    results, _ = run(tmp_path)
    assert [r.path.split(SEP, 1)[1] for r in results] == ["../up.txt"]


def test_one_bad_member_does_not_stop_others(tmp_path):
    (tmp_path / "a.zip").write_bytes(
        make_zip({"a.xlsx": b"not really xlsx", "b.txt": b"needle", "c.pdf": b"%PDF broken"})
    )
    results, stats = run(tmp_path)
    assert [r.path.rsplit(SEP, 1)[1] for r in results] == ["b.txt"]
    assert sorted(p.rsplit(SEP, 1)[1] for p, _ in stats.skipped) == ["a.xlsx", "c.pdf"]


def test_binary_member_skipped(tmp_path):
    (tmp_path / "a.zip").write_bytes(make_zip({"x.dat": b"\0\0needle\0"}))
    results, stats = run(tmp_path)
    assert results == [] and stats.skipped[0][1] == "skipped: binary file"


def test_stop_interrupts_inside_archive(tmp_path):
    (tmp_path / "a.zip").write_bytes(make_zip({f"{i}.txt": b"needle\n" for i in range(50)}))
    stop = threading.Event()
    stats = SearchStats()
    seen = []
    for r in search(tmp_path, ["needle"], stop=stop, stats=stats):
        seen.append(r)
        if len(seen) == 3:
            stop.set()
    assert len(seen) == 3


def test_stop_while_reading_member(tmp_path):
    (tmp_path / "a.tar.gz").write_bytes(make_tar({"x.txt": b"needle\n" * 100_000}, "w:gz"))
    stop = threading.Event()
    stop.set()
    assert list(search(tmp_path, ["needle"], stop=stop)) == []


def test_all_keywords_per_member(tmp_path):
    (tmp_path / "a.zip").write_bytes(make_zip({"both.txt": b"alpha beta", "one.txt": b"alpha"}))
    results, _ = run(tmp_path, ("alpha", "beta"), all_keywords=True)
    assert [r.path.rsplit(SEP, 1)[1] for r in results] == ["both.txt"]


def _solid_7z(tmp_path, members: dict[str, bytes]):
    py7zr = pytest.importorskip("py7zr")
    with py7zr.SevenZipFile(tmp_path / "a.7z", "w") as z:
        for name, data in members.items():
            z.writestr(data, name)


def test_7z_unwanted_member_before_target_is_counted(tmp_path):
    # the big filtered-out member is decompressed before the wanted one: it must be charged
    _solid_7z(tmp_path, {"a_big.bin": b"\0" * 3_000_000, "z.txt": b"needle"})
    results, stats = run(
        tmp_path, types=frozenset({"archive", "text"}), archive_limits=_limit_7z(1_000_000)
    )
    assert results == []
    (reason,) = [r for p, r in stats.skipped if p == f"/{tmp_path.name}/a.7z"]
    assert "more than" in reason and "MB uncompressed in total" in reason


def test_7z_total_over_limit_is_refused_up_front(tmp_path):
    _solid_7z(tmp_path, {"a_big.bin": b"\0" * 3_000_000, "z.txt": b"needle"})
    limits = ArchiveLimits(max_total_bytes=3_000_000)  # header total 3_000_006 > limit
    results, stats = run(tmp_path, archive_limits=limits)
    assert results == []
    assert "in total" in stats.skipped[0][1]


def _limit_7z(n: int) -> ArchiveLimits:
    return ArchiveLimits(max_total_bytes=n)


def test_7z_stop_event_ends_search(tmp_path):
    _solid_7z(tmp_path, {"a.bin": b"\0" * 2_000_000, "z.txt": b"needle"})
    stop = threading.Event()
    stop.set()
    assert list(search(tmp_path, ["needle"], stop=stop)) == []


def test_tar_counts_non_file_headers_and_drops_them(tmp_path):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for i in range(20):
            ti = tarfile.TarInfo(f"d{i}")
            ti.type = tarfile.DIRTYPE
            tf.addfile(ti)
        data = b"needle"
        ti = tarfile.TarInfo("a.txt")
        ti.size = len(data)
        tf.addfile(ti, io.BytesIO(data))
    (tmp_path / "a.tar").write_bytes(buf.getvalue())
    results, stats = run(tmp_path, archive_limits=ArchiveLimits(max_members=5))
    assert results == []
    assert "more than 5 members" in stats.skipped[0][1]


def test_7z_stop_is_honoured_inside_extraction(tmp_path):
    from file_search.archives import Budget, StopSearch, iter_members

    _solid_7z(tmp_path, {"a.bin": b"\0" * 2_000_000, "z.txt": b"needle"})
    stop = threading.Event()
    stop.set()
    budget = Budget(ArchiveLimits(), stop)
    with (tmp_path / "a.7z").open("rb") as fh, pytest.raises(StopSearch):
        list(iter_members(fh, "a.7z", budget, 50 * 1024 * 1024, lambda n: n == "z.txt"))
