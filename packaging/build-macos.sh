#!/bin/sh
# macOS build (run on a Mac) -> dist/File Search.app and dist/FileSearch-<arch>.dmg (or .zip)
set -eu
cd "$(dirname "$0")/.."
uv sync --group build
uv run pyinstaller packaging/file-search.spec --noconfirm
arch=$(uname -m)
if command -v hdiutil >/dev/null 2>&1; then
    rm -f "dist/FileSearch-$arch.dmg"
    hdiutil create -volname "File Search" -srcfolder "dist/File Search.app" -ov -format UDZO \
        "dist/FileSearch-$arch.dmg"
    echo "built: dist/FileSearch-$arch.dmg"
else
    rm -f "dist/FileSearch-$arch.zip"
    ditto -c -k --keepParent "dist/File Search.app" "dist/FileSearch-$arch.zip"
    echo "built: dist/FileSearch-$arch.zip"
fi
