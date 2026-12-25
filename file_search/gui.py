"""PySide6 (Qt) window, dark blue. The search runs in a QThread; the UI polls its results."""

from __future__ import annotations

import csv
import html
import re
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QRect,
    QSize,
    QSortFilterProxyModel,
    Qt,
    QThread,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QPalette,
    QShortcut,
    QWindow,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QStyledItemDelegate,
    QTableView,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .filetypes import ALL_TYPES, CATEGORIES, category_order
from .keywords import KeywordList
from .markdown_export import to_markdown_table
from .search import Result, SearchOptions, SearchStats, compile_keywords, search

HEADINGS = ("File", "Type", "Location", "Keyword", "Match")
SORT_ROLE = int(Qt.ItemDataRole.UserRole) + 1
# "Sort by" choices -> table column (None = order found)
SORT_CHOICES: tuple[tuple[str, int | None], ...] = (
    ("Search order", None),
    ("File", 0),
    ("File type", 1),
    ("Keyword", 3),
    ("Location", 2),
)
_DIGITS = re.compile(r"\d+")
_SEP = "\x1f"


def natural_key(text: str) -> str:
    """Sort key as text so that 'line 2' sorts before 'line 10' (numbers zero-padded)."""
    return _DIGITS.sub(lambda m: m.group().zfill(12), text.lower())


BG = "#0f1b2d"
PANEL = "#16253d"
INPUT = "#0c1626"
BORDER = "#2a3d5c"
ACCENT = "#2f6fed"
ACCENT_HOVER = "#4c8dff"
DANGER = "#d64545"
DANGER_HOVER = "#e35d5d"
TEXT = "#e6edf7"
MUTED = "#a9bbd6"
SUBTLE = "#22385c"
SUBTLE_HOVER = "#2c4a78"
ROW_A = "#121f35"
ROW_B = "#172945"


def asset_path(*parts: str) -> Path:
    """Path of a bundled asset; works from source and from a PyInstaller build."""
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) / "file_search" if base else Path(__file__).parent
    return root.joinpath("assets", *parts)


CHECK_SVG = asset_path("check.svg").as_posix()

STYLESHEET = f"""
QWidget {{ color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 20pt; font-weight: bold; }}
QLabel#subtitle, QLabel#fieldlabel, QLabel#counter {{ color: {MUTED}; }}
QFrame#card {{ background: {PANEL}; border-radius: 8px; }}
QLineEdit {{
    background: {INPUT}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 6px 10px; selection-background-color: {ACCENT};
}}
QLineEdit:focus {{ border: 1px solid {ACCENT_HOVER}; }}
QPushButton {{
    background: {SUBTLE}; border: none; border-radius: 8px; padding: 7px 16px;
}}
QPushButton:hover {{ background: {SUBTLE_HOVER}; }}
QPushButton:disabled {{ background: #1a2a45; color: #6f84a6; }}
QPushButton#primary {{ background: {ACCENT}; font-weight: bold; padding: 10px 28px; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #243f78; color: #8da4cc; }}
QPushButton#danger {{ background: {DANGER}; padding: 10px 22px; }}
QPushButton#danger:hover {{ background: {DANGER_HOVER}; }}
QPushButton#danger:disabled {{ background: #3a2a3a; color: #8c7479; }}
QPushButton#link {{ background: transparent; color: {MUTED}; padding: 4px 10px; }}
QPushButton#link:hover {{ background: {SUBTLE}; color: {TEXT}; }}
QPushButton#segleft, QPushButton#segright {{
    background: {INPUT}; border: 1px solid {BORDER}; border-radius: 0; padding: 6px 16px;
}}
QPushButton#segleft:hover, QPushButton#segright:hover {{ background: {SUBTLE}; }}
QPushButton#segleft:checked, QPushButton#segright:checked {{
    background: {ACCENT}; border: 1px solid {ACCENT}; font-weight: bold;
}}
QPushButton#segleft {{ border-top-left-radius: 8px; border-bottom-left-radius: 8px; }}
QPushButton#segright {{ border-top-right-radius: 8px; border-bottom-right-radius: 8px; }}
QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border-radius: 4px; border: 1px solid #6f87ad;
    background: {INPUT};
}}
QCheckBox::indicator:hover {{ border: 1px solid {ACCENT_HOVER}; }}
QCheckBox::indicator:checked {{
    background: {ACCENT}; border: 1px solid {ACCENT}; image: url({CHECK_SVG});
}}
QFrame#chip {{ background: {ACCENT}; border-radius: 13px; }}
QFrame#chip QLabel {{ color: white; }}
QToolButton#chipx {{
    background: transparent; color: white; border: none; border-radius: 9px;
    padding: 0 4px; font-weight: bold;
}}
QToolButton#chipx:hover {{ background: {ACCENT_HOVER}; }}
QTableView {{
    background: {ROW_A}; alternate-background-color: {ROW_B}; border: 1px solid {BORDER};
    border-radius: 8px; gridline-color: transparent;
    selection-background-color: {ACCENT}; selection-color: white;
}}
QTableView::item {{ padding: 3px 6px; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: {SUBTLE}; color: {TEXT}; border: none; padding: 7px 8px; font-weight: bold;
}}
QTextBrowser, QPlainTextEdit {{
    background: {INPUT}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px;
}}
QProgressBar {{ background: {INPUT}; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: {ACCENT_HOVER}; border-radius: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle {{ background: #35507a; border-radius: 5px; min-height: 28px; min-width: 28px; }}
QScrollBar::handle:hover {{ background: {ACCENT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}
QStatusBar {{ background: {BG}; color: {MUTED}; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
QMessageBox {{ background: {BG}; }}
"""


# Files that can run code, macros or load remote content when a desktop app opens them.
RISKY_SUFFIXES = frozenset(
    (".html", ".htm", ".xhtml", ".svg", ".xlsm", ".xlsb", ".docm", ".pptm")
    + (".eml", ".js", ".hta", ".lnk", ".desktop", ".sh")
)


def is_risky_file(path: str) -> bool:
    return Path(path).suffix.lower() in RISKY_SUFFIXES


def csv_safe(value: str) -> str:
    """Stop spreadsheet apps from running a hit that starts like a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def highlight_html(text: str, patterns: list) -> str:
    """HTML-escape `text` and wrap every pattern occurrence in a highlighted span."""
    spans: list[tuple[int, int]] = []
    for pat in patterns:
        try:
            spans += [(m.start(), m.end()) for m in pat.finditer(text) if m.end() > m.start()]
        except RecursionError:
            pass
    spans.sort()
    merged: list[list[int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    out, pos = [], 0
    for start, end in merged:
        out.append(html.escape(text[pos:start]))
        out.append(
            f'<span style="background-color:{ACCENT}; color:#ffffff;">'
            f"{html.escape(text[start:end])}</span>"
        )
        pos = end
    out.append(html.escape(text[pos:]))
    return "".join(out)


def colorref(color: str) -> int:
    """'#rrggbb' as a Windows COLORREF (0x00bbggrr)."""
    c = QColor(color)
    return c.red() | c.green() << 8 | c.blue() << 16


def style_title_bar(window: QWindow | None) -> None:
    """Paint the native title bar in the app's colors (Windows 11; a no-op elsewhere).

    The bar stays native, so snapping, resizing and the system buttons keep working. Windows 10
    rejects these attributes and keeps the plain dark bar that the dark color scheme gives it.
    """
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows" or window is None:
        return
    import ctypes
    from ctypes import wintypes

    set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    # DWMWA_BORDER_COLOR, DWMWA_CAPTION_COLOR, DWMWA_TEXT_COLOR
    for attribute, color in ((34, BORDER), (35, BG), (36, TEXT)):
        value = wintypes.DWORD(colorref(color))
        set_attribute(
            wintypes.HWND(int(window.winId())),
            wintypes.DWORD(attribute),
            ctypes.byref(value),
            wintypes.DWORD(ctypes.sizeof(value)),
        )


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)  # dark native title bars
    app.focusWindowChanged.connect(style_title_bar)  # dialogs and message boxes
    font = app.font()
    font.setPointSize(11)
    app.setFont(font)
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: BG,
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: INPUT,
        QPalette.ColorRole.AlternateBase: ROW_B,
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.Button: SUBTLE,
        QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.ToolTipBase: PANEL,
        QPalette.ColorRole.ToolTipText: TEXT,
        QPalette.ColorRole.Highlight: ACCENT,
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.PlaceholderText: "#7f93b3",
        QPalette.ColorRole.Link: ACCENT_HOVER,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(STYLESHEET)


# --- widgets -------------------------------------------------------------------------------
class FlowLayout(QLayout):
    """Lays items left to right and wraps onto new lines (Qt's flow layout example)."""

    def __init__(self, parent: QWidget | None = None, hspace: int = 8, vspace: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h, self._v = hspace, vspace
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._layout(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._layout(rect, apply=True)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _layout(self, rect: QRect, apply: bool) -> int:
        m = self.contentsMargins()
        area = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = area.x(), area.y(), 0
        for item in self._items:
            if item.widget() is not None and item.widget().isHidden():
                continue
            hint = item.sizeHint()
            if x > area.x() and x + hint.width() > area.right() + 1:
                x, y, line_h = area.x(), y + line_h + self._v, 0
            if apply:
                item.setGeometry(QRect(x, y, hint.width(), hint.height()))
            x += hint.width() + self._h
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


class ChipBar(QWidget):
    """Keyword pills ("keyword x") that wrap onto new lines, plus a "Clear all" button.

    The widget hides itself when it holds no chips, so it costs no vertical space.
    """

    def __init__(self, on_remove, on_clear) -> None:
        super().__init__()
        self.on_remove = on_remove
        self.flow = FlowLayout(self)
        self.clear_btn = QPushButton("Clear all")
        self.clear_btn.setObjectName("link")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(on_clear)
        self.chips: list[QFrame] = []
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.hide()

    def set_items(self, items: list[str]) -> None:
        for chip in self.chips:
            self.flow.removeWidget(chip)
            chip.deleteLater()
        self.chips = []
        self.flow.removeWidget(self.clear_btn)
        for kw in items:
            self.chips.append(self._make_chip(kw))
            self.flow.addWidget(self.chips[-1])
            self.chips[-1].show()
        if items:
            self.flow.addWidget(self.clear_btn)
            self.clear_btn.show()
        self.setVisible(bool(items))
        self.updateGeometry()

    def _make_chip(self, kw: str) -> QFrame:
        chip = QFrame()
        chip.setObjectName("chip")
        row = QHBoxLayout(chip)
        row.setContentsMargins(12, 3, 5, 3)
        row.setSpacing(4)
        label = QLabel(kw)
        label.setToolTip(kw)
        x = QToolButton()
        x.setObjectName("chipx")
        x.setText("×")
        x.setCursor(Qt.CursorShape.PointingHandCursor)
        x.setToolTip("Remove")
        x.clicked.connect(lambda _=False, k=kw: self.on_remove(k))
        row.addWidget(label)
        row.addWidget(x)
        return chip


class ResultsModel(QAbstractTableModel):
    """Search hits; rows are appended in batches (cheap for 100k rows)."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[Result] = []
        self._loc_keys: list[str] = []
        self._path_keys: list[str] = []
        self._keys: list[list[str | None]] = [[] for _ in HEADINGS]

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(HEADINGS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return HEADINGS[section]
        return None

    def sort_key(self, row: int, column: int) -> str:
        """Text key for sorting `column`; ties fall back to type, file, then natural location."""
        cache = self._keys[column]
        while len(cache) < len(self.rows):
            cache.append(None)
        key = cache[row]
        if key is None:
            key = cache[row] = self._build_key(row, column)
        return key

    def _build_key(self, row: int, column: int) -> str:
        r = self.rows[row]
        path, loc = self._path_keys[row], self._loc_keys[row]
        if column == 0:
            parts = (path, loc)
        elif column == 1:
            parts = (f"{category_order(r.category):02d}{_SEP}{r.ftype.lower()}", path, loc)
        elif column == 2:
            parts = (loc, f"{category_order(r.category):02d}{_SEP}{r.ftype.lower()}", path)
        elif column == 3:
            parts = (", ".join(r.keywords).lower(), path, loc)
        else:
            parts = (r.snippet.lower(), path, loc)
        return _SEP.join(parts)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if role == SORT_ROLE:
            return self.sort_key(index.row(), index.column())
        r = self.rows[index.row()]
        value = (r.path, r.ftype, r.location, ", ".join(r.keywords), r.snippet)[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return value
        if role == Qt.ItemDataRole.ToolTipRole:
            return r.path if index.column() == 0 else value
        return None

    def add_batch(self, batch: list[Result]) -> None:
        if not batch:
            return
        first = len(self.rows)
        self.beginInsertRows(QModelIndex(), first, first + len(batch) - 1)
        self.rows.extend(batch)
        self._loc_keys.extend(natural_key(r.location) for r in batch)
        self._path_keys.extend(natural_key(r.path) for r in batch)
        self.endInsertRows()

    def clear(self) -> None:
        self.beginResetModel()
        self.rows = []
        self._loc_keys = []
        self._path_keys = []
        self._keys = [[] for _ in HEADINGS]
        self.endResetModel()


class TypeBar(QWidget):
    """ "Search in:" row, one checkbox per file category plus All / None (wraps if narrow)."""

    def __init__(self) -> None:
        super().__init__()
        self.flow = FlowLayout(self, hspace=14, vspace=4)
        label = QLabel("Search in:")
        label.setObjectName("fieldlabel")
        self.flow.addWidget(label)
        self.boxes: dict[str, QCheckBox] = {}
        for key, text in CATEGORIES.items():
            box = QCheckBox(text.replace("&", "&&"))  # '&' would be a mnemonic
            box.setChecked(True)
            self.boxes[key] = box
            self.flow.addWidget(box)
        for text, state in (("All", True), ("None", False)):
            btn = QPushButton(text)
            btn.setObjectName("link")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("padding: 1px 10px;")  # keep the row as low as the checkboxes
            btn.clicked.connect(lambda _=False, st=state: self.set_all(st))
            self.flow.addWidget(btn)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def set_all(self, state: bool) -> None:
        for box in self.boxes.values():
            box.setChecked(state)

    def selected(self) -> frozenset[str]:
        return frozenset(k for k, box in self.boxes.items() if box.isChecked())


class MiddleElideDelegate(QStyledItemDelegate):
    """Elide long paths in the middle so the file name stays visible."""

    def initStyleOption(self, option, index) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        option.textElideMode = Qt.TextElideMode.ElideMiddle


class SearchThread(QThread):
    """Runs `search()`; the UI thread drains `take()` on a timer (no widget access here)."""

    def __init__(self, folder: str, keywords: list[str], opts: SearchOptions) -> None:
        super().__init__()
        self.folder, self.keywords, self.opts = folder, keywords, opts
        self.stop_event = threading.Event()
        self.stats = SearchStats()
        self.error: str | None = None
        self._lock = threading.Lock()
        self._pending: list[Result] = []

    def run(self) -> None:
        try:
            for res in search(self.folder, self.keywords, self.opts, self.stop_event, self.stats):
                with self._lock:
                    self._pending.append(res)
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc)

    def take(self) -> list[Result]:
        with self._lock:
            batch, self._pending = self._pending, []
        return batch


# --- main window ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    POLL_MS = 100

    def __init__(self, folder: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("File Search")
        self.resize(1200, 800)
        self.setMinimumSize(900, 600)
        self.kwlist = KeywordList()
        self.patterns: list = []
        self.thread: SearchThread | None = None
        self.stats = SearchStats()
        self.timer = QTimer(self)
        self.timer.setInterval(self.POLL_MS)
        self.timer.timeout.connect(self._poll)
        self._build(folder or str(Path.home()))
        self.statusBar().showMessage("Ready.")

    # layout
    def _build(self, folder: str) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 8)
        root.setSpacing(10)

        title = QLabel("File Search")
        title.setObjectName("title")
        sub = QLabel("Find keywords in text, Excel, Word, PDF, PowerPoint and mail files.")
        sub.setObjectName("subtitle")
        head = QVBoxLayout()
        head.setSpacing(0)
        head.addWidget(title)
        head.addWidget(sub)
        root.addLayout(head)

        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 14, 14, 14)
        cl.setSpacing(10)
        root.addWidget(card)

        # folder row
        self.folder_edit = QLineEdit(folder)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        cl.addLayout(self._row("Folder", self.folder_edit, browse))

        # keyword row
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("Type a keyword and press Enter…")
        self.entry.setClearButtonEnabled(True)
        self.entry.returnPressed.connect(self._on_enter)
        add = QPushButton("Add")
        add.clicked.connect(self.add_keywords)
        cl.addLayout(self._row("Keywords", self.entry, add))
        self.chipbar = ChipBar(self.remove_keyword, self.clear_keywords)
        cl.addWidget(self.chipbar)

        # options row
        opts = QHBoxLayout()
        opts.setSpacing(18)
        self.any_btn = QPushButton("Match ANY")
        self.all_btn = QPushButton("Match ALL")
        self.any_btn.setObjectName("segleft")
        self.all_btn.setObjectName("segright")
        for b in (self.any_btn, self.all_btn):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        bold = self.font()
        bold.setBold(True)
        width = QFontMetrics(bold).horizontalAdvance("Match ANY") + 44
        self.any_btn.setMinimumWidth(width)
        self.all_btn.setMinimumWidth(width)
        self.any_btn.setToolTip("A file hits if any keyword occurs in it")
        self.all_btn.setToolTip("A file qualifies only if every keyword occurs in it")
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_group.addButton(self.any_btn)
        self.mode_group.addButton(self.all_btn)
        self.any_btn.setChecked(True)
        seg = QHBoxLayout()
        seg.setSpacing(0)
        seg.addWidget(self.any_btn)
        seg.addWidget(self.all_btn)
        opts.addLayout(seg)
        self.checks = {
            "case_sensitive": QCheckBox("Case sensitive"),
            "whole_word": QCheckBox("Whole word"),
            "regex": QCheckBox("Regex"),
            "include_hidden": QCheckBox("Include hidden"),
        }
        for cb in self.checks.values():
            opts.addWidget(cb)
        opts.addStretch(1)
        cl.addLayout(opts)
        self.typebar = TypeBar()
        cl.addWidget(self.typebar)

        # action row
        act = QHBoxLayout()
        act.setSpacing(10)
        self.search_btn = QPushButton("Search")
        self.search_btn.setObjectName("primary")
        self.search_btn.setDefault(True)
        self.search_btn.clicked.connect(self.start)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("danger")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        pol = self.progress.sizePolicy()
        pol.setRetainSizeWhenHidden(True)
        self.progress.setSizePolicy(pol)
        self.progress.hide()
        self.counter = QLabel()
        self.counter.setObjectName("counter")
        self._set_counter(0, 0, 0)
        act.addWidget(self.search_btn)
        act.addWidget(self.stop_btn)
        act.addWidget(self.progress, 1)
        act.addWidget(self.counter)
        cl.addLayout(act)

        # results
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter results…")
        self.filter_edit.setClearButtonEnabled(True)
        self.sort_combo = QComboBox()
        for text, _col in SORT_CHOICES:
            self.sort_combo.addItem(text)
        self.sort_combo.setToolTip("Order of the rows (also used by the exports)")
        sort_label = QLabel("Sort by")
        sort_label.setObjectName("fieldlabel")
        frow = QHBoxLayout()
        frow.setSpacing(10)
        frow.addWidget(self.filter_edit, 1)
        frow.addWidget(sort_label)
        frow.addWidget(self.sort_combo)
        root.addLayout(frow)

        self.model = ResultsModel()
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setSortRole(SORT_ROLE)
        self.filter_edit.textChanged.connect(self.proxy.setFilterFixedString)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setShowGrid(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setItemDelegateForColumn(0, MiddleElideDelegate(self.table))
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(self.fontMetrics().height() + 14)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        hh.setStretchLastSection(True)
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        em = self.fontMetrics().averageCharWidth()
        for col, chars in enumerate((38, 10, 24, 14)):
            self.table.setColumnWidth(col, chars * em)
        hh.sortIndicatorChanged.connect(self._sync_sort_combo)
        self.sort_combo.currentIndexChanged.connect(self._sort_chosen)
        self.table.doubleClicked.connect(lambda _i: self.open_file())
        self.table.selectionModel().currentRowChanged.connect(lambda *_: self.show_detail())

        self.detail = QTextBrowser()
        self.detail.setOpenLinks(False)
        self.detail.setPlaceholderText("Select a result to see the full text.")

        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.table)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        split.setSizes([420, 130])
        root.addWidget(split, 1)

        # buttons
        bar = QHBoxLayout()
        bar.setSpacing(8)
        for text, slot in (
            ("Copy path", self.copy_path),
            ("Open file", self.open_file),
            ("Open folder", self.open_folder),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            bar.addWidget(btn)
        bar.addStretch(1)
        skipped = QPushButton("Skipped files…")
        skipped.clicked.connect(self.show_skipped)
        export = QPushButton("Export CSV")
        export.clicked.connect(self.export_csv)
        export_md = QPushButton("Export MD")
        export_md.setToolTip("Save results as a Markdown table")
        export_md.clicked.connect(self.export_md)
        bar.addWidget(skipped)
        bar.addWidget(export)
        bar.addWidget(export_md)
        root.addLayout(bar)

        self.setStatusBar(QStatusBar())
        QShortcut("Ctrl+Return", self, activated=self.start)
        QShortcut("Ctrl+Enter", self, activated=self.start)
        QShortcut("Esc", self, activated=self.stop)
        self.entry.setFocus()

    def _row(self, label: str, edit: QLineEdit, button: QPushButton) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        lab = QLabel(label)
        lab.setObjectName("fieldlabel")
        lab.setFixedWidth(self.fontMetrics().horizontalAdvance("Keywords") + 12)
        row.addWidget(lab)
        row.addWidget(edit, 1)
        row.addWidget(button)
        button.setMinimumWidth(self.fontMetrics().horizontalAdvance("Browse…") + 40)
        return row

    # sorting
    def _sort_chosen(self, index: int) -> None:
        if index < 0:
            return
        col = SORT_CHOICES[index][1]
        if col is None:
            self.table.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
        else:
            self.table.sortByColumn(col, Qt.SortOrder.AscendingOrder)

    def _sync_sort_combo(self, column: int, _order=None) -> None:
        """Header click -> show the matching 'Sort by' entry (blank for the Match column)."""
        wanted = next((i for i, (_, c) in enumerate(SORT_CHOICES) if c == column), -1)
        if column < 0:
            wanted = 0
        self.sort_combo.blockSignals(True)
        self.sort_combo.setCurrentIndex(wanted)
        self.sort_combo.blockSignals(False)

    # keywords
    def _on_enter(self) -> None:
        if self.entry.text().strip() or not len(self.kwlist):
            self.add_keywords()
        else:
            self.start()

    def add_keywords(self) -> None:
        self.kwlist.add_text(self.entry.text())
        self.entry.clear()
        self._refresh_chips()

    def remove_keyword(self, keyword: str) -> None:
        self.kwlist.remove(keyword)
        self._refresh_chips()

    def clear_keywords(self) -> None:
        self.kwlist.clear()
        self._refresh_chips()

    def _refresh_chips(self) -> None:
        self.chipbar.set_items(self.kwlist.items)

    # actions
    def browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose a folder", self.folder_edit.text() or str(Path.home())
        )
        if chosen:
            self.folder_edit.setText(chosen)

    def _warn(self, message: str) -> None:
        QMessageBox.warning(self, "File search", message)

    def _search_options(self) -> SearchOptions:
        types = self.typebar.selected()
        return SearchOptions(
            types=None if types == ALL_TYPES else types,
            all_keywords=self.all_btn.isChecked(),
            **{name: cb.isChecked() for name, cb in self.checks.items()},
        )

    def is_running(self) -> bool:
        return self.thread is not None and self.thread.isRunning()

    def start(self) -> None:
        if self.is_running():
            return
        self.add_keywords()  # text still in the entry becomes a chip first
        kws = self.kwlist.items
        opts = self._search_options()
        folder = self.folder_edit.text().strip()
        if not kws:
            return self._warn("Type at least one keyword.")
        if not Path(folder).is_dir():
            return self._warn("Pick an existing folder.")
        if not self.typebar.selected():
            return self._warn("Tick at least one file type under 'Search in'.")
        try:
            self.patterns = [p for _, p in compile_keywords(kws, opts)]
        except ValueError as exc:
            return self._warn(str(exc))
        self.model.clear()
        self.detail.clear()
        self.thread = SearchThread(folder, kws, opts)
        self.stats = self.thread.stats
        self.search_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.progress.setRange(0, 0)
        self.progress.show()
        self._set_counter(0, 0, 0)
        self.statusBar().showMessage("Searching…")
        self.thread.start()
        self.timer.start()

    def stop(self) -> None:
        if self.is_running():
            self.thread.stop_event.set()
            self.statusBar().showMessage("Stopping…")

    def _set_counter(self, files: int, hits: int, skipped: int) -> None:
        self.counter.setText(f"Files: {files} · Hits: {hits} · Skipped: {skipped}")

    def _poll(self) -> None:
        th = self.thread
        if th is None:
            return
        finished = th.isFinished()
        self.model.add_batch(th.take())
        s = self.stats
        self._set_counter(s.files_scanned, len(self.model.rows), len(s.skipped))
        if not finished:
            return
        self.model.add_batch(th.take())  # anything produced just before the thread ended
        self.timer.stop()
        self.progress.hide()
        self.progress.setRange(0, 1)
        self.search_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self._set_counter(s.files_scanned, len(self.model.rows), len(s.skipped))
        if th.error:
            self._warn(th.error)
        stopped = th.stop_event.is_set()
        extra = f", {s.filtered_out} filtered out" if s.filtered_out else ""
        extra += " (result limit reached)" if s.truncated else ""
        self.statusBar().showMessage(
            f"{'Stopped' if stopped else 'Done'}: {s.files_scanned} files scanned, "
            f"{len(self.model.rows)} hits, {len(s.skipped)} skipped{extra}"
        )

    def wait_finished(self, timeout: float = 30.0) -> bool:
        """Pump the event loop until the running search ended (used by tests and screenshots)."""
        deadline = time.monotonic() + timeout
        while self.is_running() or self.timer.isActive():
            QApplication.processEvents()
            if time.monotonic() > deadline:
                return False
            time.sleep(0.01)
        return True

    # selection
    def _selected(self) -> Result | None:
        idx = self.table.currentIndex()
        if not idx.isValid():
            return None
        return self.model.rows[self.proxy.mapToSource(idx).row()]

    def show_detail(self) -> None:
        r = self._selected()
        if not r:
            return
        body = highlight_html(r.text or r.snippet, self.patterns)
        self.detail.setHtml(
            f'<div style="font-weight:bold;">{html.escape(r.path)}</div>'
            f'<div style="color:{MUTED};">{html.escape(r.location)}</div>'
            f'<div style="margin-top:8px; white-space:pre-wrap;">{body}</div>'
        )

    def open_file(self) -> None:
        r = self._selected()
        if r and self._confirm_open(r.disk_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(r.disk_path))

    def _confirm_open(self, path: str) -> bool:
        """Ask before opening a file type that may run macros or load remote content."""
        if not is_risky_file(path):
            return True
        answer = QMessageBox.question(
            self,
            "Open file",
            "This file came from untrusted data and may run macros or load remote content. "
            "Open anyway?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def open_folder(self) -> None:
        r = self._selected()
        if r:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(r.disk_path).parent)))

    def copy_path(self) -> None:
        r = self._selected()
        if r:
            QGuiApplication.clipboard().setText(r.path)
            self.statusBar().showMessage("Path copied.", 3000)

    def show_skipped(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Skipped files")
        dlg.resize(900, 420)
        lay = QVBoxLayout(dlg)
        box = QPlainTextEdit()
        box.setReadOnly(True)
        box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        box.setPlainText(
            "\n".join(f"{p}  —  {reason}" for p, reason in self.stats.skipped)
            or "No files were skipped."
        )
        lay.addWidget(box)
        dlg.exec()

    def export_csv(self) -> None:
        if not self.model.rows:
            QMessageBox.information(self, "File search", "No results to export.")
            return
        target, _ = QFileDialog.getSaveFileName(
            self, "Export CSV", "search_results.csv", "CSV (*.csv)"
        )
        if target:
            self.export_csv_to(target)

    def export_csv_to(self, target: str) -> int:
        """Write the rows currently shown (filter and sort order applied); return the count."""
        rows = self.shown_rows()
        with open(target, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow([h.lower() for h in HEADINGS])
            for row in rows:
                w.writerow([csv_safe(x) for x in row])
        self.statusBar().showMessage(f"Exported {len(rows)} rows to {target}")
        return len(rows)

    def shown_rows(self) -> list[list[str]]:
        """Rows currently shown (filter and sort applied): File, Type, Location, Keyword, Match.

        Keyword lists every keyword found at that location; Match is the full text (capped).
        """
        out = []
        for row in range(self.proxy.rowCount()):
            r = self.model.rows[self.proxy.mapToSource(self.proxy.index(row, 0)).row()]
            out.append([r.path, r.ftype, r.location, ", ".join(r.keywords), r.text or r.snippet])
        return out

    def export_md(self) -> None:
        if not self.model.rows:
            QMessageBox.information(self, "File search", "No results to export.")
            return
        target, _ = QFileDialog.getSaveFileName(
            self, "Export MD", "file-search-results.md", "Markdown (*.md)"
        )
        if target:
            if not target.lower().endswith(".md"):
                target += ".md"
            self.export_md_to(target)

    def export_md_to(self, target: str) -> int:
        rows = self.shown_rows()
        text = to_markdown_table(list(HEADINGS), rows)
        with open(target, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.statusBar().showMessage(f"Exported {len(rows)} rows to {target}")
        return len(rows)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        style_title_bar(self.windowHandle())

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.is_running():
            self.thread.stop_event.set()
            self.thread.wait(3000)
        super().closeEvent(event)


def run_gui(folder: str | None = None) -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("File Search")
    app.setApplicationDisplayName("File Search")
    app.setDesktopFileName("file-search")
    icon_path = asset_path("icon.svg")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    apply_theme(app)
    win = MainWindow(folder)
    win.show()
    app.exec()
