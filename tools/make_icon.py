"""Zeichnet das App-Symbol und erzeugt ``packaging/Sonnensystem.icns`` (macOS).

Motiv: Sonne mit Glühen, drei geneigte Bahnen (Ellipsen), darauf die Erde und ein Planet
mit Ring – auf dem dunklen Hintergrund der 3D-Ansicht. Gezeichnet in 4-facher Größe und
verkleinert (Kantenglättung). Aufruf: ``.venv/bin/python tools/make_icon.py``
Außerdem ``Sonnensystem.ico`` (Windows) und ``Sonnensystem-256.png`` (Linux).
Benötigt Pillow (Extra ``assets``) und ``iconutil`` (macOS).
"""
from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "packaging" / "Sonnensystem.icns"
PNG = ROOT / "packaging" / "Sonnensystem.png"
PNG256 = ROOT / "packaging" / "Sonnensystem-256.png"      # Linux (.desktop, AppImage)
ICO = ROOT / "packaging" / "Sonnensystem.ico"              # Windows (Programm, Installer)
SS = 4                                  # Überabtastung
N = 1024


def draw(size: int = N) -> Image.Image:
    S = size * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # Hintergrund: abgerundetes Quadrat im macOS-Raster (824/1024 mit Rand), dunkelblau mit Verlauf
    pad = round(S * 100 / 1024)
    box = (pad, pad, S - pad, S - pad)
    bg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        f = y / S
        gd.line([(0, y), (S, y)], fill=(int(14 + 10 * f), int(18 + 12 * f), int(34 + 22 * f), 255))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=round(S * 185 / 1024), fill=255)
    bg.paste(grad, (0, 0), mask)
    img.alpha_composite(bg)

    cx, cy = S * 0.5, S * 0.52
    tilt = 0.42                               # Ellipsen: Bahnen leicht von oben gesehen

    def ellipse_point(a: float, ang: float) -> tuple[float, float]:
        return cx + a * math.cos(ang), cy + a * tilt * math.sin(ang)

    # Bahnen
    orbits = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    od = ImageDraw.Draw(orbits)
    for a, alpha in ((S * 0.17, 150), (S * 0.255, 130), (S * 0.33, 110)):
        od.ellipse((cx - a, cy - a * tilt, cx + a, cy + a * tilt), outline=(170, 190, 230, alpha), width=round(S * 0.006))
    img.alpha_composite(orbits)

    # Sonne mit Glühen
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    r_glow = S * 0.16
    ImageDraw.Draw(glow).ellipse((cx - r_glow, cy - r_glow, cx + r_glow, cy + r_glow), fill=(255, 170, 60, 150))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(S * 0.05)))
    sun = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    r_sun = S * 0.085
    sd = ImageDraw.Draw(sun)
    for k in range(40, 0, -1):                 # radialer Verlauf: weißgelb innen, orange außen
        f = k / 40
        col = (255, int(150 + 100 * (1 - f)), int(40 + 170 * (1 - f) ** 2), 255)
        r = r_sun * f
        sd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    img.alpha_composite(sun)

    def planet(a: float, ang: float, r: float, inner: tuple, outer: tuple, ring: bool = False) -> None:
        px, py = ellipse_point(a, ang)
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        if ring:                               # hinterer Ringteil
            d.ellipse((px - 2.1 * r, py - 0.62 * r, px + 2.1 * r, py + 0.62 * r), outline=(225, 205, 160, 230),
                      width=round(r * 0.28))
        for k in range(30, 0, -1):             # beleuchtet von der Sonne (links oben im Planeten)
            f = k / 30
            col = tuple(int(o + (i - o) * (1 - f)) for i, o in zip(inner, outer)) + (255,)
            rr = r * f
            ox = (cx - px) / max(math.hypot(cx - px, cy - py), 1) * r * 0.35 * (1 - f)
            oy = (cy - py) / max(math.hypot(cx - px, cy - py), 1) * r * 0.35 * (1 - f)
            d.ellipse((px + ox - rr, py + oy - rr, px + ox + rr, py + oy + rr), fill=col)
        if ring:                               # vorderer Ringteil über dem Planeten
            front = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            ImageDraw.Draw(front).ellipse((px - 2.1 * r, py - 0.62 * r, px + 2.1 * r, py + 0.62 * r),
                                          outline=(235, 215, 170, 255), width=round(r * 0.28))
            cut = Image.new("L", (S, S), 0)
            ImageDraw.Draw(cut).rectangle((0, py, S, S), fill=255)
            layer.paste(front, (0, 0), Image.composite(front.getchannel("A"), Image.new("L", (S, S), 0), cut))
        img.alpha_composite(layer)

    planet(S * 0.17, math.radians(205), S * 0.03, (240, 200, 150), (150, 100, 70))          # Venus/Merkur
    planet(S * 0.255, math.radians(35), S * 0.047, (150, 205, 255), (30, 80, 170))            # Erde
    planet(S * 0.33, math.radians(150), S * 0.05, (245, 215, 160), (170, 120, 70), True)  # Ringplanet
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    big = draw(N)
    big.save(PNG)
    big.resize((256, 256), Image.LANCZOS).save(PNG256)
    big.save(ICO, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    if shutil.which("iconutil") is None:
        print("iconutil fehlt (nur macOS) – nur PNG geschrieben:", PNG.relative_to(ROOT))
        return
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "Sonnensystem.iconset"
        iconset.mkdir()
        for px in (16, 32, 128, 256, 512):
            big.resize((px, px), Image.LANCZOS).save(iconset / f"icon_{px}x{px}.png")
            big.resize((2 * px, 2 * px), Image.LANCZOS).save(iconset / f"icon_{px}x{px}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT)], check=True)
    print("geschrieben:", OUT.relative_to(ROOT), "und", PNG.relative_to(ROOT))


if __name__ == "__main__":
    main()
