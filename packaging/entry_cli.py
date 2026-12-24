"""PyInstaller entry point of the console exe: always the headless search (`--cli` implied)."""

import sys

from file_search.cli import main

if __name__ == "__main__":
    args = sys.argv[1:]
    sys.exit(main(args if "--cli" in args else ["--cli", *args]))
