"""The Arabic text of the screen, shaped here alone, in Pillow with libraqm: a transparent picture of each text."""
from __future__ import annotations

import functools
import hashlib
import math
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, features

from lib.frame import SIZES, WEIGHTS
from lib.paths import Fail, pins, root

TITLES = {"Cairo": ("Cairo[slnt,wght].ttf", "CAIRO_SHA", 900), "Amiri": ("Amiri-Bold.ttf", "AMIRI_SHA", 0), "Noto Naskh Arabic": ("NotoNaskhArabic[wght].ttf", "NASKH_SHA", 700),
          "El Messiri": ("ElMessiri[wght].ttf", "MESSIRI_SHA", 700), "Reem Kufi": ("ReemKufi[wght].ttf", "REEM_SHA", 700), "Aref Ruqaa": ("ArefRuqaa-Bold.ttf", "RUQAA_SHA", 0)}
PLAIN = ("ReadexPro[HEXP,wght].ttf", "READEX_SHA")
SS = 4      # a text is drawn this many times larger, its joins closed, and reduced: drawn at its size it keeps thin seams where letters join


@functools.cache
def font_file(name: str, sha: str) -> Path:
    """A pinned font, once its bytes are the pinned ones."""
    path = root() / "tools" / "fonts" / name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != pins()[sha]:
        raise Fail(f"{path} is not the pinned font (tools/install_tools.sh)")
    return path


@functools.cache
def font(size: str, title: str, px: float):
    if not features.check("raqm"):
        raise Fail("Pillow without libraqm: Arabic would come out unjoined (tools/install_tools.sh)")
    if title not in TITLES:
        raise Fail(f"«خط العناوين» is {title!r}, not one of {', '.join(TITLES)}")
    name, sha, weight = TITLES[title] if size == "t-title" else (*PLAIN, WEIGHTS[size])
    f = ImageFont.truetype(str(font_file(name, sha)), px, layout_engine=ImageFont.Layout.RAQM)
    if weight:
        axis = lambda a: a["name"].decode() if isinstance(a["name"], bytes) else a["name"]
        f.set_variation_by_axes([weight if axis(a).lower() == "weight" else 0 for a in f.get_variation_axes()])      # the order is the file's
    return f


def parts(text: str) -> list[str]:
    """The lines of a text: broken at every //, and nowhere else."""
    return [p.strip() for p in text.split("//") if p.strip()]


def card(text: str, size: str, title: str, ink: str, accent: str, scale: float = 1.0) -> Image.Image:
    """A text as a transparent picture cut to its letters, scale times its size on the frame. {Words between braces} take the accent colour."""
    px, height = SIZES[size]
    f, lines = font(size, title, px * scale * SS), parts(text)
    bare = [x.replace("{", "").replace("}", "") for x in lines]
    box = [[math.floor(v) if i < 2 else math.ceil(v) for i, v in enumerate(f.getbbox(x, anchor="ra", direction="rtl", language="ar"))] for x in bare]      # from the right edge, where Arabic starts
    pad, step = math.ceil(f.size * 0.3), round(px * scale * height) * SS
    top, wide = min(b[1] for b in box), max(b[2] - b[0] for b in box) + 2 * pad
    high = max(b[3] for b in box) - top + step * (len(lines) - 1) + 2 * pad
    mask, colours = Image.new("L", (wide, high), 0), Image.new("RGB", (wide, high), ink)
    for k, (line, plain, b) in enumerate(zip(lines, bare, box)):
        right, y = (wide + (b[2] - b[0])) // 2 - b[2], pad - top + k * step
        ImageDraw.Draw(mask).text((right, y), plain, font=f, fill=255, anchor="ra", direction="rtl", language="ar")
        if m := re.search(r"\{([^}]+)\}", line):
            start = right - f.getlength(line[: m.start()], direction="rtl", language="ar")
            end = right - f.getlength(line[: m.start()] + m[1], direction="rtl", language="ar")
            gap = int(f.size) // 12
            colours.paste(accent, (max(0, int(end) - gap), y + top - pad // 2, min(wide, int(start) + gap), y + b[3] + pad // 2))
    for x, y in ((1, 0), (0, 1)):      # a 3 px max filter, which closes the seams
        mask = ImageChops.lighter(ImageChops.lighter(mask, ImageChops.offset(mask, x, y)), ImageChops.offset(mask, -x, -y))
    small = max(1, round(wide / SS)), max(1, round(high / SS))
    out = colours.resize(small, Image.BOX).convert("RGBA")
    out.putalpha(mask.resize(small, Image.LANCZOS))
    return out.crop(out.getchannel("A").getbbox())
