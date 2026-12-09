#!/bin/zsh
# Baut REBOUND für macOS auf Intel (x86_64) aus dem Quelltext und installiert es in .venv-intel.
#
# Warum: Die REBOUND-Pakete für macOS x86_64 (5.2.x) lassen sich nicht laden – „symbol not found …
# _reb_whfast512_corrector_step_gr0_n1“. integrator_whfast512.c schaltet die AVX512-Assemblerroutinen für
# jedes x86_64 ein, setup.py baut sie auf macOS aber nicht mit. Wir nehmen macOS vom AVX512-Zweig aus
# (WHFast512 meldet dann „nicht unterstützt“; die App benutzt es nicht).
#
# Aufruf (aus dem Projektordner, einmal nach dem Anlegen von .venv-intel):
#   tools/build_rebound_intel.sh
set -euo pipefail
cd "${0:A:h}/.."
PY=.venv-intel/bin/python
VERSION=$(.venv/bin/python -c "import rebound; print(rebound.__version__)")   # dieselbe wie auf Apple Silicon
WORK=build/rebound-intel
rm -rf build/rebound-intel
mkdir -p $WORK
arch -x86_64 $PY -m pip download -q --no-deps --no-binary :all: "rebound==$VERSION" -d $WORK
tar xzf $WORK/rebound-$VERSION.tar.gz -C $WORK
SRC=$WORK/rebound-$VERSION/src/integrator_whfast512.c
OLD='#if (defined(__i386__) || defined(__x86_64__) || defined(_M_AMD64)) && ((defined(__GNUC__) || defined(__clang__)) || !defined(_WIN32))'
grep -qF "$OLD" $SRC || { echo "integrator_whfast512.c hat sich geändert – Korrektur prüfen" >&2; exit 1; }
sed -i '' 's/^#if (defined(__i386__) || defined(__x86_64__) || defined(_M_AMD64)) \&\& /#if !defined(__APPLE__) \&\& (defined(__i386__) || defined(__x86_64__) || defined(_M_AMD64)) \&\& /' $SRC
arch -x86_64 $PY -m pip wheel -q --no-deps --no-build-isolation $WORK/rebound-$VERSION -w $WORK 2>/dev/null \
  || arch -x86_64 $PY -m pip wheel -q --no-deps $WORK/rebound-$VERSION -w $WORK
arch -x86_64 $PY -m pip install -q --force-reinstall --no-deps $WORK/rebound-$VERSION-*.whl
arch -x86_64 $PY -c "
import rebound
s = rebound.Simulation(); s.add(m=1); s.add(m=1e-3, a=1); s.integrator = 'ias15'; s.integrate(10)
print('REBOUND', rebound.__version__, 'für x86_64 ok')"
