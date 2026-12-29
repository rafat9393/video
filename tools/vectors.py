#!/usr/bin/env python3
"""The elements of a chapter drawn in VectorCraft (stage 03): each one's picture turns by itself into rich shapes, a drawing of its own that is then
corrected, parted and jointed there, and that AniCraft moves and the scenes show.

  python3 tools/vectors.py <video> C01                 # every element of the chapter that is not drawn as it is now
  python3 tools/vectors.py <video> <name>      # this one

An element out of a picture needs no script to be drawn. What it needs besides is elements/<name>/drawing.jsonl, one JSON object a line (# starts a
comment), its places in the element's own pixels, on images.py grid <video> C01 <name> --made; so does an element that is drawn from nothing, «رسم».

  {"joint": "head", "at": [450, 520], "to": [455, 120]}
  {"joint": "arm.hand", "at": [690, 800], "to": [700, 940]}
  {"part": "wheel", "outline": "640,380 730,380 735,870 640,870", "pivot": [685, 620]}
  {"colors": {"tint": "#rrggbb", "much": 0.4, "contrast": 1.1}, "word": "coat"}
  {"detail": 1.5}
  {"under": "<name-2>"}

joint    where the drawing bends in one piece: "at" is the middle of the joint, and "to" the end of what it moves. What one carries has its name
         after a dot: arm.hand is carried by arm. Cloth, a flag and a long tail take a few, one on another.
part     a piece that is not one with the rest at its edge, and turns about its "pivot" as it is, a wheel, a door, a sword. Its "outline" is
         "x,y x,y …", or a list of them; or "word", which SAM 3 finds it by. "without": what inside it is not it. "behind": true, it is behind the
         rest. What was under it goes on beneath it; arm.sword is carried by arm.
under    the same picture of the element without its parts, an element of its own, for a part that leaves much of what is under it bare.
colors   on the whole element, or where its "outline" or "word" is: "light", "contrast", "saturation", times as much; "tint", a colour that takes the
         place of its own, "much" of it (0 to 1). Its lights and shades stay.
detail   times as many shapes as it would have for how large it is seen (its row), for a face or a pattern that came out poor.
command  VectorCraft's own, on what is drawn: {"command": "path.create", "params": {"d": "M100 900 C200 700 380 640 540 720 Z"}, "as": "shape"}, then
         {"command": "paint.setFill", "params": {"color": "#rrggbb"}}. "as" names what a line makes ("as": ["a", "b"] for several), and "@shape" is its
         id in any later line. The others: tools/commands.py vectorcraft <word>.
canvas   the first line of what is drawn from nothing, with command lines alone after it, and joints: {"canvas": [1600, 1200]}, its sheet, in px; or
         {"canvas": "<element>"}, the sheet of another, to be drawn over it. In a scene it lies where it was drawn: {"add": "<name>", "in": "<element>"}

A line that cannot be is said with its number.
"""
from __future__ import annotations

import argparse
import os
import re
from concurrent.futures import ProcessPoolExecutor

from lib import paths, record

ASKED = ("كل رسم بجانب صورته، ثم الموضع الذي ابتعد فيه عنها أكثر: هل هو هو نفسه من نظرة، بوجهه ونظرته ومادته ودرجات ضوئه؟ وهل حوافه نظيفة؟\n"
         "وما يتحرك، مدارًا في الجهتين: هل ينثني من موضعه الصحيح، ومعه كل ما هو منه وحده، بلا فجوة ولا شيء ينجر معه؟")
BEND, TURN = 25, 15      # degrees that a joint and a part are shown turned


def draw(video, name: str) -> tuple:
    """Draws one, in a process of its own: what it made, or what stopped it, and what VectorCraft refused."""
    from lib import drawing
    one = None
    try:
        one = drawing.Drawing(video, name)
        return name, one.build(), "", one.refused, [(s["command"], s["params"]) for s in one.steps]
    except paths.Fail as e:
        return name, None, str(e), one.refused if one else [], []


def seen(video, name: str, row=None) -> list:
    """An element's drawing beside its picture, and where the two are farthest apart; then each joint and each part turned both ways."""
    import numpy as np
    from PIL import Image
    from lib import cutting, library, pictures, rig, sheets
    im = pictures.read(library.image(video, name)).convert("RGBA")

    def on(im, ground="#6E7078"):
        out = Image.new("RGBA", im.size, ground)
        out.alpha_composite(im.convert("RGBA"))
        return out
    if library.told(video, name):
        was = library.cutout(video, name)
        a, b = (np.asarray(on(x).convert("RGB"), np.float32) for x in (was, im))
        r = min(150, min(im.size) // 2 - 1)
        off = cutting.box(np.abs(cutting.box(a - b, 2)).sum(-1), r) if r > 0 else np.zeros(im.size[::-1])
        y, x = (int(np.clip(v, r, end - r - 1)) for v, end in zip(np.unravel_index(off.argmax(), off.shape), off.shape)) if r > 0 else (0, 0)
        near = (x - r, y - r, x + r, y + r) if r > 0 else (0, 0, *im.size)
        rows = [sheets.stack([*(sheets.small(on(p), 420, 420) for p in (was, im)), *(sheets.small(on(p).crop(near), 420, 420) for p in (was, im))], down=False, gap=6)]
    else:
        rows = [sheets.stack([sheets.small(on(im, c), 420, 420) for c in ("#15161A", "#F2F0EA")], down=False, gap=6)]
        if over := library.drawn_over(video, name):
            whole = pictures.read(library.image(video, over)).convert("RGBA")
            whole.alpha_composite(im.resize(whole.size))
            rows[0] = sheets.stack([rows[0], sheets.small(whole, 840, 420)], down=False, gap=6)
    said = [sheets.Tile(rows[0], f"{name}  {im.width}×{im.height} px" + (f"  {row.said}" if row else ""))]
    if (folder := library.folder(video, name) / "rig").is_dir():
        r, tiles = rig.Rig(folder), []
        for what in (n for n in r.said if n != rig.BODY):
            for by in (-BEND, BEND) if what in r.joints else (-TURN, TURN):
                own = r.turned(what, by)
                boxes = [r.reach(what, o) for o in (own, {})]
                x0, y0, x1, y1 = (f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
                side = max(x1 - x0, y1 - y0, 0.25 * max(r.size)) * 1.2
                at = ((x0 + x1 - side) / 2, (y0 + y1 - side) / 2, side, side)
                tiles.append(sheets.Tile(sheets.small(on(r.picture(own, at, 340 / side)), 340, 340), f"{what} {by:+d}°"))
        said.append(sheets.Tile(sheets.grid(tiles, 6, 6), "ما يتحرك منه، مدارًا في الجهتين"))
    return [sheets.grid([t], 1) for t in said]


def run_all(video, given: list[str]) -> int:
    from lib import drawing, library, sheets
    from lib.script import plan_of
    names, rows, fails, tiles = [], {}, [], []
    for x in given:
        if not re.fullmatch(r"C\d{2}", x):
            names.append(x)
            continue
        for n, e in plan_of(video, x).elements.items():
            rows[n] = e
            if e.source != "drawn" and not library.told(video, n):
                fails.append(f"{n}: not cut out of its picture yet: images.py cut {video} {x}" if e.source != "library" else f"{n}: no chapter made it")
            elif drawing.due(video, n):
                names.append(n)
    names = list(dict.fromkeys(names))
    with ProcessPoolExecutor(min(os.cpu_count() or 1, 4, max(len(names), 1))) as pool:
        for name, said, why, refused, steps in pool.map(draw, [video] * len(names), names):
            for step in refused:
                record.failed(video, "VectorCraft", *step, name)
            if why:
                fails.append(f"{name}: {why}")
                continue
            record.passed(video, "VectorCraft", name, steps)
            tiles += seen(video, name, rows.get(name))
            print(f"ok {name}: {said['shapes']} shapes", flush=True)
            if name in rows and rows[name].acts and not (library.folder(video, name) / "rig").is_dir():
                fails.append(f"{name}: its row has {', '.join(rows[name].acts)}, and no joint and no part in {library.folder(video, name) / 'drawing.jsonl'} says what moves")
    if tiles:
        sheets.together("the drawings", sheets.pages(tiles, video / "elements" / "drawings.png", 4), ASKED)
    print("\n".join(f"FAIL {f}" for f in fails) or "every element is drawn as it is now")
    return 1 if fails else 0


def run() -> int:
    import stage
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("names", nargs="+", metavar="element or chapter")
    a = ap.parse_args()
    video = paths.video(a.video)
    code = record.timed(video, f"vectors.py {' '.join(a.names)}", run_all, video, a.names)
    if not code:
        stage.goes_on(video)
    return code


if __name__ == "__main__":
    paths.main(run)
