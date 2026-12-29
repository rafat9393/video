"""The pictures that are given to the tools: by their names, and under a numbered grid."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from lib import sheets
from lib.frame import H, W
from lib.paths import Fail

NAMES = re.compile(r"S\d{2}-\d{2}|look-\d|source")
KINDS = (".png", ".jpg", ".jpeg", ".webp")


def find(folder: Path, name: str) -> Path | None:
    """A picture by its name, whatever kind of file it is."""
    found = [f for f in (folder / (name + kind) for kind in KINDS) if f.is_file()]
    if len(found) > 1:
        raise Fail(f"{' and '.join(f.name for f in found)} in {folder}: one of them is {name}, the other goes")
    return found[0] if found else None


def lighter(folder: Path) -> None:
    """Every picture of a folder that was given as a png and has no transparency becomes a jpg of the highest quality, a sixth as large: a video
    has over a hundred of them, and its one file goes from hand to hand."""
    for file in folder.glob("*.png"):
        with Image.open(file) as im:
            if im.size[0] < 400 or "A" in im.getbands() or "transparency" in im.info or not NAMES.fullmatch(file.stem):
                continue
            im.convert("RGB").save(file.with_suffix(".jpg"), quality=95, subsampling=0)
        file.unlink()


def read(file: Path) -> Image.Image:
    """A picture upright, in colour, with its transparency if it has any."""
    with Image.open(file) as im:
        im = ImageOps.exif_transpose(im)
        return im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")


def framed(im: Image.Image) -> Image.Image:
    """A picture filling the frame."""
    return ImageOps.fit(im.convert("RGB"), (W, H), Image.LANCZOS)


def digest(*files: Path) -> str:
    """What files say, short."""
    h = hashlib.sha256()
    for f in files:
        h.update(f.read_bytes() if f.is_file() else b"none")
    return h.hexdigest()[:16]


def ruled(im: Image.Image, at: tuple | None = None, wide: int = 1500) -> Image.Image:
    """A picture, or a part of it (left, top, width, height), under a grid numbered in its own pixels."""
    left, top, w, h = at or (0, 0, *im.size)
    k = min(wide / w, wide * 0.8 / h)
    out = sheets.small(im.crop((left, top, left + w, top + h)), round(w * k), round(h * k), ground="#6E7078")
    draw, step = ImageDraw.Draw(out), next(s for s in (10, 20, 50, 100, 200, 500, 1000) if max(w, h) / s <= 16)
    for v in range(-(-left // step) * step, left + w, step):
        x = (v - left) * k
        draw.line([(x, 0), (x, out.height)], fill="#FFFFFF" if v % (5 * step) == 0 else "#7FD6FF")
        draw.text((x + 3, 2), str(v), fill="#FFFFFF", font=sheets.font(15), stroke_width=2, stroke_fill="#000000")
    for v in range(-(-top // step) * step, top + h, step):
        y = (v - top) * k
        draw.line([(0, y), (out.width, y)], fill="#FFFFFF" if v % (5 * step) == 0 else "#7FD6FF")
        draw.text((3, y + 2), str(v), fill="#FFFFFF", font=sheets.font(15), stroke_width=2, stroke_fill="#000000")
    return out
