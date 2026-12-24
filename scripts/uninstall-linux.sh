#!/bin/sh
# Remove what install-linux.sh installed. No sudo.
set -eu

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
ICONS="$DATA/icons/hicolor"
APPS="$DATA/applications"

command -v uv >/dev/null 2>&1 && { uv tool uninstall file-search || true; }

rm -f "$APPS/file-search.desktop"
for s in 16 32 48 64 128 256 512; do
    rm -f "$ICONS/${s}x${s}/apps/file-search.png" "$ICONS/${s}x${s}/apps"/file-search-*.png
done
rm -f "$ICONS/scalable/apps/file-search.svg" "$ICONS/scalable/apps"/file-search-*.svg

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "$ICONS" || true
fi
echo "File Search removed."
