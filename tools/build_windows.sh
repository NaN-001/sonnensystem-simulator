#!/usr/bin/env bash
# Baut das Windows-Paket (nur unter Windows mit Git-Bash; vom Mac aus über GitHub Actions,
# .github/workflows/windows.yml):
#   dist/Sonnensystem/                                       Programmordner (PyInstaller)
#   dist/Sonnensystem-<Version>-windows-x64.zip              Ordner zum Entpacken (ohne Installation)
#   dist/Sonnensystem-<Version>-windows-x64-setup.exe        Installer (Inno Setup 6)
# Nach dem Bauen startet ein Selbsttest das fertige Programm (dist/selftest-windows.png, Ausgabe in
# dist/selftest-windows.png.log, weil ein Fensterprogramm keine Konsole hat).
# Voraussetzung: Python mit den Extras gui und bundle, 7-Zip und Inno Setup 6 (ISCC.exe).
# Interpreter über PYTHON=… wählbar (Standard python). --ohne-installer: nur zip.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python}
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) ;; *) echo "build_windows.sh läuft nur unter Windows (Git-Bash)." >&2; exit 1;; esac
VERSION=$($PY -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")

$PY tools/build_forces.py                    # Zusatzkräfte in C (physics.py)
$PY -m PyInstaller --noconfirm --clean --log-level WARN --distpath dist --workpath build packaging/sonnensystem.spec
APP=dist/Sonnensystem
cp LICENSE COPYRIGHT packaging/windows/LIESMICH.txt "$APP/"
echo "Größe Programmordner: $(du -sh $APP | cut -f1)"

# Selbsttest: 4 s rechnen, Bildschirmfoto; Rückgabewert 0 = in Ordnung
PNG="$(cygpath -w "$PWD/dist/selftest-windows.png")"
status=0
timeout 300 "$APP/Sonnensystem.exe" scenarios/jupiter_swingby.json --selftest "$PNG" || status=$?
cat "dist/selftest-windows.png.log" 2>/dev/null || true
[[ $status == 0 ]] || { echo "Selbsttest fehlgeschlagen (Rückgabewert $status)" >&2; exit 1; }

NAME=Sonnensystem-$VERSION-windows-x64
STAGE=$(mktemp -d)
cp -a $APP "$STAGE/$NAME"
# sichtbar schon in der ZIP-Ansicht des Explorers: erst entpacken (sonst fehlt _internal)
cp "packaging/windows/ZUERST ENTPACKEN - EXTRACT FIRST.txt" "$STAGE/"
rm -f "dist/$NAME.zip"
(cd "$STAGE" && 7z a -tzip -mx=7 -bso0 "$OLDPWD/dist/$NAME.zip" "ZUERST ENTPACKEN - EXTRACT FIRST.txt" "$NAME")
rm -rf "$STAGE"
echo "zip: dist/$NAME.zip ($(du -h dist/$NAME.zip | cut -f1))"

[[ "${1:-}" == "--ohne-installer" ]] && exit 0

ISCC=${ISCC:-"/c/Program Files (x86)/Inno Setup 6/ISCC.exe"}
"$ISCC" //Q "//DAppVersion=$VERSION" "//DSourceDir=$(cygpath -w "$PWD/$APP")" \
  "//DOutputDir=$(cygpath -w "$PWD/dist")" packaging/windows/sonnensystem.iss
OUT=dist/$NAME-setup.exe
echo "Installer: $OUT ($(du -h $OUT | cut -f1))"
