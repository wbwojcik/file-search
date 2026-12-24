#!/bin/sh
# Install File Search for the current user: command in ~/.local/bin, icons, app-menu entry.
# No sudo. Needs uv (https://docs.astral.sh/uv/).
set -eu

TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin/file-search"
ICONS="$DATA/icons/hicolor"
APPS="$DATA/applications"
SRC="$TOOL_DIR/file_search/assets"

command -v uv >/dev/null 2>&1 || { echo "uv not found; install it first." >&2; exit 1; }

uv tool install --reinstall "$TOOL_DIR"

# The icon name carries a hash of icon.svg: GNOME caches icons by name, so a new
# icon needs a new name to show up without logging out.
ICON_NAME="file-search-$(sha256sum "$SRC/icon.svg" | cut -c1-8)"
rm -f "$ICONS"/*/apps/file-search.png "$ICONS"/*/apps/file-search-*.png \
    "$ICONS"/scalable/apps/file-search.svg "$ICONS"/scalable/apps/file-search-*.svg

for s in 16 32 48 64 128 256 512; do
    mkdir -p "$ICONS/${s}x${s}/apps"
    cp "$SRC/icons/icon-$s.png" "$ICONS/${s}x${s}/apps/$ICON_NAME.png"
done
mkdir -p "$ICONS/scalable/apps" "$APPS"
cp "$SRC/icon.svg" "$ICONS/scalable/apps/$ICON_NAME.svg"

cat > "$APPS/file-search.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=File Search
Comment=Search keywords in many file types and see exactly where they are
Exec=$BIN
Icon=$ICON_NAME
Terminal=false
Categories=Utility;FileTools;
Keywords=search;grep;find;keyword;
StartupWMClass=file-search
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "$ICONS" || true
fi

echo "Installed:"
echo "  command : $BIN"
echo "  menu    : $APPS/file-search.desktop"
echo "  icons   : $ICONS/<size>x<size>/apps/$ICON_NAME.png and scalable/apps/$ICON_NAME.svg"
echo "Find 'File Search' in the app menu (log out/in if it does not show up yet)."
