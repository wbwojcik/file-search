#!/bin/sh
# Linux one-folder build -> dist/FileSearch/ and dist/file-search-linux.tar.gz
set -eu
cd "$(dirname "$0")/.."
uv sync --group build
uv run pyinstaller packaging/file-search.spec --noconfirm
tar -C dist -czf dist/file-search-linux.tar.gz FileSearch
echo "built: dist/FileSearch/FileSearch (GUI), dist/FileSearch/file-search-cli, dist/file-search-linux.tar.gz"
