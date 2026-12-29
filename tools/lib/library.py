"""The elements of the video, elements/<name>/, each made once and used by any chapter: a background that fills the frame, or a thing cut out of
its picture. What is given stays beside what is made of it: source.png (or jpg, webp), photo.jsonl where it was put right first, cut.json; and element.png."""
from __future__ import annotations

import functools
import json
from pathlib import Path

from PIL import Image

from lib import cutting, photocraft, pictures
from lib.paths import Fail, newest
from lib.script import ElementRow, Plan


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


def picture(video: Path, cid: str, row: ElementRow) -> Path:
    """The picture that a row's element is cut out of: its source, or what PhotoCraft made of it."""
    return photocraft.put_right(video, row.name, source(video, cid, row))


def given(video: Path, cid: str, row: ElementRow) -> str:
    """What an element is made of, short: its picture, and what is done to it before it is cut."""
    script = photocraft.script(video, row.name)
    return pictures.digest(source(video, cid, row), *([script] if script.is_file() else []))


def told(video: Path, name: str) -> dict:
    """cut.json: how the element was cut, and out of what."""
    f = folder(video, name) / "cut.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def due(video: Path, cid: str, row: ElementRow) -> bool:
    """Whether an element is still to be made from its picture as it is now."""
    said = told(video, row.name)
    return said.get("of") != given(video, cid, row) or said.get("word") != row.word or said.get("kind") != row.kind


def whole(im: Image.Image, row: ElementRow) -> str:
    """How an element is had from its picture with no outline: "background", "clear" on a transparent ground, "ground" on a pure one, or ""."""
    return ("background" if row.kind == "background" else "clear" if im.mode == "RGBA" and im.getchannel("A").getextrema()[0] < 20 else
            "ground" if row.source == "made" and cutting.ground(pixels(im))[1] >= cutting.FLAT else "")


def unknown(video: Path, cid: str, row: ElementRow) -> bool:
    return not whole(pictures.read(picture(video, cid, row)), row)


def outlines(video: Path, cid: str, row: ElementRow) -> list:
    """The outlines that an element was cut by, while its picture and its word are the same."""
    said = told(video, row.name)
    return said.get("outlines", []) if (said.get("of"), said.get("word")) == (given(video, cid, row), row.word) else []


def make(video: Path, name: str) -> Path:
    """element.png from what cut.json says."""
    said, out = told(video, name), folder(video, name) / "element.png"
    im = pictures.read(photocraft.put_right(video, name, video / said["file"]))
    if said["way"] == "background":
        im.convert("RGB").save(out)
    elif said["way"] == "clear":
        im.crop(said["box"]).save(out)
    else:
        piece, said["box"] = taken(video, name, im, said)
        piece.save(out)
    return out


def taken(video: Path, name: str, im: Image.Image, said: dict) -> tuple[Image.Image, tuple]:
    """A thing out of its picture, as cut.json says, and where it was in it."""
    if said["way"] == "ground":
        return cutting.cut(im, None)
    soft = photocraft.hair(video, name, im, said["outlines"], said["without"], said["hair"], said["brush"]) if said.get("hair") else None
    return cutting.cut(im, cutting.mask(im.size, said["outlines"], said["without"]), said["edge"], soft)


def cut(video: Path, cid: str, row: ElementRow, lines: list, by_hand: bool, without: list, edge: int, hair: list, brush: int) -> dict:
    """Makes an element from its picture, by these outlines where it needs any, and writes how in cut.json."""
    file, old = source(video, cid, row), told(video, row.name)
    im = pictures.read(picture(video, cid, row))
    way = (not by_hand and whole(im, row)) or ("hand" if by_hand else old["way"] if lines and lines == old.get("outlines") else "SAM 3")
    if way in ("hand", "SAM 3") and not lines:
        raise Fail(f'{row.name}: nothing says where it is in {file.name}: with {cutting.KEY} SAM 3 finds it by its word; without it, --outline "x,y x,y …"')
    if hair and way not in ("hand", "SAM 3"):
        raise Fail(f"{row.name}: --hair is of a cut by an outline; this one is cut by its ground")
    said = {"file": str(file.relative_to(video)), "of": given(video, cid, row), "chapter": cid, "kind": row.kind, "word": row.word, "way": way, "size": im.size,
            "box": im.getchannel("A").getbbox() if way == "clear" else [0, 0, *im.size], "outlines": lines if way in ("hand", "SAM 3") else [], "without": without, "edge": edge, "hair": hair, "brush": brush}
    kept = folder(video, row.name)
    kept.mkdir(parents=True, exist_ok=True)
    (kept / "cut.json").write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
    try:
        if way in ("hand", "SAM 3", "ground"):
            piece, said["box"] = taken(video, row.name, im, said)
            piece.save(kept / "element.png")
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


def image(video: Path, name: str) -> Path:
    """An element's picture, made again if it is not there."""
    out = folder(video, name) / "element.png"
    if not out.is_file():
        if told(video, name):
            make(video, name)
        else:
            raise Fail(f"no element {name} in {video / 'elements'}")
    return out


@functools.cache
def size(file: Path) -> tuple[int, int]:
    with Image.open(file) as im:
        return im.size


def owners(video: Path) -> dict[str, tuple[str, ElementRow]]:
    """Every element that a chapter's plan makes: which chapter, and its row."""
    out = {}
    for d in sorted((video / "chapters").glob("C[0-9][0-9]")):
        try:
            plan = Plan(newest(d, "chapter"), [])
        except Fail:
            continue
        out |= {n: (d.name, r) for n, r in plan.elements.items() if r.source != "library" and n not in out}
    return out
