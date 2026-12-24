import pytest

from file_search.filetypes import (
    ALL_TYPES,
    CATEGORIES,
    archive_kind,
    category_for_name,
    extension,
    parse_types,
    type_label,
)


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("a.txt", "text"),
        ("A.PY", "text"),
        ("a.csv", "csv"),
        ("a.tsv", "csv"),
        ("a.xlsx", "excel"),
        ("a.xls", "excel"),
        ("a.docx", "word"),
        ("a.pdf", "pdf"),
        ("a.pptx", "powerpoint"),
        ("a.eml", "email"),
        ("a.zip", "archive"),
        ("a.tar.gz", "archive"),
        ("a.tgz", "archive"),
        ("a.7z", "archive"),
        ("a.csv.gz", "archive"),
        ("a.rar", "archive"),
        ("a.weird", "other"),
        ("Makefile", "other"),
        (".bashrc", "other"),
    ],
)
def test_category_for_name(name, category):
    assert category_for_name(name) == category


def test_every_category_has_a_label():
    assert set(CATEGORIES) == ALL_TYPES
    assert len(set(CATEGORIES.values())) == len(CATEGORIES)


def test_archive_kind():
    assert archive_kind("x.tar.gz") == ("tar", "tar.gz")
    assert archive_kind("x.TBZ2") == ("tar", "tbz2")
    assert archive_kind("x.csv.xz") == ("gz", "xz")
    assert archive_kind("x.txt") is None


def test_extension_and_label():
    assert extension("dir.d/file.TXT") == "txt"
    assert extension("noext") == ""
    assert extension(".hidden") == ""
    assert type_label("a.xlsx") == "xlsx"
    assert type_label("a.csv", "zip") == "zip › csv"
    assert type_label("README") == "-"


def test_parse_types():
    assert parse_types("excel, CSV") == {"excel", "csv"}
    with pytest.raises(ValueError, match="nope"):
        parse_types("excel,nope")
    with pytest.raises(ValueError):
        parse_types(" , ")
