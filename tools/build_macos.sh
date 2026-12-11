#!/bin/zsh
# Baut dist/Sonnensystem.app (und mit --dmg zusätzlich dist/Sonnensystem-<Version>.dmg).
# Mit --intel die Fassung für Intel-Macs: dist/intel/Sonnensystem.app, dist/Sonnensystem-<Version>-macos-intel.dmg,
# gebaut unter Rosetta.
# Gebaut wird in eigenen Umgebungen mit Python 3.13 und PySide6 6.9.3 (packaging/macos-constraints.txt) – neuere
# PySide6 sind für macOS 15 bzw. 26 gebaut. Anlegen (einmalig, mit uv):
#   uv python install cpython-3.13-macos-aarch64-none cpython-3.13-macos-x86_64-none
#   $(uv python find cpython-3.13-macos-aarch64-none) -m venv .venv-mac
#   arch -x86_64 $(uv python find cpython-3.13-macos-x86_64-none) -m venv .venv-intel
#   je: [arch -x86_64] .venv-…/bin/python -m pip install --only-binary :all: \
#         -c packaging/macos-constraints.txt -e ".[gui,bundle]"
#   für Intel danach: tools/build_rebound_intel.sh (REBOUND-Wheels für macOS x86_64 laden nicht)
# Das Skript prüft alle Programmdateien auf die Architektur, trägt das nötige macOS (größtes minos) als
# LSMinimumSystemVersion ein und startet einen Selbsttest (4 s rechnen, Bildschirmfoto).
set -euo pipefail
cd "${0:A:h}/.."
DMG=0 INTEL=0
for arg in "$@"; do
  case $arg in
    --dmg) DMG=1 ;;
    --intel) INTEL=1 ;;
    *) echo "unbekannte Option: $arg" >&2; exit 2 ;;
  esac
done
if (( INTEL )); then
  RUN=(arch -x86_64) PY=.venv-intel/bin/python DIST=dist/intel WORK=build/intel SUFFIX=-macos-intel ARCH=x86_64
else
  RUN=() PY=.venv-mac/bin/python DIST=dist WORK=build SUFFIX= ARCH=arm64
fi
[[ -x $PY ]] || { echo "$PY fehlt" >&2; exit 1; }
[[ -f packaging/Sonnensystem.icns ]] || $RUN $PY tools/make_icon.py
$RUN $PY tools/build_forces.py               # Zusatzkräfte in C (physics.py), Universal-Bibliothek
$RUN $PY -m PyInstaller --noconfirm --clean --log-level WARN --distpath $DIST --workpath $WORK packaging/sonnensystem.spec
APP=$DIST/Sonnensystem.app
echo "Größe: $(du -sh $APP | cut -f1)"
# Prüfen: jede Programmdatei läuft auf der Zielarchitektur; höchste nötige macOS-Version (minos)
MINOS=$($PY - "$APP" "$ARCH" <<'EOF'
import subprocess, sys
from pathlib import Path
app, arch = Path(sys.argv[1]), sys.argv[2]
bad, minos = [], (0,)
for f in app.rglob("*"):
    if not f.is_file() or f.is_symlink() or f.stat().st_size < 4096:
        continue
    with open(f, "rb") as fh:
        magic = fh.read(4)
    if magic not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
        continue
    archs = subprocess.run(["lipo", "-archs", str(f)], capture_output=True, text=True).stdout.split()
    if arch not in archs:
        bad.append(f"{f.relative_to(app)} ({' '.join(archs) or '?'})")
        continue
    cmd = None
    for line in subprocess.run(["otool", "-arch", arch, "-l", str(f)], capture_output=True, text=True).stdout.splitlines():
        w = line.split()
        if w[:1] == ["cmd"]:
            cmd = w[1]
        elif (cmd, w[:1]) in (("LC_BUILD_VERSION", ["minos"]), ("LC_VERSION_MIN_MACOSX", ["version"])):
            minos = max(minos, tuple(int(x) for x in w[1].split(".")))
if bad:
    sys.exit("nicht für " + arch + ":\n  " + "\n  ".join(bad[:20]))
v = ".".join(map(str, minos + (0,) * (2 - len(minos)))) if minos > (12,) else "12.0"
print(f"Architektur {arch}: alle Programmdateien ok; nötig ab macOS {v}", file=sys.stderr)
print(v)
EOF
)
plutil -replace LSMinimumSystemVersion -string "$MINOS" $APP/Contents/Info.plist
codesign --force --deep --sign - $APP 2>/dev/null          # ad hoc neu signieren (Info.plist geändert)
echo "LSMinimumSystemVersion: $MINOS"
SHOT=$(mktemp -d)/selftest.png
$RUN $APP/Contents/MacOS/Sonnensystem scenarios/jupiter_swingby.json --selftest "$SHOT"
if (( DMG )); then
  VERSION=$($PY -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")
  STAGE=$(mktemp -d)
  cp -R $APP "$STAGE/"
  ln -s /Applications "$STAGE/Programme"
  VOL="Sonnensystem $VERSION"; (( INTEL )) && VOL="$VOL Intel"
  hdiutil create -quiet -volname "$VOL" -srcfolder "$STAGE" -ov -format UDZO "dist/Sonnensystem-$VERSION$SUFFIX.dmg"
  OUTDMG="dist/Sonnensystem-$VERSION$SUFFIX.dmg"
  # Prüfen, bevor jemand es hochlädt: 0.16.0-Intel war einmal nur 3 KB groß (hdiutil ohne Fehlermeldung)
  SIZE=$(stat -f %z "$OUTDMG" 2>/dev/null || echo 0)
  if (( SIZE < 100000000 )) || ! hdiutil verify -quiet "$OUTDMG"; then
    echo "FEHLER: $OUTDMG unvollständig ($SIZE Bytes) oder beschädigt" >&2
    exit 1
  fi
  echo "DMG: dist/Sonnensystem-$VERSION$SUFFIX.dmg ($(du -h dist/Sonnensystem-$VERSION$SUFFIX.dmg | cut -f1))"
fi
