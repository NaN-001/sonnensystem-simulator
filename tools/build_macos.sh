#!/bin/zsh
# Baut dist/Sonnensystem.app (und mit --dmg zusätzlich dist/Sonnensystem-<Version>.dmg).
# Danach startet ein Selbsttest das fertige Bundle (4 s rechnen, Bildschirmfoto).
# Voraussetzung: .venv mit den Extras gui und bundle:  .venv/bin/pip install -e ".[gui,bundle]"
set -euo pipefail
cd "${0:A:h}/.."
PY=.venv/bin/python
[[ -f packaging/Sonnensystem.icns ]] || $PY tools/make_icon.py
$PY tools/build_forces.py                    # Zusatzkräfte in C (physics.py)
$PY -m PyInstaller --noconfirm --clean --log-level WARN --distpath dist --workpath build packaging/sonnensystem.spec
APP=dist/Sonnensystem.app
echo "Größe: $(du -sh $APP | cut -f1)"
SHOT=$(mktemp -d)/selftest.png
$APP/Contents/MacOS/Sonnensystem scenarios/jupiter_swingby.json --selftest "$SHOT"
if [[ "${1:-}" == "--dmg" ]]; then
  VERSION=$($PY -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")
  STAGE=$(mktemp -d)
  cp -R $APP "$STAGE/"
  ln -s /Applications "$STAGE/Programme"
  hdiutil create -quiet -volname "Sonnensystem $VERSION" -srcfolder "$STAGE" -ov -format UDZO "dist/Sonnensystem-$VERSION.dmg"
  echo "DMG: dist/Sonnensystem-$VERSION.dmg ($(du -h dist/Sonnensystem-$VERSION.dmg | cut -f1))"
fi
