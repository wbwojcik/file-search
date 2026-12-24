import pytest

from file_search.extractors import SkipFile, col_letters, extract
from file_search.search import SearchStats, search


def units(path):
    return list(extract(path))


def test_col_letters():
    assert [col_letters(i) for i in (1, 26, 27, 52)] == ["A", "Z", "AA", "AZ"]


def test_text_lines(tree):
    got = units(tree / "notes.txt")
    assert ("line 2", "the Needle is here.") in [(u.location, u.text) for u in got]


def test_csv_and_tsv(tree):
    assert units(tree / "data.csv")[1].location == "row 2"
    assert units(tree / "data.csv")[1].text == "1 | needle | 3"
    assert units(tree / "data.tsv")[1].text == "1 | NEEDLE"


def test_xlsx(tree):
    u = [x for x in units(tree / "book.xlsx") if "needle" in x.text][0]
    assert u.location == "Sheet 'Sheet One', row 2"
    assert u.text == "other | has needle inside"
    assert ("C2", "has needle inside") in u.cells


def test_docx(tree):
    locs = {u.location: u.text for u in units(tree / "doc.docx")}
    assert locs["paragraph 2"] == "a needle paragraph"
    assert "table needle" in locs["table 1, row 2"]


def test_pdf(tree):
    got = {u.location: u.text for u in units(tree / "doc.pdf")}
    assert got["page 2, line 2"] == "pdf needle here"


def test_pptx(tree):
    assert any(u.location == "slide 1" and "needle" in u.text for u in units(tree / "deck.pptx"))


def test_eml(tree):
    got = {u.location: u.text for u in units(tree / "mail.eml")}
    assert got["header Subject"] == "needle subject"
    assert got["body line 2"] == "body needle"


def test_binary_is_skipped(tmp_path):
    (tmp_path / "x.bin").write_bytes(b"abc\x00needle\x01\x02")
    with pytest.raises(SkipFile):
        units(tmp_path / "x.bin")


def test_latin1_text_still_searched(tmp_path):
    (tmp_path / "l.txt").write_bytes("caf\xe9 needle\n".encode("latin-1"))
    assert "needle" in units(tmp_path / "l.txt")[0].text


def test_utf16_text(tmp_path):
    (tmp_path / "u.txt").write_text("needle here\n", encoding="utf-16")
    assert units(tmp_path / "u.txt")[0].text == "needle here"


@pytest.mark.parametrize("name", ["bad.xlsx", "bad.docx", "bad.pdf", "bad.pptx", "bad.xls"])
def test_broken_files_skipped_not_crash(tmp_path, name):
    (tmp_path / name).write_text("this is not really that format, needle")
    stats = SearchStats()
    assert list(search(tmp_path, ["needle"], stats=stats)) == []
    assert len(stats.skipped) == 1
    assert stats.skipped[0][1].startswith("skipped:")


def _bomb_docx(path, part_bytes: int):
    import zipfile

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", b"A" * part_bytes)
    return path


def test_ooxml_part_over_limit_is_skipped(tmp_path, monkeypatch):
    import file_search.extractors as ex

    monkeypatch.setattr(ex, "OOXML_MAX_PART_BYTES", 500_000)
    p = _bomb_docx(tmp_path / "b.docx", 2_000_000)  # also a >1000:1 ratio
    with pytest.raises(SkipFile, match="document expands to more than"):
        list(extract(p))
    with p.open("rb") as fh:
        with pytest.raises(SkipFile, match="document expands to more than"):
            list(extract(fh, "b.docx"))


def test_ooxml_total_over_limit_and_ratio(tmp_path, monkeypatch):
    import zipfile

    import file_search.extractors as ex

    monkeypatch.setattr(ex, "OOXML_MAX_TOTAL_BYTES", 300_000)
    p = tmp_path / "t.xlsx"
    with zipfile.ZipFile(p, "w") as zf:  # stored: ratio 1, only the total trips
        for i in range(4):
            zf.writestr(f"xl/p{i}.xml", b"A" * 100_000)
    with pytest.raises(SkipFile, match="expands"):
        list(extract(p))


def test_ooxml_bomb_through_search_is_skipped(tmp_path):
    _bomb_docx(tmp_path / "b.docx", 30_000_000)
    stats = SearchStats()
    assert list(search(tmp_path, ["needle"], stats=stats)) == []
    assert "document expands to more than" in stats.skipped[0][1]
    assert stats.files_scanned == 0


def test_normal_docx_still_reads(tree):
    assert any("needle" in u.text for u in extract(tree / "doc.docx"))
    with (tree / "book.xlsx").open("rb") as fh:  # in-memory source is rewound after the check
        assert any("needle" in u.text for u in extract(fh, "book.xlsx"))
