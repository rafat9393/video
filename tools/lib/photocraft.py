"""A picture put right in PhotoCraft before it is cut: elements/<name>/photo.jsonl, run on the element's own picture, into photo.png beside it. The
picture that was given is never changed: photo.png is made of it again whenever either is another. And the edge of hair, which a cut leaves to it."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from PIL.PngImagePlugin import PngInfo

from lib import cutting, pictures, record
from lib.craft import Craft, Refused
from lib.paths import Fail

KEYS = {"remove": {"size"}, "match": {"fade", "in"}, "cmd": {"params", "in", "not"}}


def script(video: Path, name: str) -> Path:
    return video / "elements" / name / "photo.jsonl"


def outlines(said) -> list:
    return [cutting.outline(x) for x in ([said] if isinstance(said, str) else said)]


def points(text: str) -> list[list[float]]:
    """A stroke as it is written: "x,y x,y …", one point or more."""
    if not re.fullmatch(r"\s*(-?[\d.]+,-?[\d.]+\s*)+", text):
        raise ValueError(f'"x,y x,y …" is a line of points, not {text!r}')
    return [[float(v) for v in p.split(",")] for p in text.split()]


def strokes(d: dict, soft: int) -> list[dict]:
    """What a "remove" passes over, for paint.remove: it takes away what a closed stroke holds, too."""
    size = d.get("size")
    return [{"points": points(x) if size else (o := cutting.outline(x)) + o[:1], "size": size or 2 * soft} for x in ([d["remove"]] if isinstance(d["remove"], str) else d["remove"])]


class Photo:
    """The steps of a photo.jsonl, read and checked, before PhotoCraft."""

    def __init__(self, video: Path, name: str, given: Path):
        self.video, self.name, self.given, self.file = video, name, given, script(video, name)
        self.steps: list[tuple[int, str, dict]] = []
        bad = []
        for n, raw in enumerate(self.file.read_text(encoding="utf-8").splitlines(), 1):
            if raw.strip() and not raw.lstrip().startswith("#"):
                try:
                    d = json.loads(raw)
                    kind = next((k for k in KEYS if k in d), None) if isinstance(d, dict) else None
                    if not kind or (more := set(d) - KEYS[kind] - {kind}):
                        raise ValueError(f"a line is one of {', '.join(KEYS)}" if not kind else f"{kind}: no {', '.join(sorted(more))}; it takes {', '.join(sorted(KEYS[kind]))}")
                    if kind == "match":
                        self.like(d["match"])
                    elif kind == "remove":
                        strokes(d, 1)
                    outlines(d.get("in") or d.get("not") or [])
                    self.steps.append((n, kind, d))
                except (ValueError, Fail) as e:
                    bad.append(f"{name} photo.jsonl line {n}: {e}")
        if bad:
            raise Fail("\n".join(bad))

    def like(self, name: str) -> Path:
        """The picture that another is brought near to: a scene's, or an element's."""
        found = pictures.find(self.video / "chapters" / f"C{name[1:3]}" / "images", name) if pictures.NAMES.fullmatch(name) else self.video / "elements" / name / "element.png"
        if not found or not found.is_file():
            raise ValueError(f"no picture {name} of a scene, and no element {name} that is made")
        return found

    def digest(self) -> str:
        return pictures.digest(self.given, self.file, *(self.like(d["match"]) for _, kind, d in self.steps if kind == "match"))

    def run(self, out: Path) -> None:
        """Every step in its order, on a copy of the picture."""
        im, taken = pictures.read(self.given), out.with_name("photo-given.png")
        im.save(taken, compress_level=1)
        soft = round(max(im.size) * 0.004) or 1
        try:
            with Craft("photocraft", self.video) as p:
                me = p.tool("doc_open", path=str(taken))["index"]
                for n, kind, d in self.steps:
                    try:
                        inside = d.get("in") or d.get("not")
                        for i, line in enumerate(outlines(inside) if inside else ()):
                            p.run("select.lasso", points=line, mode="add" if i else "replace", feather=soft)
                        if "not" in d:
                            p.run("select.inverse")
                        if kind == "remove":
                            p.run("paint.remove", strokes=strokes(d, soft))
                        elif kind == "match":
                            other = p.tool("doc_open", path=str(self.like(d["match"])))["index"]
                            p.tool("doc_select", index=me)
                            p.run("image.adjustments.matchColor", source=other, fade=d.get("fade", 0), **({"useSelectionInTarget": True} if inside else {}))
                        else:
                            p.run(d["cmd"], **d.get("params", {}))
                        if inside:
                            p.run("select.deselect")
                    except Refused as e:
                        record.failed(self.video, "PhotoCraft", e.command, e.params, e.message, self.name)
                        raise Fail(f"{self.name} photo.jsonl line {n}: {e.told('photocraft')}") from None
                p.tool("doc_export", path=str(out))
                record.passed(self.video, "PhotoCraft", self.name, p.steps)
        finally:
            taken.unlink()
        new, told = pictures.read(out), PngInfo()
        if new.size != im.size:
            out.unlink()
            raise Fail(f"{self.name} photo.jsonl makes the picture {new.width}×{new.height} px of {im.width}×{im.height}: it keeps its size")
        told.add_text("of", self.digest())
        new.save(out, pnginfo=told)


def removed(video: Path, name: str, given: Path) -> list[tuple[float, float]]:
    """The middle of every place that the steps take something away from."""
    lines = [np.array(s["points"]) for _, kind, d in Photo(video, name, given).steps if kind == "remove" for s in strokes(d, 1)]
    return [tuple((p.min(0) + p.max(0)) / 2) for p in lines]


def put_right(video: Path, name: str, given: Path) -> Path:
    """The picture that an element is cut out of: the one that was given, or photo.png where the element has a photo.jsonl, made if it is not
    made of them as they are now."""
    if not script(video, name).is_file():
        return given
    photo, out = Photo(video, name, given), script(video, name).with_name("photo.png")
    if not out.is_file() or Image.open(out).info.get("of") != photo.digest():
        photo.run(out)
    return out


def hair(video: Path, name: str, im: Image.Image, lines: list, without: list, strokes: list, brush: int) -> tuple[np.ndarray, np.ndarray]:
    """Where the strokes pass, and how much of every pixel there is the thing: PhotoCraft tells each hair from what is behind it by its colour
    (select.refineEdge, its Refine Edge Brush)."""
    folder = video / "elements" / name
    taken, out = folder / "hair-given.png", folder / "hair.png"
    im.convert("RGB").save(taken, compress_level=1)
    try:
        with Craft("photocraft", video) as p:
            p.tool("doc_open", path=str(taken))
            for i, (line, mode) in enumerate([*((x, "add") for x in lines), *((x, "subtract") for x in without)]):
                p.run("select.lasso", points=line, mode=mode if i else "replace")
            p.run("select.refineEdge", refineStrokes=[{"points": s, "size": brush} for s in strokes], output="newLayer")
            p.tool("doc_export", path=str(out))
        alpha = np.asarray(pictures.read(out).convert("RGBA").getchannel("A"), np.float32) / 255
    except Refused as e:
        raise Fail(f"{name}: {e.told('photocraft')}") from None
    finally:
        taken.unlink()
        out.unlink(missing_ok=True)
    where = Image.new("L", im.size)
    draw, r = ImageDraw.Draw(where), brush / 2
    for s in strokes:
        draw.line([tuple(p) for p in s], fill=255, width=brush)
        for x, y in s:
            draw.ellipse((x - r, y - r, x + r, y + r), fill=255)
    return np.asarray(where) > 0, alpha
