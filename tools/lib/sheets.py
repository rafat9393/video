"""Sheets of pictures with their labels: every picture the tools draw for the executor to look at."""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from lib.frame import H, SAFE, W
from lib.paths import root

BACK, NAME, PLAIN, BAD = "#1A1A22", "#F6C927", "#FFFDF9", "#FF7A7A"
AS_BEFORE: set[Path] = set()      # the pictures of this run that came out as they were


@functools.cache
def font(size: int = 18):
    try:
        return ImageFont.truetype(str(root() / "tools" / "fonts" / "ReadexPro[HEXP,wght].ttf"), size)
    except OSError:      # before the tools are installed
        return ImageFont.load_default(size)


@dataclass
class Tile:
    """A picture and what is written under it."""
    picture: Image.Image
    name: str
    ok: bool = True


def small(im: Image.Image, wide: int, high: int = 0, safe: bool = False, ground: str = BACK) -> Image.Image:
    """A picture inside a box of this size, by default the frame's shape, on the sheet's own ground or another."""
    high = high or round(wide * H / W)
    k = min(wide / im.width, high / im.height)
    part = im.convert("RGBA").resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    out = Image.new("RGB", (wide, high), ground)
    out.paste(part, ((wide - part.width) // 2, (high - part.height) // 2), part)
    if safe:
        ImageDraw.Draw(out).rectangle([v * wide // W for v in SAFE], outline="#8A8A96")
    return out


def grid(tiles: list[Tile], cols: int, gap: int = 14) -> Image.Image:
    w, h = max(t.picture.width for t in tiles), max(t.picture.height for t in tiles)
    across, label = min(cols, len(tiles)), 32
    sheet = Image.new("RGB", (across * (w + gap) + gap, -(-len(tiles) // across) * (h + label + gap) + gap), BACK)
    draw = ImageDraw.Draw(sheet)
    for i, t in enumerate(tiles):
        x, y = gap + i % across * (w + gap), gap + i // across * (h + label + gap)
        sheet.paste(t.picture, (x, y), t.picture if t.picture.mode == "RGBA" else None)
        said = t.name
        while said and draw.textlength(said, font=font()) > w:
            said = said[:-2] + "…" if len(said) > 2 else ""
        draw.text((x, y + h + 5), said, fill=NAME if t.ok else BAD, font=font())
    return sheet


def stack(images: list[Image.Image], down: bool = True, gap: int = 14) -> Image.Image:
    """Pictures one under another, or side by side."""
    size = lambda im: (im.width, im.height) if down else (im.height, im.width)
    wide, long = max(size(im)[0] for im in images), sum(size(im)[1] + gap for im in images) - gap
    out, at = Image.new("RGB", (wide, long) if down else (long, wide), BACK), 0
    for im in images:
        out.paste(im, (0, at) if down else (at, 0))
        at += size(im)[1] + gap
    return out


def under(picture: Image.Image, lines: list[str], size: int = 20) -> Image.Image:
    """A picture with these lines written below it."""
    rows, high = [], round(1.45 * size)
    for line in lines:
        rows.append("")
        for word in line.split():
            longer = f"{rows[-1]} {word}".strip()
            rows = [*rows[:-1], longer] if font(size).getlength(longer) <= picture.width - 8 else [*rows, word]
    out = Image.new("RGB", (picture.width, picture.height + high * len(rows) + 8), BACK)
    out.paste(picture, (0, 0))
    for i, said in enumerate(rows):
        ImageDraw.Draw(out).text((picture.width / 2, picture.height + size + high * i), said, fill=PLAIN, font=font(size), anchor="mm")
    return out


def saved(im: Image.Image, out: Path) -> Path:
    """Writes a picture to be looked at, and marks the one that is as it was."""
    same = False
    if out.is_file():
        with Image.open(out) as was:
            same = was.size == im.size and not ImageChops.difference(was.convert("RGB"), im.convert("RGB")).getbbox()
    (AS_BEFORE.add if same else AS_BEFORE.discard)(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def pages(rows: list[Image.Image], out: Path, per: int) -> list[Path]:
    """Pictures one under another, `per` to a page: board.png, then board-p2.png…"""
    written = [saved(stack(rows[at:at + per]), out if not at else out.with_name(f"{out.stem}-p{at // per + 1}.png")) for at in range(0, len(rows), per)]
    for old in out.parent.glob(f"{out.stem}-p[0-9]*.png"):
        if old not in written:
            old.unlink()
    return written


def together(what: str, files, look: str = "") -> None:
    """What a tool that draws pictures ends with: the new ones, which are looked at side by side, and what is looked for in them; then
    those that are as they were, which are not opened again (WORKFLOW.md §3)."""
    new, same = [f for f in files if f not in AS_BEFORE], [f for f in files if f in AS_BEFORE]
    if new:
        print(f"open together, {what}{listed(new)}" + (f"\n{look}" if look else ""), flush=True)
    if same:
        print(f"as before, {what}{listed(same)}", flush=True)


def listed(files: list[Path]) -> str:
    folder = Path(os.path.commonpath([f.parent for f in files]))
    return f": {files[0]}" if len(files) == 1 else f", in {folder}: " + " ".join(str(f.relative_to(folder)) for f in files)
