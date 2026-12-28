#!/usr/bin/env python3
"""The elements that are drawn, «رسم» in their rows: maps, borders, emblems, ornaments and lines, built in VectorCraft from their scripts (stage 03).

  python3 tools/vectors.py <video> C01                 # every drawing of the chapter that is not made of its script as it is now
  python3 tools/vectors.py <video> <name>      # this one

A drawing is elements/<name>/drawing.jsonl, one JSON object a line (# starts a comment). Its first line is its sheet, in px, and it is drawn on
nothing: what no shape covers stays transparent. The others are VectorCraft's commands (§2 of the skill; tools/commands.py vectorcraft <word>).

  {"canvas": [1600, 1200]}                             the sheet: as large as it will ever be shown
  {"canvas": "<place>"}                                or the sheet of another element, to be drawn over it, on images.py grid <video> C01 <place> --made.
                                                       In a scene it lies where it was drawn: {"add": "<name>", "in": "<place>"}
  {"command": "path.create", "params": {"d": "M100 900 C200 700 380 640 540 720 Z"}, "as": "shape"}
  {"command": "paint.setFill", "params": {"color": "#rrggbb"}}

"as" names what a line makes ("as": ["a", "b"] for several), and "@shape" is its id in any later line. A line that cannot be is said with its number.
"""
from __future__ import annotations

import argparse
import json
import re

from lib import paths, record

ASKED = "كل رسم على داكن وفاتح، وفوق ما رُسم عليه: هل يُعرف ما هو من نظرة وعلى هاتف؟ وهل خطوطه نظيفة متصلة، وبمستوى الصور التي سيقف بينها، لا رسمًا مسطحًا دخل عليها؟"


def read(video, name: str) -> tuple[tuple[int, int], str, list[dict], list[int]]:
    """A drawing's sheet, the element it is drawn over, its steps as VectorCraft takes them, and the line of each."""
    from lib import craft, library
    file = library.folder(video, name) / "drawing.jsonl"
    if not file.is_file():
        raise paths.Fail(f"no {file}")
    size, over, steps, lines, names, bad = None, "", [], [], {}, []

    def ids(v):
        if isinstance(v, dict):
            return {k: ids(x) for k, x in v.items()}
        if isinstance(v, list):
            return [ids(x) for x in v]
        if isinstance(v, str) and v.startswith("@"):
            if v[1:] not in names:
                bad.append(f"line {n}: nothing before it is named {v[1:]}")
            return names.get(v[1:], v)
        return v
    for n, raw in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            d = json.loads(raw)
            if "canvas" in d:
                over = d["canvas"] if isinstance(d["canvas"], str) else ""
                size = library.size(library.image(video, over)) if over else tuple(int(v) for v in d["canvas"])
                continue
            step = {"command": d["command"], "params": ids(d.get("params", {}))}
        except (ValueError, KeyError, TypeError) as e:
            bad.append(f'line {n}: not a step {{"command": ..., "params": {{...}}}}: {type(e).__name__} {e}')
            continue
        if wrong := craft.unfit("vectorcraft", step["command"], step["params"]):
            bad.append(f"line {n}: {step['command']} {json.dumps(d.get('params', {}), ensure_ascii=False)}: {wrong}")
            record.failed(video, "VectorCraft", step["command"], d.get("params", {}), wrong, name)
        where = craft.made(step["command"])
        for i, x in enumerate(d["as"] if isinstance(d.get("as"), list) else [d["as"]] if d.get("as") else []):
            names[x] = f"${len(steps) + 2}." + (f"ids.{i}" if where.startswith("ids") else where)      # after the two steps of draw()
        steps.append(step)
        lines.append(n)
    if not size:
        bad.append('no {"canvas": [width, height]}')
    if not steps and not bad:
        bad.append("it has no steps")
    if bad:
        raise paths.Fail(f"{len(bad)} lines to correct in {file}; VectorCraft was not started\n    " + "\n    ".join(bad))
    return size, over, steps, lines


def due(video, name: str) -> bool:
    from lib import library, pictures
    said = library.folder(video, name)
    kept = said / "drawn.txt"
    return not (said / "element.png").is_file() or not kept.is_file() or kept.read_text(encoding="utf-8") != pictures.digest(said / "drawing.jsonl")


def draw(video, name: str) -> str:
    """Draws one, and answers with what it is drawn over."""
    from lib import craft, library, pictures
    (w, h), over, steps, lines = read(video, name)
    folder = library.folder(video, name)
    first = [{"command": "file.new", "params": {"width": w, "height": h}}, {"command": "paint.setStroke", "params": {"none": True, "defaultsOnly": True}}]      # no black line round every shape
    try:
        craft.draw(first + steps, folder / "drawing.vectorcraft", folder / "element.png", w)
    except craft.Refused as e:
        at = e.number - len(first)
        if not 0 <= at < len(steps):
            raise paths.Fail(f"VectorCraft: {e.message}") from e
        step = steps[at]
        record.failed(video, "VectorCraft", step["command"], step["params"], e.message, name)
        raise paths.Fail(f"line {lines[at]}: {step['command']} {json.dumps(step['params'], ensure_ascii=False)[:400]}\n    {e.message}\n"
                         f"    takes {craft.catalogue('vectorcraft').get(step['command'])}") from e
    record.passed(video, "VectorCraft", name, [(s["command"], s["params"]) for s in steps])
    (folder / "drawn.txt").write_text(pictures.digest(folder / "drawing.jsonl"), encoding="utf-8")
    return over


def run_all(video, given: list[str]) -> int:
    from lib import library, pictures, sheets
    from lib.script import plan_of
    names, fails, tiles = [], [], []
    for x in given:
        names += [n for n, e in plan_of(video, x).elements.items() if e.source == "drawn" and due(video, n)] if re.fullmatch(r"C\d{2}", x) else [x]
    for name in dict.fromkeys(names):
        try:
            over = draw(video, name)
            print(f"ok {name}", flush=True)
        except paths.Fail as e:
            fails.append(f"{name}: {e}")
            continue
        import images
        tiles.append(sheets.Tile(images.shown(video, name), name))
        if over:
            whole = pictures.read(library.image(video, over)).convert("RGBA")
            whole.alpha_composite(pictures.read(library.image(video, name)).convert("RGBA").resize(whole.size))
            tiles.append(sheets.Tile(sheets.small(whole, 860, 420), f"{name} over {over}"))
    if tiles:
        sheets.together("the drawings", sheets.pages([sheets.grid([t], 1) for t in tiles], video / "elements" / "drawings.png", 4), ASKED)
    print("\n".join(f"FAIL {f}" for f in fails) or "every drawing is as its script makes it")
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
