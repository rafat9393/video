#!/usr/bin/env python3
"""The pictures of a chapter: every scene as a collage in one picture, then the elements of the scenes, each cut out of its picture, to be drawn from it (tools/vectors.py).
Every choice is made by looking.

  python3 tools/images.py sheet <video> C01                     # the chapter's scenes, each in one picture, side by side
  python3 tools/images.py cut   <video> C01                     # makes every element of «العناصر» that is not made of its picture as it is now
  python3 tools/images.py cut   <video> C01 <name>           # this one again, after another word in its row
        --edge 14                 px on each side of its outline that may be partly it: more for hair, fur and smoke
        --outline "x,y x,y …"     its outline drawn by hand, on its picture's own pixels; more than once for one of several pieces
        --without "x,y x,y …"     what inside its outline is not it; more than once
  python3 tools/images.py grid  <video> C01 S01-02              # a scene's picture under a grid numbered in its own pixels
  python3 tools/images.py grid  <video> C01 <name>           # the picture that an element is cut out of; --made: the element, in
                                                              # the px of its drawing
        --at 320,100,400,300      a part of it, larger: left, top, width, height

The files, as they are given (png, jpg or webp): chapters/C01/images/S01-01 …, a picture for each scene; elements/<name>/source for each element
that has a picture of its own. A background is taken whole. A thing on a flat green or blue ground is cut by its ground, one with a transparent ground
is taken as it is, and any other by SAM 3, which is asked for the word in its row: «man» is all the men in the picture, «man 2» the second
from the left. With the cuts come the grids of the elements that move by themselves, for their joints.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from lib import paths, record

ASKED = {"scenes": ("كل صورة وحدها أولًا: يُكتب في «الجولات» ما يُرى فيها، كما يسميه من لم يقرأ الاسكربت؛ ثم تُقرأ بطاقتها: هل هو «ماذا نرى»؟ وهل هي كولاج من عناصر كل منها كامل وحده في طبقته، لا لقطة من فيلم، وكل جسد فيها سليم؟\n"
                    "ثم معًا: هل كلها من فيديو واحد، بضوئه وألوانه؟ وهل يختلف كل مشهد عن جاره في تكوينه؟ وهل كل معروف هو نفسه؟"),
         "elements": "كل عنصر على داكن وفاتح، وحافته مكبّرة: هل هو كامل، ولا شيء معه من غيره، وحافته نظيفة بلا هالة ولا قضم؟ فالرسم يأخذه كما هو."}


def shown(video: Path, name: str):
    """What was cut on a dark and on a light ground, and the part of its edge that is most in doubt at its own size."""
    import numpy as np
    from PIL import Image
    from lib import library, sheets
    im = library.cutout(video, name)
    if im.mode != "RGBA":
        return sheets.small(im, 640, 420)
    laid = [Image.alpha_composite(Image.new("RGBA", im.size, c), im) for c in ("#15161A", "#F2F0EA")]
    a = np.asarray(im.getchannel("A"), np.int16)
    soft = ((a > 25) & (a < 230)).astype(np.int32)
    w, h = min(260, im.width), min(260, im.height)
    total = np.pad(soft.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    much = total[h:, w:] - total[:-h, w:] - total[h:, :-w] + total[:-h, :-w] if im.width >= w and im.height >= h else np.zeros((1, 1))
    y, x = np.unravel_index(int(much.argmax()), much.shape)
    near = [sheets.small(p.crop((x, y, x + w, y + h)), 420, 420) for p in laid]
    return sheets.stack([*(sheets.small(p, 420, 420) for p in laid), *near], down=False, gap=6)


def sheet(video: Path, a) -> int:
    from lib import pictures, sheets
    from lib.script import plan_of
    plan, folder, tiles, fails = plan_of(video, a.chapter), video / "chapters" / a.chapter / "images", [], []
    pictures.lighter(folder)
    for s in plan.scenes:
        if file := pictures.find(folder, s.id):
            tiles.append(sheets.Tile(sheets.small(pictures.framed(pictures.read(file)), 760, safe=True), s.id))
        else:
            fails.append(f"{s.id}: no picture in {folder}")
    if tiles:
        sheets.together("the scenes, each whole", sheets.pages([sheets.grid(tiles[k:k + 2], 2) for k in range(0, len(tiles), 2)], folder / "sheet.png", 3), ASKED["scenes"])
    print("\n".join(f"FAIL {f}" for f in fails) or "every scene has its picture")
    return 1 if fails else 0


def board(video: Path, cid: str, plan) -> list[Path]:
    """Every element that a chapter cut out of a picture, under its name."""
    from lib import library, sheets
    rows = []
    for name, row in plan.elements.items():
        if row.source not in ("library", "drawn") and library.told(video, name):
            wide, high = library.size(video, name)
            rows.append(sheets.grid([sheets.Tile(shown(video, name), f"{name}  {wide}×{high} px  {row.said}")], 1))
    return sheets.pages(rows, video / "chapters" / cid / "images" / "elements.png", 3) if rows else []


def cut(video: Path, a) -> int:
    from lib import cutting, library, pictures, sheets
    from lib.script import plan_of
    plan, fails = plan_of(video, a.chapter), []
    rows = {r.name: r for r in plan.elements.values() if r.source in ("scene", "made", "web")}
    if strange := [n for n in a.names if n not in rows]:
        raise paths.Fail(f"«العناصر» of {a.chapter} has no {', '.join(strange)} that is cut out of a picture")
    if (a.outline or a.without or a.edge) and len(a.names) != 1:
        raise paths.Fail("--outline, --without and --edge are of one element")
    drawn, without = ([cutting.outline(x) for x in given or []] for given in (a.outline, a.without))
    pictures.lighter(video / "chapters" / a.chapter / "images")
    for name in rows:
        pictures.lighter(library.folder(video, name))
    wanted, asked = {}, {}      # each element with its outlines, once they are known; and what SAM 3 is asked for in each picture
    for name in a.names or rows:
        try:
            if a.names or library.due(video, a.chapter, rows[name]):
                wanted[name] = drawn or library.outlines(video, a.chapter, rows[name])
                if not wanted[name] and library.unknown(video, a.chapter, rows[name]):
                    asked.setdefault(library.source(video, a.chapter, rows[name]), []).append(name)
        except paths.Fail as e:
            fails.append(str(e))
    for file, names in asked.items() if cutting.key() else ():
        try:
            finds = cutting.ask(pictures.read(file), list(dict.fromkeys(cutting.split(rows[n].word)[0] for n in names)))
            for n in names:
                if not (found := cutting.chosen(finds, rows[n].word)):
                    fails.append(f"{n}: SAM 3 found no «{rows[n].word}» in {file.name}: another word in its row, or its outline by hand")
                wanted[n] = found or []
        except paths.Fail as e:
            fails.append(f"{file.name}: {e}")
    for name, outlines in wanted.items():
        try:
            said = library.cut(video, a.chapter, rows[name], outlines, bool(drawn), without, a.edge)
            print(f"ok {name}: {said['way']}, {said['box'][2] - said['box'][0]}×{said['box'][3] - said['box'][1]} px")
        except paths.Fail as e:
            fails.append(str(e))
    if seen := board(video, a.chapter, plan):
        sheets.together("the elements", seen, ASKED["elements"])
    if moving := [n for n in (a.names or rows) if rows[n].acts and library.told(video, n)]:
        sheets.together("what moves by itself, under its grid, for its joints and its parts in drawing.jsonl", [ruled(video, a.chapter, n) for n in moving])
    print("\n".join(f"FAIL {f}" for f in fails) or "every element that is cut out of a picture is made")
    return 1 if fails else 0


def ruled(video: Path, cid: str, name: str, at: tuple | None = None) -> Path:
    """An element under a grid in the px of its drawing."""
    from lib import library, pictures, sheets
    im = library.cutout(video, name) if library.told(video, name) else pictures.read(library.image(video, name))
    return sheets.saved(pictures.ruled(im, at), video / "chapters" / cid / "images" / "grid" / f"{name}-made{'-' + '-'.join(map(str, at)) if at else ''}.png")


def grid(video: Path, a) -> int:
    from lib import library, pictures, sheets
    from lib.script import SCENE, plan_of
    at = tuple(int(x) for x in a.at.split(",")) if a.at else None
    if SCENE.fullmatch(a.name):
        file = pictures.find(video / "chapters" / a.chapter / "images", a.name)
    elif a.made or a.name not in (rows := plan_of(video, a.chapter).elements) or rows[a.name].source in ("library", "drawn"):
        sheets.together(f"{a.name} under its grid", [ruled(video, a.chapter, a.name, at)])
        return 0
    else:
        file = library.source(video, a.chapter, rows[a.name])
    if not file:
        raise paths.Fail(f"no picture {a.name}")
    out = video / "chapters" / a.chapter / "images" / "grid" / (a.name + (f"-{a.at.replace(',', '-')}" if at else "") + ".png")
    sheets.together(f"{a.name} under its grid", [sheets.saved(pictures.ruled(pictures.read(file), at), out)])
    return 0


def run() -> int:
    import stage
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("sheet", sheet), ("cut", cut), ("grid", grid)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.add_argument("chapter")
        p.set_defaults(fn=fn, names=[])
        if name == "cut":
            p.add_argument("names", nargs="*", metavar="element")
            p.add_argument("--edge", type=int, default=0)
            p.add_argument("--outline", action="append")
            p.add_argument("--without", action="append")
        if name == "grid":
            p.add_argument("name")
            p.add_argument("--made", action="store_true")
            p.add_argument("--at")
    a = ap.parse_args()
    video = paths.video(a.video)
    code = record.timed(video, " ".join(["images.py", a.cmd, a.chapter, *a.names]), a.fn, video, a)
    if a.cmd != "grid" and not code:
        stage.goes_on(video)
    return code


if __name__ == "__main__":
    paths.main(run)
