# PyInstaller-Spezifikation für die eigenständige App.
# macOS: App-Bundle „Sonnensystem.app“ – bauen mit tools/build_macos.sh
# Linux: Programmordner dist/Sonnensystem/ – bauen mit tools/build_linux.sh (auf Linux, z. B. in GitHub Actions)
# Windows: Programmordner dist/Sonnensystem/ – bauen mit tools/build_windows.sh (GitHub Actions, Git-Bash)
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
MACOS = sys.platform == "darwin"
WINDOWS = sys.platform == "win32"
import platform  # noqa: E402
MAC_ARCH = "x86_64" if platform.machine() == "x86_64" else "arm64"   # Intel-Fassung: mit .venv-intel unter Rosetta bauen
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

datas = [(str(ROOT / "data"), "data"), (str(ROOT / "scenarios"), "scenarios"),
         (str(ROOT / "packaging" / "Sonnensystem.png"), "packaging"),      # Symbol für „Über Sonnensystem“
         (str(ROOT / "src" / "sonnensystem_app" / "locale"), "sonnensystem_app/locale"),   # Übersetzungen
         (str(ROOT / "src" / "sonnensystem_app" / "texts"), "sonnensystem_app/texts"),     # Steckbriefe, Glossar
         (str(ROOT / "src" / "sonnensystem_app" / "fonts"), "sonnensystem_app/fonts"),     # Planetensymbole
         (str(ROOT / "LICENSE"), "."), (str(ROOT / "COPYRIGHT"), ".")]                       # Lizenz (GPL-3.0+)
binaries = []
# Zusatzkräfte (Relativität, Abplattung) in C – vorher mit tools/build_forces.py übersetzen
_FORCES = ROOT / "src" / "nbody_core" / ("_forces" + {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so"))
if not _FORCES.is_file():
    raise SystemExit(f"{_FORCES.name} fehlt – erst tools/build_forces.py ausführen")
binaries.append((str(_FORCES), "nbody_core"))
hiddenimports = collect_submodules("nbody_core") + collect_submodules("sonnensystem_app")
# REBOUND lädt seine C-Bibliothek per ctypes; sie liegt als Top-Level-Modul „librebound“ neben dem
# Paket und wird über importlib.util.find_spec gesucht – PyInstaller erkennt das nicht von selbst
hiddenimports += ["librebound"]
for pkg in ("rebound",):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# VTK: PyInstaller sammelt statisch alle ≈ 150 VTK-Module ein (≈ 500 MB). pyvista greift auf VTK nur
# über seine Tabelle in pyvista/_vtk.py zu (Modul → Klassen, per Name nachgeladen); die App selbst
# importiert nur vtkCommonMath und vtkRenderingCore. Behalten: genau diese Module, alle übrigen
# ausschließen. Zur Laufzeit gemessen (python -X importtime, Selbsttest) sind es gut 20.
import vtkmodules
import pyvista._vtk as _pv_vtk

VTK_KEEP = {"CommonMath", "RenderingCore", "RenderingContextOpenGL2", "CommonSystem", "CommonMisc",
            "FiltersPython", "ImagingMath", "RenderingHyperTreeGrid", "ViewsCore", "IOCore"}
for _table in ("_CORE_MODULES", "_PLOTTING_MODULES", "_OPENGL_MODULES"):
    VTK_KEEP |= {m[3:] for m in getattr(_pv_vtk, _table, {}) if m.startswith("vtk")}
VTK_EXCLUDES = sorted(
    {f"vtkmodules.{f.name.split('.')[0]}" for f in Path(vtkmodules.__file__).parent.glob("vtk*.*")
     if f.suffix in (".so", ".pyd") and f.name.split(".")[0][3:] not in VTK_KEEP})   # .pyd: Windows
hiddenimports += [f"vtkmodules.vtk{m}" for m in sorted(VTK_KEEP)]   # pyvista lädt sie nur per Name

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "IPython", "jupyter", "jupyterlab", "notebook", "ipykernel", "pytest", "pytest_cov", "coverage",
              "mypy", "mypyc",   # Code-Prüfer: sonst lädt pyvista sein mypy-Plugin, unvollständig gepackt → Absturz
              "PyQt5", "PyQt6", "PySide2", "astroquery", "sphinx", "vtk", "vtkmodules.all"] + VTK_EXCLUDES,
    noarchive=False,
)
# Linux: Systembibliotheken, die jeder Desktop hat und die der Grafiktreiber (Mesa) selbst mitbenutzt, NICHT
# mitliefern. Sonst lädt das Programm zuerst die alten Kopien vom Bausystem (Ubuntu 22.04), und ein neueres
# Mesa scheitert daran – Rückmeldung 2026-12-07, Ubuntu 24.04 mit Mesa 25.2: libstdc++ von 22.04 kennt nur
# GLIBCXX_3.4.30 → Intel-Treiber lädt nicht → „Could not initialize GLX“, Absturz. Da wir auf dem ältesten
# unterstützten System bauen, sind die Versionen auf dem Zielrechner immer mindestens so neu. Die xcb-util-
# Bibliotheken (xcb-cursor, -icccm, -image, -keysyms, -render-util) und libxkbcommon-x11 bleiben drin: Sie
# fehlen auf manchen Systemen, und Mesa braucht sie nicht.
LINUX_SYSTEM_LIBS = (
    "libstdc++.so", "libgcc_s.so", "libglib-2.0.so", "libgio-2.0.so", "libgobject-2.0.so", "libgmodule-2.0.so",
    "libgthread-2.0.so", "libexpat.so", "libz.so", "libffi.so", "libdbus-1.so", "libfontconfig.so",
    "libfreetype.so", "libX11.so", "libX11-xcb.so", "libxcb.so", "libxcb-glx.so", "libxcb-shm.so",
    "libxcb-render.so", "libxcb-randr.so", "libxcb-xfixes.so", "libxcb-sync.so", "libxcb-shape.so",
    "libxcb-xkb.so", "libxcb-dri2.so", "libxcb-dri3.so", "libxcb-present.so", "libdrm.so", "libgbm.so",
    "libGL.so", "libGLX.so", "libEGL.so", "libGLdispatch.so", "libOpenGL.so", "libwayland-client.so",
    "libwayland-server.so", "libwayland-egl.so", "libwayland-cursor.so",
)
if not MACOS and not WINDOWS:
    a.binaries = [b for b in a.binaries
                  if "/" in b[0].replace("\\", "/") or not b[0].startswith(LINUX_SYSTEM_LIBS)]
# optionales HD-Paket (data/textures/hd/) nie mitpacken – es kommt als eigene Release-Datei
a.datas = [d for d in a.datas if not d[0].replace("\\", "/").startswith("data/textures/hd/")]
pyz = PYZ(a.pure)
if MACOS:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Sonnensystem", console=False,
              argv_emulation=False, target_arch=MAC_ARCH, codesign_identity=None)
elif WINDOWS:                             # Programmordner mit Symbol; Installer: packaging/windows/sonnensystem.iss
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Sonnensystem", console=False,
              icon=str(ROOT / "packaging" / "Sonnensystem.ico"), upx=False)
else:                                    # Linux: Programmordner, ohne Bundle
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Sonnensystem", console=False, strip=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Sonnensystem")
if MACOS:
    app = BUNDLE(
        coll,
        name="Sonnensystem.app",
        icon=str(ROOT / "packaging" / "Sonnensystem.icns"),
        bundle_identifier="local.sonnensystem.simulator",
        version=VERSION,
        info_plist={
            "CFBundleName": "Sonnensystem",
            "CFBundleDisplayName": "Sonnensystem",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",              # tools/build_macos.sh setzt den gemessenen Wert
            "LSApplicationCategoryType": "public.app-category.education",
            "NSHumanReadableCopyright": "N-Körper-Simulator für die Lehre",
            # Szenarien (JSON) per „Öffnen mit“ oder aufs Dock-Symbol ziehen; nicht als Standard-App für JSON
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "Sonnensystem-Szenario",
                "CFBundleTypeRole": "Editor",
                "LSItemContentTypes": ["public.json"],
                "LSHandlerRank": "Alternate",
            }],
        },
    )
