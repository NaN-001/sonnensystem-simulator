#!/bin/sh
# Installiert Sonnensystem für den angemeldeten Benutzer (ohne root):
#   Programm → ~/.local/opt/sonnensystem, Startmenü-Eintrag und Symbol unter ~/.local/share.
# Aufruf im entpackten Ordner:  ./install.sh        Entfernen:  ./install.sh --entfernen
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
TARGET=$HOME/.local/opt/sonnensystem
DESKTOP=$DATA/applications/sonnensystem.desktop
ICON=$DATA/icons/hicolor/256x256/apps/sonnensystem.png

refresh() {
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$DATA/applications" || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "$DATA/icons/hicolor" || true
}

if [ "${1:-}" = "--entfernen" ] || [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$TARGET" "$DESKTOP" "$ICON"
    [ -L "$HOME/.local/bin/sonnensystem" ] && rm -f "$HOME/.local/bin/sonnensystem"
    refresh
    echo "Sonnensystem entfernt."
    exit 0
fi

[ -x "$HERE/Sonnensystem" ] || { echo "Fehler: $HERE/Sonnensystem fehlt – im entpackten Ordner aufrufen." >&2; exit 1; }
mkdir -p "$TARGET" "$DATA/applications" "$(dirname "$ICON")" "$HOME/.local/bin"
if [ "$HERE" != "$TARGET" ]; then
    rm -rf "$TARGET"
    mkdir -p "$TARGET"
    cp -R "$HERE/." "$TARGET/"
fi
cp "$HERE/sonnensystem.png" "$ICON"
sed "s|^Exec=Sonnensystem|Exec=\"$TARGET/Sonnensystem\"|" "$HERE/sonnensystem.desktop" > "$DESKTOP"
ln -sf "$TARGET/Sonnensystem" "$HOME/.local/bin/sonnensystem"
refresh
echo "Sonnensystem installiert nach $TARGET"
echo "Start: über das Anwendungsmenü oder im Terminal mit „sonnensystem“ (falls ~/.local/bin im PATH ist)."
