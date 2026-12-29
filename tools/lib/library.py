"""The elements of the video, elements/<name>/, each made once and used by any chapter: a background that fills the frame, or a thing cut out of
its picture; and then drawn (lib/drawing.py). What is given stays beside what is made of it: source.png (or jpg, webp), cut.json and
drawing.jsonl; then cut.png, and drawing.vectorcraft, drawing.svg and element.png, the drawing and its picture."""
from __future__ import annotations

import contextlib
import json
import math
from pathlib import Path

from PIL import Image

from lib import cutting, pictures
from lib.paths import Fail, newest
from lib.script import ElementRow, Plan

SIDE = 1920      # px: the longer side of a drawing, a smaller thing drawn no more than so many times as large as its picture has it
LARGER = 2


def folder(video: Path, name: str) -> Path:
    return video / "elements" / name


def source(video: Path, cid: str, row: ElementRow) -> Path:
    """The picture that a row's element is made from."""
    if row.source == "scene":
        where, name = video / "chapters" / cid / "images", row.scenes[0] if row.scenes else "?"
    else:
        where, name = folder(video, row.name), "source"
    if not (file := pictures.find(where, name)):
        raise Fail(f"{row.name}: no picture {where / name}")
    return file


def told(video: Path, name: str) -> dict:
    """cut.json: how the element was cut, and out of what."""
    f = folder(video, name) / "cut.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def due(video: Path, cid: str, row: ElementRow) -> bool:
    """Whether an element is still to be made from its picture as it is now."""
    said = told(video, row.name)
    return said.get("of") != pictures.digest(source(video, cid, row)) or said.get("word") != row.word or said.get("kind") != row.kind


def whole(im: Image.Image, row: ElementRow) -> str:
    """How an element is had from its picture with no outline: "background", "clear" on a transparent ground, "ground" on a pure one, or ""."""
    return ("background" if row.kind == "background" else "clear" if im.mode == "RGBA" and im.getchannel("A").getextrema()[0] < 20 else
            "ground" if row.source == "made" and cutting.ground(pixels(im))[1] >= cutting.FLAT else "")


def unknown(video: Path, cid: str, row: ElementRow) -> bool:
    return not whole(pictures.read(source(video, cid, row)), row)


def outlines(video: Path, cid: str, row: ElementRow) -> list:
    """The outlines that an element was cut by, while its picture and its word are the same."""
    said = told(video, row.name)
    return said.get("outlines", []) if (said.get("of"), said.get("word")) == (pictures.digest(source(video, cid, row)), row.word) else []


def make(video: Path, name: str) -> Path:
    """cut.png from what cut.json says."""
    said, out = told(video, name), folder(video, name) / "cut.png"
    im = pictures.read(video / said["file"])
    if said["way"] == "background":
        im.convert("RGB").save(out)
    elif said["way"] == "clear":
        im.crop(said["box"]).save(out)
    else:
        at = None if said["way"] == "ground" else cutting.mask(im.size, said["outlines"], said["without"])
        piece, said["box"] = cutting.cut(im, at, said["edge"])
        piece.save(out)
    return out


def cut(video: Path, cid: str, row: ElementRow, lines: list, by_hand: bool, without: list, edge: int) -> dict:
    """Makes an element from its picture, by these outlines where it needs any, and writes how in cut.json."""
    file, old = source(video, cid, row), told(video, row.name)
    im = pictures.read(file)
    way = (not by_hand and whole(im, row)) or ("hand" if by_hand else old["way"] if lines and lines == old.get("outlines") else "SAM 3")
    if way in ("hand", "SAM 3") and not lines:
        raise Fail(f'{row.name}: nothing says where it is in {file.name}: with {cutting.KEY} SAM 3 finds it by its word; without it, --outline "x,y x,y …"')
    said = {"file": str(file.relative_to(video)), "of": pictures.digest(file), "chapter": cid, "kind": row.kind, "word": row.word, "way": way, "size": im.size,
            "box": im.getchannel("A").getbbox() if way == "clear" else [0, 0, *im.size], "outlines": lines if way in ("hand", "SAM 3") else [], "without": without, "edge": edge}
    kept = folder(video, row.name)
    kept.mkdir(parents=True, exist_ok=True)
    (kept / "cut.json").write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
    try:
        if way in ("hand", "SAM 3", "ground"):
            piece, said["box"] = cutting.cut(im, None if way == "ground" else cutting.mask(im.size, lines, without), edge)
            piece.save(kept / "cut.png")
            (kept / "cut.json").write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
        else:
            make(video, row.name)
    except Fail as e:
        (kept / "cut.json").unlink()
        raise Fail(f"{row.name}: {e}") from None
    return said


def pixels(im: Image.Image):
    import numpy as np
    return np.asarray(im.convert("RGB"), np.float32) / 255


# ---------- as it is drawn ----------

def drawn_px(said: dict) -> float:
    """How many px of its drawing an element has for one of its picture."""
    x0, y0, x1, y1 = said["box"]
    return min(SIDE / max(x1 - x0, y1 - y0), LARGER)


def lines(video: Path, name: str) -> list[dict]:
    """The lines of an element's drawing.jsonl that can be read (lib/drawing.py says which cannot)."""
    out, f = [], folder(video, name) / "drawing.jsonl"
    for raw in f.read_text(encoding="utf-8").splitlines() if f.is_file() else ():
        with contextlib.suppress(ValueError):
            if raw.strip() and not raw.lstrip().startswith("#") and isinstance(d := json.loads(raw), dict):
                out.append(d)
    return out


def moving(video: Path, name: str) -> list[str]:
    """The joints and the parts of an element's drawing."""
    return [str(d[k]) for d in lines(video, name) for k in ("joint", "part") if k in d]


def drawn_over(video: Path, name: str) -> str:
    """The element whose sheet a drawing took as its own, or nothing."""
    said = next((d["canvas"] for d in lines(video, name) if "canvas" in d), "")
    return said if isinstance(said, str) else ""


def size(video: Path, name: str) -> tuple[int, int]:
    """How large an element's drawing is, in its own px: every place on it is said in them."""
    if said := told(video, name):
        x0, y0, x1, y1 = said["box"]
        return max(1, round((x1 - x0) * drawn_px(said))), max(1, round((y1 - y0) * drawn_px(said)))
    if over := drawn_over(video, name):
        return size(video, over)
    if not (sheet := next((d["canvas"] for d in lines(video, name) if "canvas" in d), None)):
        raise Fail(f"no element {name} in {video / 'elements'}")
    return int(sheet[0]), int(sheet[1])


def cutout(video: Path, name: str) -> Image.Image:
    """An element as it was cut out of its picture, as large as its drawing."""
    f = folder(video, name) / "cut.png"
    im = pictures.read(f if f.is_file() else make(video, name))
    return im if im.size == (wanted := size(video, name)) else im.resize(wanted, Image.LANCZOS)


def image(video: Path, name: str) -> Path:
    """An element's drawing as a picture."""
    out = folder(video, name) / "element.png"
    if not out.is_file():
        size(video, name)
        raise Fail(f"{name} is not drawn yet: python3 tools/vectors.py {video} {name}")
    return out


def larger(video: Path, name: str, k: float) -> Path:
    """The same picture, k px to one of its own: a drawing is as sharp at any size, so VectorCraft draws it again for a scene that comes near."""
    if k <= 1:
        return image(video, name)
    from lib import craft
    wide = min(math.ceil(size(video, name)[0] * k / 320) * 320, 8192)      # one for all the scenes that come about as near
    out = image(video, name).with_name(f"element-{wide}.png")
    if not out.is_file():
        craft.picture(out.with_name("drawing.vectorcraft"), out, wide)
    return out


def digest(video: Path, name: str) -> str:
    """What an element is drawn from, short, but for how many shapes it has: more of them for a later chapter change no scene before it."""
    f = folder(video, name) / "drawn.json"
    return json.loads(f.read_text(encoding="utf-8"))["of"] if f.is_file() else "none"


def seen(video: Path, name: str) -> int:
    """How many px of the frame an element's longer side ever takes, as the rows of all the chapters say; 0 when none does."""
    return max((row.seen for _, plan in plans(video) if (row := plan.elements.get(name))), default=0)


def plans(video: Path) -> list[tuple[str, Plan]]:
    out = []
    for d in sorted((video / "chapters").glob("C[0-9][0-9]")):
        with contextlib.suppress(Fail):
            out.append((d.name, Plan(newest(d, "chapter"), [])))
    return out


def owners(video: Path) -> dict[str, tuple[str, ElementRow]]:
    """Every element that a chapter's plan makes: which chapter, and its row."""
    out = {}
    for cid, plan in plans(video):
        out |= {n: (cid, r) for n, r in plan.elements.items() if r.source != "library" and n not in out}
    return out
