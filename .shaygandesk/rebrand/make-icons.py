#!/usr/bin/env python3
"""Generate ShayganDesk icon files.

Run on a Mac when an icon changes, then commit the output folders.
rebrand.py copies one set over the upstream files at build time.

    python3 .shaygandesk/rebrand/make-icons.py /path/to/Shaygan-Soft-Brand-Pack

Sources:
* icon/shaygandesk*.svg: product icon (company S on charcoal plus a small
  screen at its lower right). "-small" drops the screen's stand and is used at
  32 px and below. "-agent" has a sage screen instead of Volt Lime, so agents
  can tell their app from the customer one.
* Brand pack square S: one-colour glyph for the macOS menu bar and Android
  notifications, where the screen would not survive at 16 px.

Output: assets/ (customer builds: Support, Host) and assets-agent/ (agent build).
Needs rsvg-convert (librsvg), Pillow and macOS iconutil.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ICON = HERE / "icon"
SETS = {
    "assets": ("shaygandesk.svg", "shaygandesk-small.svg"),
    "assets-agent": ("shaygandesk-agent.svg", "shaygandesk-agent-small.svg"),
}
BRAND_S = "01_Logo/04_App-icons/app-icon-primary_square.svg"
ANDROID = "flutter/android/app/src/main/res"
DENSITY = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
SMALL_MAX = 32  # sizes up to this use the "-small" source


class Icon:
    def __init__(self, full: Path, small: Path):
        self.full, self.small = full, small

    def src(self, size: int) -> Path:
        return self.small if size <= SMALL_MAX else self.full


def render(svg: Path, size: int, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(dst), str(svg)],
                   check=True)
    return dst


def glyph_svg(src: Path, tmp: Path, fill: str | None, pad: float) -> Path:
    """SVG without its background tile; optional single colour; extra padding."""
    s = src.read_text(encoding="utf-8")
    s = re.sub(r"<rect[^>]*/>", "", s, count=1)
    if fill:
        s = re.sub(r'fill="#[0-9A-Fa-f]{6}"', f'fill="{fill}"', s)
    m = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', s)
    x, y, w, h = map(float, m.groups())
    grow = w * pad
    s = s.replace(m.group(0), f'viewBox="{x - grow / 2} {y - grow / 2} {w + grow} {h + grow}"', 1)
    out = tmp / f"glyph-{src.stem}-{fill or 'color'}-{pad}.svg"
    out.write_text(s, encoding="utf-8")
    return out


def png(icon: Icon, size: int, dst: Path) -> Path:
    return render(icon.src(size), size, dst)


def circle(icon: Icon, size: int, dst: Path) -> None:
    """Icon cut to a circle, for legacy round Android launchers."""
    png(icon, size, dst)
    im = Image.open(dst).convert("RGBA")
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    im.putalpha(mask.resize((size, size), Image.LANCZOS))
    im.save(dst)


def ico(icon: Icon, sizes: list[int], dst: Path, tmp: Path) -> None:
    """Multi-size ICO where each size comes from the right source."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=tmp))
    frames = [Image.open(png(icon, s, work / f"{s}.png")).convert("RGBA") for s in sizes]
    largest = frames[-1]
    largest.save(dst, format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1])


def icns(icon: Icon, dst: Path, tmp: Path) -> None:
    iconset = Path(tempfile.mkdtemp(dir=tmp)) / "AppIcon.iconset"
    iconset.mkdir()
    for base in (16, 32, 128, 256, 512):
        png(icon, base, iconset / f"icon_{base}x{base}.png")
        png(icon, base * 2, iconset / f"icon_{base}x{base}@2x.png")
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["iconutil", "-c", "icns", "-o", str(dst), str(iconset)], check=True)


def build_set(out: Path, icon: Icon, brand_s: Path, tmp: Path) -> None:
    for name, size in [("32x32", 32), ("64x64", 64), ("128x128", 128),
                       ("128x128@2x", 256), ("icon", 1024), ("mac-icon", 1024)]:
        png(icon, size, out / f"res/{name}.png")
    ico(icon, [16, 24, 32, 48, 64, 128, 256], out / "res/icon.ico", tmp)
    ico(icon, [16, 24, 32], out / "res/tray-icon.ico", tmp)
    ico(icon, [16, 24, 32, 48, 64, 128, 256], out / "flutter/windows/runner/resources/app_icon.ico", tmp)

    icns(icon, out / "flutter/macos/Runner/AppIcon.icns", tmp)
    tray = glyph_svg(brand_s, tmp, "#000000", 0.0)
    render(tray, 60, out / "res/mac-tray-dark-x2.png")
    render(tray, 48, out / "res/mac-tray-light-x2.png")

    (out / "flutter/assets").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icon.full, out / "flutter/assets/icon.svg")

    # Android: legacy + round launcher, adaptive foreground (icon without its tile,
    # inside the 66/108 safe zone; background colour is patched to #1E1E1E),
    # white notification glyph.
    fg = glyph_svg(icon.full, tmp, None, 0.45)
    stat = glyph_svg(brand_s, tmp, "#FFFFFF", 0.0)
    for d, k in DENSITY.items():
        base = f"{ANDROID}/mipmap-{d}"
        png(icon, round(48 * k), out / f"{base}/ic_launcher.png")
        circle(icon, round(48 * k), out / f"{base}/ic_launcher_round.png")
        render(fg, round(108 * k), out / f"{base}/ic_launcher_foreground.png")
        render(stat, round(24 * k), out / f"{base}/ic_stat_logo.png")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    brand_s = Path(sys.argv[1]) / BRAND_S
    if not brand_s.is_file():
        print(f"not found: {brand_s}")
        return 2
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for folder, (full, small) in SETS.items():
            out = HERE / folder
            if out.exists():
                shutil.rmtree(out)
            build_set(out, Icon(ICON / full, ICON / small), brand_s, tmp)
            n = sum(1 for p in out.rglob("*") if p.is_file())
            print(f"wrote {n} files under {out.relative_to(HERE.parent.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
