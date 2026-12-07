#!/usr/bin/env bash
# Baut das Linux-Paket (nur auf Linux; vom Mac aus über GitHub Actions, .github/workflows/linux.yml):
#   dist/Sonnensystem/                                   Programmordner (PyInstaller)
#   dist/Sonnensystem-<Version>-linux-x86_64.tar.gz      Ordner + install.sh + LIESMICH.txt
#   dist/Sonnensystem-<Version>-x86_64.AppImage          eine Datei, ausführbar machen und starten
# Danach startet ein Selbsttest das fertige Programm (ohne Bildschirm über xvfb-run).
# Voraussetzung: Python mit den Extras gui und bundle (pip install -e ".[gui,bundle]");
# Interpreter über PYTHON=… wählbar (Standard .venv/bin/python). --ohne-appimage: nur tar.gz.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-.venv/bin/python}
ARCH=$(uname -m)
[[ "$(uname -s)" == Linux ]] || { echo "build_linux.sh läuft nur unter Linux (auf dem Mac: GitHub Actions)." >&2; exit 1; }
VERSION=$($PY -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")

$PY tools/build_forces.py                    # Zusatzkräfte in C (physics.py)
$PY -m PyInstaller --noconfirm --clean --log-level WARN --distpath dist --workpath build packaging/sonnensystem.spec
APP=dist/Sonnensystem
echo "Größe Programmordner: $(du -sh $APP | cut -f1)"
# Systembibliotheken dürfen nicht im Paket liegen (siehe LINUX_SYSTEM_LIBS in packaging/sonnensystem.spec): Eine
# alte libstdc++ vom Bausystem lässt neuere Mesa-Treiber scheitern („Could not initialize GLX“).
BAD=$(ls $APP/_internal | grep -E '^lib(stdc\+\+|gcc_s|glib-2\.0|gio-2\.0|gobject-2\.0|expat|z|ffi|dbus-1|X11|xcb|xcb-glx|drm|GL|GLX|EGL)\.so' || true)
if [[ -n "$BAD" ]]; then echo "Systembibliotheken im Paket – bitte LINUX_SYSTEM_LIBS prüfen:" $BAD >&2; exit 1; fi

# Selbsttest: 4 s rechnen, Bildschirmfoto nach dist/selftest-linux.png
run() { if [[ -n "${DISPLAY:-}" ]]; then "$@"; else xvfb-run -a -s "-screen 0 1600x1000x24" "$@"; fi; }
run $APP/Sonnensystem scenarios/jupiter_swingby.json --selftest "$PWD/dist/selftest-linux.png"

# tar.gz: Programmordner mit Startmenü-Eintrag, Symbol, Installationsskript
NAME=Sonnensystem-$VERSION-linux-$ARCH
STAGE=$(mktemp -d)
cp -a $APP "$STAGE/$NAME"
cp packaging/linux/install.sh packaging/linux/LIESMICH.txt packaging/linux/sonnensystem.desktop LICENSE COPYRIGHT "$STAGE/$NAME/"
cp packaging/Sonnensystem-256.png "$STAGE/$NAME/sonnensystem.png"
chmod +x "$STAGE/$NAME/install.sh"
tar -C "$STAGE" -czf "dist/$NAME.tar.gz" "$NAME"
echo "tar.gz: dist/$NAME.tar.gz ($(du -h dist/$NAME.tar.gz | cut -f1))"

[[ "${1:-}" == "--ohne-appimage" ]] && exit 0

# AppImage: derselbe Ordner als AppDir; appimagetool wird bei Bedarf geladen
TOOL=build/appimagetool-$ARCH.AppImage
if [[ ! -x $TOOL ]]; then
  curl -fsSL -o $TOOL "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
  chmod +x $TOOL
fi
APPDIR=$STAGE/Sonnensystem.AppDir
cp -a $APP "$APPDIR"
cp packaging/linux/sonnensystem.desktop LICENSE COPYRIGHT "$APPDIR/"
cp packaging/Sonnensystem-256.png "$APPDIR/sonnensystem.png"
ln -s sonnensystem.png "$APPDIR/.DirIcon"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE=$(dirname "$(readlink -f "$0")")
exec "$HERE/Sonnensystem" "$@"
EOF
chmod +x "$APPDIR/AppRun"
OUT=dist/Sonnensystem-$VERSION-$ARCH.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=$ARCH $TOOL --no-appstream "$APPDIR" "$OUT"
echo "AppImage: $OUT ($(du -h $OUT | cut -f1))"
APPIMAGE_EXTRACT_AND_RUN=1 run "$OUT" --selftest "$PWD/dist/selftest-appimage.png"
rm -rf "$STAGE"
