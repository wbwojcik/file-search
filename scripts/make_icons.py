"""Dev helper: render file_search/assets/icon.svg to PNGs, icon.ico and (if possible) icon.icns.

Usage: uv run python scripts/make_icons.py
Writes to file_search/assets/icons/. icon.icns is written directly (PNG-based ICNS) so no macOS
tools are needed; icon.iconset/ is also written in case you prefer `iconutil -c icns`.
"""

import os
import struct
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent / "file_search" / "assets"
SVG = ROOT / "icon.svg"
OUT = ROOT / "icons"
SIZES = (16, 32, 48, 64, 128, 256, 512)
ICO_SIZES = (16, 32, 48, 64, 128, 256)
# ICNS type codes for PNG payloads.
ICNS_TYPES = {16: b"icp4", 32: b"icp5", 64: b"icp6", 128: b"ic07", 256: b"ic08", 512: b"ic09"}


def render(renderer: QSvgRenderer, size: int) -> bytes:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p)
    p.end()
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba.data())


def write_ico(path: Path, pngs: dict[int, bytes]) -> None:
    sizes = [s for s in ICO_SIZES]
    head = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, data = b"", b""
    for s in sizes:
        png = pngs[s]
        entries += struct.pack(
            "<BBBBHHII", 0 if s >= 256 else s, 0 if s >= 256 else s, 0, 0, 1, 32, len(png), offset
        )
        data += png
        offset += len(png)
    path.write_bytes(head + entries + data)


def write_icns(path: Path, pngs: dict[int, bytes]) -> None:
    chunks = b"".join(
        t + struct.pack(">I", 8 + len(pngs[s])) + pngs[s] for s, t in ICNS_TYPES.items()
    )
    path.write_bytes(b"icns" + struct.pack(">I", 8 + len(chunks)) + chunks)


def main() -> None:
    app = QGuiApplication([])
    renderer = QSvgRenderer(str(SVG))
    if not renderer.isValid():
        raise SystemExit(f"cannot load {SVG}")
    OUT.mkdir(parents=True, exist_ok=True)
    pngs = {s: render(renderer, s) for s in SIZES}
    for s, data in pngs.items():
        (OUT / f"icon-{s}.png").write_bytes(data)
    write_ico(OUT / "icon.ico", pngs)
    write_icns(OUT / "icon.icns", pngs)
    # iconset layout for `iconutil -c icns icon.iconset` on a Mac.
    iconset = OUT / "icon.iconset"
    iconset.mkdir(exist_ok=True)
    for base in (16, 32, 128, 256, 512):
        (iconset / f"icon_{base}x{base}.png").write_bytes(pngs[base])
        (iconset / f"icon_{base}x{base}@2x.png").write_bytes(render(renderer, base * 2))
    del app
    print(f"wrote icons to {OUT}")


if __name__ == "__main__":
    main()
