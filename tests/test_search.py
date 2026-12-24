import threading

import pytest

from file_search.search import (
    SearchOptions,
    SearchStats,
    build_snippet,
    parse_keywords,
    search,
)


def run(root, kws, **opts):
    stats = SearchStats()
    return list(search(root, kws, SearchOptions(**opts), stats=stats)), stats


def test_parse_keywords():
    assert parse_keywords('foo, bar "two words"  baz') == ["foo", "bar", "two words", "baz"]
    assert parse_keywords("  ,  ") == []


def test_finds_every_type(tree):
    results, stats = run(tree, ["needle"])
    found = {r.path.rsplit("/", 1)[1] for r in results}
    assert found == {
        "notes.txt", "data.csv", "data.tsv", "book.xlsx", "doc.docx",
        "doc.pdf", "deck.pptx", "mail.eml",
    }  # fmt: skip
    assert stats.skipped == []
    xl = [r for r in results if r.path.endswith("book.xlsx")][0]
    assert xl.location == "Sheet 'Sheet One', row 2, cell C2"
    assert xl.snippet == "other | has needle inside"


def test_case_sensitive(tree):
    results, _ = run(tree, ["Needle"], case_sensitive=True)
    assert [r.location for r in results] == ["line 2"]


def test_whole_word(tmp_path):
    (tmp_path / "a.txt").write_text("needles\nthe needle.\nneedle_x\n")
    assert [r.location for r in run(tmp_path, ["needle"], whole_word=True)[0]] == ["line 2"]
    assert len(run(tmp_path, ["needle"])[0]) == 3


def test_regex(tmp_path):
    (tmp_path / "a.txt").write_text("id 123\nid abc\n")
    results, _ = run(tmp_path, [r"id \d+"], regex=True)
    assert [r.location for r in results] == ["line 1"]
    # without regex the pattern is literal
    assert run(tmp_path, [r"id \d+"])[0] == []


def test_invalid_regex(tmp_path):
    with pytest.raises(ValueError):
        list(search(tmp_path, ["("], SearchOptions(regex=True)))


def test_all_keywords_is_per_file(tmp_path):
    (tmp_path / "both.txt").write_text("alpha\nbeta\n")
    (tmp_path / "one.txt").write_text("alpha only\n")
    results, _ = run(tmp_path, ["alpha", "beta"], all_keywords=True)
    assert {r.path.rsplit("/", 1)[1] for r in results} == {"both.txt"}
    assert len(results) == 2
    assert len(run(tmp_path, ["alpha", "beta"])[0]) == 3  # any keyword


def test_binary_and_size_skip(tmp_path):
    (tmp_path / "b.dat").write_bytes(b"needle\x00\x00")
    (tmp_path / "big.pdf").write_bytes(b"needle " * 200_000)  # ~1.4 MB, loaded whole
    results, stats = run(tmp_path, ["needle"], max_size_mb=1)
    assert results == []
    assert stats.too_large == 1
    reasons = sorted(r for _, r in stats.skipped)
    assert reasons == ["skipped: binary file", "skipped: larger than 1 MB"]


def test_hidden_and_symlinks(tmp_path):
    (tmp_path / ".hid").mkdir()
    (tmp_path / ".hid" / "a.txt").write_text("needle")
    (tmp_path / ".dot.txt").write_text("needle")
    (tmp_path / "real.txt").write_text("needle")
    (tmp_path / "link.txt").symlink_to(tmp_path / "real.txt")
    (tmp_path / "loop").symlink_to(tmp_path, target_is_directory=True)
    assert len(run(tmp_path, ["needle"])[0]) == 1
    assert len(run(tmp_path, ["needle"], include_hidden=True)[0]) == 3


def test_stop_event(tmp_path):
    for i in range(5):
        (tmp_path / f"{i}.txt").write_text("needle")
    stop = threading.Event()
    stop.set()
    assert list(search(tmp_path, ["needle"], stop=stop)) == []


def test_max_results(tmp_path):
    (tmp_path / "a.txt").write_text("needle\n" * 10)
    results, stats = run(tmp_path, ["needle"], max_results=3)
    assert len(results) == 3 and stats.truncated


def test_bad_inputs(tmp_path):
    with pytest.raises(ValueError):
        list(search(tmp_path / "nope", ["x"]))
    with pytest.raises(ValueError):
        list(search(tmp_path, []))


def test_snippet_long_line_centred():
    text = "a" * 1000 + "NEEDLE" + "b" * 1000
    s = build_snippet(text, 1000, 1006)
    assert "NEEDLE" in s and len(s) <= 306 and s.startswith("...") and s.endswith("...")


def test_snippet_prefers_sentence():
    text = "First sentence here. " + "x" * 200 + ". The NEEDLE is found. " + "y" * 200
    start = text.index("NEEDLE")
    assert build_snippet(text, start, start + 6) == "The NEEDLE is found."


def test_one_result_per_location_with_merged_keywords(tmp_path):
    (tmp_path / "a.txt").write_text("alpha and beta\nbeta only\nnothing\nBETA alpha\n")
    results, stats = run(tmp_path, ["alpha", "beta"])
    assert [(r.location, r.keywords) for r in results] == [
        ("line 1", ("alpha", "beta")),
        ("line 2", ("beta",)),
        ("line 4", ("alpha", "beta")),
    ]
    assert stats.hits == 3


def test_merged_keywords_follow_chip_order(tmp_path):
    (tmp_path / "a.txt").write_text("alpha then beta\n")
    results, _ = run(tmp_path, ["beta", "alpha"])
    assert results[0].keywords == ("beta", "alpha")


def test_merged_cell_names_matching_cell(tree):
    import openpyxl

    wb = openpyxl.Workbook()
    wb.active["A1"] = "foo"
    wb.active["C1"] = "bar"
    wb.save(tree / "m.xlsx")
    res = [r for r in run(tree, ["bar", "foo"])[0] if r.path.endswith("m.xlsx")]
    assert len(res) == 1
    assert res[0].location == "Sheet 'Sheet', row 1, cell A1"
    assert res[0].keywords == ("bar", "foo")


def test_all_keywords_with_merge(tmp_path):
    (tmp_path / "both.txt").write_text("alpha beta\n")
    (tmp_path / "one.txt").write_text("alpha only\n")
    results, _ = run(tmp_path, ["alpha", "beta"], all_keywords=True)
    assert [(r.path.rsplit("/", 1)[1], r.keywords) for r in results] == [
        ("both.txt", ("alpha", "beta"))
    ]


def test_snippet_short_text_full(tmp_path):
    line = "a" * 400 + " needle " + "b" * 400
    (tmp_path / "a.txt").write_text(line + "\n")
    (r,) = run(tmp_path, ["needle"])[0]
    assert len(r.snippet) <= 306 and "needle" in r.snippet
    assert r.text == line


def test_text_capped_at_5000_with_ellipsis(tmp_path):
    (tmp_path / "a.txt").write_text("needle " + "z" * 20_000 + "\n")
    (r,) = run(tmp_path, ["needle"])[0]
    assert len(r.text) == 5000 and r.text.endswith("…") and r.text.startswith("needle z")
    (tmp_path / "a.txt").write_text("needle " + "z" * 100 + "\n")
    assert len(run(tmp_path, ["needle"])[0][0].text) == 107


def test_type_and_category_fields(tree):
    by_name = {r.path.rsplit("/", 1)[1]: r for r in run(tree, ["needle"])[0]}
    assert (by_name["book.xlsx"].ftype, by_name["book.xlsx"].category) == ("xlsx", "excel")
    assert (by_name["doc.pdf"].ftype, by_name["doc.pdf"].category) == ("pdf", "pdf")
    assert by_name["notes.txt"].category == "text"
    assert by_name["notes.txt"].disk_path == str(tree / "notes.txt")


def test_types_filter_counts_filtered_out(tree):
    results, stats = run(tree, ["needle"], types=frozenset({"excel", "csv"}))
    assert {r.path.rsplit("/", 1)[1] for r in results} == {"book.xlsx", "data.csv", "data.tsv"}
    assert stats.filtered_out == 5 and stats.skipped == [] and stats.files_scanned == 3


def test_types_other_catches_unknown_extension(tmp_path):
    (tmp_path / "a.weird").write_text("needle\n")
    (tmp_path / "b.txt").write_text("needle\n")
    results, _ = run(tmp_path, ["needle"], types=frozenset({"other"}))
    assert [r.path.rsplit("/", 1)[1] for r in results] == ["a.weird"]


def test_full_text_window_contains_late_match():
    from file_search.search import TEXT_MAX, cap_text

    text = "x" * 8000 + "NEEDLE" + "y" * 8000
    out = cap_text(text, 8000, 8006)
    assert "NEEDLE" in out and len(out) == TEXT_MAX
    assert out.startswith("\u2026") and out.endswith("\u2026")
    head = cap_text("NEEDLE" + "y" * 9000, 0, 6)
    assert head.startswith("NEEDLE") and head.endswith("\u2026") and len(head) == TEXT_MAX
    tail = cap_text("y" * 9000 + "NEEDLE", 9000, 9006)
    assert tail.endswith("NEEDLE") and tail.startswith("\u2026") and len(tail) == TEXT_MAX
    assert cap_text("short", 0, 1) == "short"


def test_full_text_in_result_is_centred_on_match(tmp_path):
    (tmp_path / "a.txt").write_text("x" * 9000 + " NEEDLE " + "y" * 100 + "\n")
    (res,) = list(search(tmp_path, ["needle"]))
    assert "NEEDLE" in res.text


def test_generic_error_is_not_counted_as_scanned(tmp_path, monkeypatch):
    import file_search.search as srch

    (tmp_path / "a.txt").write_text("needle")

    def boom(src, name):
        raise RuntimeError("bad")

    monkeypatch.setattr(srch, "extract", boom)
    stats = SearchStats()
    assert list(search(tmp_path, ["needle"], stats=stats)) == []
    assert stats.files_scanned == 0 and len(stats.skipped) == 1


def test_duplicate_keywords_collapse(tmp_path):
    (tmp_path / "a.txt").write_text("needle\n")
    (res,) = list(search(tmp_path, ["needle", "needle"]))
    assert res.keywords == ("needle",)


def test_paths_start_at_root_folder_name(tmp_path, monkeypatch):
    root = tmp_path / "reports"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "file.txt").write_text("a needle\n")
    (root / "a.zip").write_bytes(_zip({"inner.txt": b"needle"}))
    (root / "big.pdf").write_bytes(b"needle " * 100_000)
    stats = SearchStats()
    res = list(search(root, ["needle"], SearchOptions(max_size_mb=0.1), stats=stats))
    by = {r.path: r for r in res}
    top = by["/reports/sub/file.txt"]
    assert top.disk_path == str(root / "sub" / "file.txt")
    member = by["/reports/a.zip \u203a inner.txt"]
    assert member.disk_path == str(root / "a.zip")
    assert [p for p, _ in stats.skipped] == ["/reports/big.pdf"]
    assert str(tmp_path) not in "".join(r.path for r in res)

    monkeypatch.chdir(root)  # relative root "." still gives the folder name
    rel = {r.path for r in search(".", ["needle"])}
    assert "/reports/sub/file.txt" in rel
    assert {r.path for r in search("sub", ["needle"])} == {"/sub/file.txt"}


def _zip(members):
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in members.items():
            z.writestr(n, d)
    return buf.getvalue()


def test_text_and_csv_on_disk_have_no_size_limit(tmp_path):
    # Read line by line, so a 70 MB users.txt must not be skipped by the 50 MB limit.
    filler = "x" * 99 + "\n"
    (tmp_path / "users.txt").write_text(filler * 15_000 + "the needle line\n")  # ~1.5 MB
    (tmp_path / "dump.ndjson").write_text(filler * 15_000 + '{"u": "needle"}\n')
    (tmp_path / "rows.csv").write_text("a,b\n" + filler * 15_000 + "needle,1\n")
    (tmp_path / "big.xlsx").write_bytes(b"x" * 1_500_000)  # loaded whole: still limited
    results, stats = run(tmp_path, ["needle"], max_size_mb=1)
    found = {r.path.rsplit("/", 1)[1]: r.location for r in results}
    assert found == {
        "users.txt": "line 15001",
        "dump.ndjson": "line 15001",
        "rows.csv": found["rows.csv"],
    }
    assert stats.too_large == 1
    assert [p.rsplit("/", 1)[1] for p, _ in stats.skipped] == ["big.xlsx"]
