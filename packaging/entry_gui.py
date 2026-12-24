"""PyInstaller entry point of the windowed app (GUI; `--cli` still works where a console exists)."""

import sys

from file_search.cli import main

if __name__ == "__main__":
    sys.exit(main())
