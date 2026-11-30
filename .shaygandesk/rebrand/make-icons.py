#!/usr/bin/env python3
"""Generate ShayganDesk icon files from the Shaygan Soft brand pack.

Run on a Mac when the brand icon changes, then commit .shaygandesk/rebrand/assets/.
rebrand.py copies those files over the upstream ones at build time.

    python3 .shaygandesk/rebrand/make-icons.py /path/to/Shaygan-Soft-Brand-Pack

Needs rsvg-convert (librsvg), Pillow and macOS iconutil.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "assets"
ROUNDED = "01_Logo/04_App-icons/app-icon-primary_rounded.svg"
SQUARE = "01_Logo/04_App-icons/app-icon-primary_square.svg"
ANDROID = "flutter/android/app/src/main/res"
DENSITY = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}


def render(svg: Path, size: int, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(dst), str(svg)],
                   check=True)
    return dst


def glyph_svg(src: Path, tmp: Path, fill: str | None, pad: float) -> Path:
    """Icon SVG without its background rect; optional single colour; extra padding."""
    s = src.read_text(encoding="utf-8")
    s = re.sub(r"<rect[^>]*/>", "", s, count=1)
    if fill:
        s = re.sub(r'fill="#[0-9A-Fa-f]{6}"', f'fill="{fill}"', s)
    m = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', s)
    x, y, w, h = map(float, m.groups())
    grow = w * pad
    s = s.replace(m.group(0), f'viewBox="{x - grow / 2} {y - grow / 2} {w + grow} {h + grow}"', 1)
    out = tmp / f"glyph-{fill or 'color'}-{pad}.svg"
    out.write_text(s, encoding="utf-8")
    return out


def circle(svg: Path, size: int, dst: Path) -> None:
    """Square icon cut to a circle, for legacy round launchers."""
    render(svg, size, dst)
    im = Image.open(dst).convert("RGBA")
    mask = Image.new("L", (size * 4, size * 4), 0)
    from PIL import ImageDraw
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    im.putalpha(mask.resize((size, size), Image.LANCZOS))
    im.save(dst)


def ico(png: Path, sizes: list[int], dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.open(png).save(dst, format="ICO", sizes=[(s, s) for s in sizes])


def icns(svg: Path, dst: Path, tmp: Path) -> None:
    iconset = tmp / "AppIcon.iconset"
    iconset.mkdir()
    for base in (16, 32, 128, 256, 512):
        render(svg, base, iconset / f"icon_{base}x{base}.png")
        render(svg, base * 2, iconset / f"icon_{base}x{base}@2x.png")
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["iconutil", "-c", "icns", "-o", str(dst), str(iconset)], check=True)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    pack = Path(sys.argv[1])
    rounded, square = pack / ROUNDED, pack / SQUARE
    if not rounded.is_file():
        print(f"not found: {rounded}")
        return 2
    if OUT.exists():
        shutil.rmtree(OUT)

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        big = render(rounded, 1024, tmp / "1024.png")

        # Shared desktop resources (window icon, tray on Windows, bundle).
        for name, size in [("32x32", 32), ("64x64", 64), ("128x128", 128),
                           ("128x128@2x", 256), ("icon", 1024), ("mac-icon", 1024)]:
            render(rounded, size, OUT / f"res/{name}.png")
        ico(big, [16, 24, 32, 48, 64, 128, 256], OUT / "res/icon.ico")
        ico(big, [16, 24, 32], OUT / "res/tray-icon.ico")
        ico(big, [16, 24, 32, 48, 64, 128, 256], OUT / "flutter/windows/runner/resources/app_icon.ico")

        # macOS: app icon, plus a black template glyph for the menu bar.
        icns(rounded, OUT / "flutter/macos/Runner/AppIcon.icns", tmp)
        tray = glyph_svg(square, tmp, "#000000", 0.0)
        render(tray, 60, OUT / "res/mac-tray-dark-x2.png")
        render(tray, 48, OUT / "res/mac-tray-light-x2.png")

        # Flutter UI logo.
        (OUT / "flutter/assets").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(rounded, OUT / "flutter/assets/icon.svg")

        # Android: legacy + round launcher, adaptive foreground (glyph inside the
        # 66/108 safe zone on the #1E1E1E background), white notification glyph.
        fg = glyph_svg(square, tmp, None, 0.45)
        stat = glyph_svg(square, tmp, "#FFFFFF", 0.0)
        for d, k in DENSITY.items():
            base = f"{ANDROID}/mipmap-{d}"
            render(rounded, round(48 * k), OUT / f"{base}/ic_launcher.png")
            circle(square, round(48 * k), OUT / f"{base}/ic_launcher_round.png")
            render(fg, round(108 * k), OUT / f"{base}/ic_launcher_foreground.png")
            render(stat, round(24 * k), OUT / f"{base}/ic_stat_logo.png")

    files = sorted(p.relative_to(OUT) for p in OUT.rglob("*") if p.is_file())
    print(f"wrote {len(files)} files under {OUT}")
    for f in files:
        print(f"  {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
