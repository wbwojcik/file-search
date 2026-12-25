import csv
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from file_search import gui  # noqa: E402
from file_search.gui import MainWindow, apply_theme, highlight_html  # noqa: E402
from file_search.search import Result, SearchOptions, compile_keywords  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    apply_theme(a)
    return a


@pytest.fixture
def win(app, tree):
    w = MainWindow(str(tree))
    w.show()
    yield w
    w.close()


def test_window_builds_idle(win):
    assert win.windowTitle() == "File Search"
    assert not win.progress.isVisible()
    assert not win.stop_btn.isEnabled()
    assert not win.chipbar.isVisible()


def test_title_bar_color(win):
    assert gui.colorref("#0f1b2d") == 0x2D1B0F  # Windows wants blue-green-red
    gui.style_title_bar(None)
    gui.style_title_bar(win.windowHandle())  # no-op without the native Windows platform


def test_chips_add_remove_clear(win):
    win.entry.setText('alpha, "two words" alpha')
    win.add_keywords()
    assert win.kwlist.items == ["alpha", "two words"]
    assert win.chipbar.isVisible() and len(win.chipbar.chips) == 2
    win.remove_keyword("alpha")
    assert win.kwlist.items == ["two words"]
    win.clear_keywords()
    assert not win.chipbar.isVisible()


def test_search_fills_model(win):
    win.entry.setText("needle")  # leftover text becomes a chip on Search
    win.start()
    assert win.wait_finished()
    assert win.kwlist.items == ["needle"]
    assert len(win.model.rows) >= 7
    assert win.search_btn.isEnabled() and not win.progress.isVisible()
    win.table.selectRow(0)
    win.show_detail()
    assert "needle" in win.detail.toPlainText().lower()


def test_filter_and_csv_export(win, tmp_path):
    win.entry.setText("needle")
    win.start()
    assert win.wait_finished()
    win.filter_edit.setText("data.csv")
    out = tmp_path / "out.csv"
    n = win.export_csv_to(str(out))
    rows = list(csv.reader(out.open(encoding="utf-8")))
    assert n == len(rows) - 1 >= 1
    assert all(r[0].endswith(".csv") for r in rows[1:])
    assert rows[0] == ["file", "type", "location", "keyword", "match"]
    assert all(r[1] == "csv" for r in rows[1:])


def test_csv_formula_prefix(win, tmp_path):
    win.model.add_batch([Result("/x/a.txt", "line 1", "=1+1", ("k",), "=1+1", "txt", "text")])
    out = tmp_path / "o.csv"
    win.export_csv_to(str(out))
    assert list(csv.reader(out.open()))[1][4] == "'=1+1"


def test_highlight_html_escapes():
    pats = [p for _, p in compile_keywords(["b"], SearchOptions())]
    out = highlight_html("<a>B & b", pats)
    assert "&lt;a&gt;" in out and out.count("<span") == 2 and "&amp;" in out


def test_md_export(win, tmp_path):
    win.entry.setText("needle")
    win.start()
    assert win.wait_finished()
    win.filter_edit.setText("data.csv")
    out = tmp_path / "out.md"
    n = win.export_md_to(str(out))
    lines = out.read_text(encoding="utf-8").splitlines()
    assert n >= 1 and len(lines) == n + 2
    assert lines[1] == "|--|--|--|--|--|"
    assert all(ln.startswith("|") and ln.endswith("|") for ln in lines)


def _fill(win, kws):
    for kw in kws:
        win.entry.setText(kw)
        win.add_keywords()
    win.start()
    assert win.wait_finished()


def test_type_checkboxes_filter_search(win):
    win.typebar.set_all(False)
    win.typebar.boxes["excel"].setChecked(True)
    win.typebar.boxes["csv"].setChecked(True)
    _fill(win, ["needle"])
    assert {r.category for r in win.model.rows} == {"excel", "csv"}
    assert win.stats.filtered_out >= 4 and win.stats.skipped == []
    assert "filtered out" in win.statusBar().currentMessage()
    win.typebar.set_all(True)
    assert win._search_options().types is None
    win.typebar.set_all(False)
    assert win._search_options().types == frozenset()


def test_no_type_selected_warns(win, monkeypatch):
    warned = []
    monkeypatch.setattr(win, "_warn", warned.append)
    win.typebar.set_all(False)
    win.entry.setText("needle")
    win.start()
    assert len(warned) == 1 and not win.is_running()


def test_columns_and_merged_keywords(win):
    _fill(win, ["needle", "first"])
    assert [win.model.headerData(i, Qt.Orientation.Horizontal) for i in range(5)] == [
        "File", "Type", "Location", "Keyword", "Match",
    ]  # fmt: skip
    notes = [r for r in win.model.rows if r.path.endswith("notes.txt")]
    assert [(r.location, r.keywords) for r in notes] == [
        ("line 1", ("first",)),
        ("line 2", ("needle",)),
    ]


def test_sort_combo_orders_rows(win, tmp_path):
    win.model.add_batch(
        [
            Result("/b/z.txt", "line 10", "s", ("k",), "s", "txt", "text"),
            Result("/a/y.xlsx", "Sheet 'S', row 2", "s", ("k",), "s", "xlsx", "excel"),
            Result("/b/z.txt", "line 2", "s", ("a", "k"), "s", "txt", "text"),
            Result("/c/x.csv", "row 1", "s", ("k",), "s", "csv", "csv"),
        ]
    )

    def shown(col):
        return [win.proxy.index(i, col).data() for i in range(win.proxy.rowCount())]

    win.sort_combo.setCurrentIndex(2)  # File type: text, csv, excel order of categories
    assert shown(1) == ["txt", "txt", "csv", "xlsx"]
    assert shown(2)[:2] == ["line 2", "line 10"]  # natural location order
    win.sort_combo.setCurrentIndex(1)  # File
    assert shown(0) == ["/a/y.xlsx", "/b/z.txt", "/b/z.txt", "/c/x.csv"]
    win.sort_combo.setCurrentIndex(4)  # Location
    assert shown(2)[:2] == ["line 2", "line 10"]
    win.sort_combo.setCurrentIndex(3)  # Keyword
    assert shown(3)[0] == "a, k"
    win.sort_combo.setCurrentIndex(0)  # search order
    assert shown(2) == ["line 10", "Sheet 'S', row 2", "line 2", "row 1"]
    win.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)  # header click keeps working
    assert win.sort_combo.currentIndex() == 1
    out = tmp_path / "o.csv"
    win.export_csv_to(str(out))
    assert [r[0] for r in list(csv.reader(out.open()))[1:]][0] == "/a/y.xlsx"


def test_exports_follow_sort_and_have_type_and_full_text(win, tmp_path):
    long = "x" * 400 + " needle " + "y" * 400
    win.model.add_batch(
        [
            Result("/z.txt", "line 1", "short", ("needle", "x"), long, "txt", "text"),
            Result("/a.txt", "line 1", "short", ("needle",), "other", "txt", "text"),
        ]
    )
    win.sort_combo.setCurrentIndex(1)
    out = tmp_path / "o.md"
    win.export_md_to(str(out))
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "|File |Type |Location |Keyword |Match |"
    assert lines[2].startswith("| /a.txt | txt | line 1 | needle |")
    assert lines[3].startswith("| /z.txt | txt | line 1 | needle, x | " + "x" * 400)
    assert long in win.shown_rows()[1]


def test_archive_row_opens_the_archive(win):
    r = Result(
        "/d/backup.zip \u203a a/b.txt",
        "line 1",
        "s",
        ("k",),
        "s",
        "zip \u203a txt",
        "text",
        "/d/backup.zip",
    )
    assert r.disk_path == "/d/backup.zip"
    assert Result("/d/a.txt", "l", "s", ("k",)).disk_path == "/d/a.txt"


def test_csv_formula_prefix_tab_and_cr():
    from file_search.gui import csv_safe

    assert csv_safe("\t=1") == "'\t=1"
    assert csv_safe("\r=1") == "'\r=1"
    assert csv_safe("plain") == "plain"


def test_natural_file_sort_and_location_tiebreak(win):
    win.model.add_batch(
        [
            Result("/d/part10.txt", "line 1", "s", ("k",), "s", "txt", "text"),
            Result("/d/part2.txt", "line 1", "s", ("k",), "s", "txt", "text"),
            Result("/d/b.xlsx", "line 1", "s", ("k",), "s", "xlsx", "excel"),
            Result("/d/a.csv", "line 1", "s", ("k",), "s", "csv", "csv"),
        ]
    )

    def shown(col):
        return [win.proxy.index(i, col).data() for i in range(win.proxy.rowCount())]

    win.sort_combo.setCurrentIndex(1)  # File
    assert shown(0) == ["/d/a.csv", "/d/b.xlsx", "/d/part2.txt", "/d/part10.txt"]
    win.sort_combo.setCurrentIndex(4)  # Location: equal, so type (category order), then file
    assert shown(0) == ["/d/part2.txt", "/d/part10.txt", "/d/a.csv", "/d/b.xlsx"]


def test_risky_file_asks_first(win, monkeypatch):
    import file_search.gui as gui

    assert all(gui.is_risky_file(f"/x/a{e}") for e in (".HTML", ".svg", ".xlsm", ".lnk", ".sh"))
    assert not gui.is_risky_file("/x/a.txt") and not gui.is_risky_file("/x/backup.zip")

    opened = []
    monkeypatch.setattr(gui.QDesktopServices, "openUrl", lambda url: opened.append(url))
    asked = []

    def answer(yes):
        def question(parent, title, text, buttons, default):
            asked.append((text, default))
            return gui.QMessageBox.StandardButton.Yes if yes else gui.QMessageBox.StandardButton.No

        return question

    monkeypatch.setattr(win, "_selected", lambda: Result("/x/page.html", "l", "s", ("k",)))
    monkeypatch.setattr(gui.QMessageBox, "question", answer(False))
    win.open_file()
    assert opened == [] and "untrusted" in asked[0][0]
    assert asked[0][1] == gui.QMessageBox.StandardButton.No
    monkeypatch.setattr(gui.QMessageBox, "question", answer(True))
    win.open_file()
    assert len(opened) == 1

    monkeypatch.setattr(win, "_selected", lambda: Result("/x/a.txt", "l", "s", ("k",)))
    asked.clear()
    win.open_file()
    assert asked == [] and len(opened) == 2


def test_exports_and_detail_have_no_full_root_path(win, tree, tmp_path):
    win.entry.setText("needle")
    win.start()
    assert win.wait_finished()
    out_csv, out_md = tmp_path / "o.csv", tmp_path / "o.md"
    win.export_csv_to(str(out_csv))
    win.export_md_to(str(out_md))
    for f in (out_csv, out_md):
        text = f.read_text(encoding="utf-8")
        assert str(tree) not in text and str(tree.parent) not in text
        assert f"/{tree.name}/notes.txt" in text
    win.table.selectRow(0)
    win.show_detail()
    assert str(tree.parent) not in win.detail.toPlainText()
    r = win._selected()
    assert r.disk_path.startswith(str(tree))  # Open file / Open folder keep the real path
    win.copy_path()
    from PySide6.QtGui import QGuiApplication

    assert QGuiApplication.clipboard().text() == r.path
