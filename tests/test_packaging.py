"""Guards for the PyInstaller spec (it cannot be built on every OS in tests)."""

import re
from pathlib import Path

SPEC = Path(__file__).parent.parent / "packaging" / "file-search.spec"


def test_macos_app_is_not_background_only():
    # PyInstaller marks the bundle background-only by itself; then macOS gives the window no
    # keyboard focus and nothing can be typed. The spec must turn that off explicitly.
    assert re.search(r'"LSBackgroundOnly":\s*False', SPEC.read_text())
