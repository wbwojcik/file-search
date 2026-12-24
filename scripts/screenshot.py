"""Dev helper: render the window to PNGs. Usage: screenshot.py FIXTURE_DIR OUT_PREFIX.

Writes OUT_PREFIX.png (3 chips, results sorted by file type, first row selected) and
OUT_PREFIX-idle.png. Put a .zip and an .xlsx in the fixture folder to see archive and Excel rows.
Set QT_QPA_PLATFORM=offscreen when there is no display.
"""

import sys

from PySide6.QtWidgets import QApplication

from file_search.gui import MainWindow, apply_theme

fixture, prefix = sys.argv[1], sys.argv[2]
app = QApplication(sys.argv)
apply_theme(app)
win = MainWindow(fixture)
win.show()
app.processEvents()
win.grab().save(f"{prefix}-idle.png")

for kw in ("def", "data"):
    win.entry.setText(kw)
    win.add_keywords()
win.sort_combo.setCurrentIndex(2)  # Sort by: File type
win.start()
win.wait_finished()
win.table.selectRow(0)
win.show_detail()
app.processEvents()
win.grab().save(f"{prefix}.png")
print("hits:", len(win.model.rows))
