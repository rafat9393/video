#!/usr/bin/env python3
"""The acts of an element, in AniCraft: what it does by itself, while the scene places it, lights it and moves the camera (stage 04).

  python3 tools/act.py <video> old-guard              # builds the acts of this element that are not built as they are written now
  python3 tools/act.py <video> C01                    # those of every element of the chapter

An act is elements/<name>/<act>.jsonl, one JSON object a line (# starts a comment). Places are in the element's own pixels, as in
images.py grid <video> C01 <name> --made. Times are seconds from the start of the act.

  {"act": 2.4, "loop": true}
  {"under": "old-guard-armless"}
  {"part": "arm", "outline": "640,380 730,380 735,870 640,870", "pivot": [685, 410]}
  {"part": "hand", "word": "right hand", "pivot": [690, 800], "on": "arm"}
  {"pin": "neck", "x": 450, "y": 360}
  {"pin": "chin", "x": 450, "y": 210}
  {"move": "arm", "at": 0.3, "for": 0.6, "to": {"rotation": -35}}
  {"move": "chin", "at": 0.9, "for": 0.5, "to": {"x": 14, "y": 8}, "ease": "out"}

act     how long it is. "loop": it ends as it began, and can go on again for as long as the scene shows it.
part    a piece that turns, moves and grows as one about its pivot, and carries what is "on" it. Its "outline" is "x,y x,y …", or a list of them;
        or "word", which SAM 3 finds it by. "without": what inside it is not it. "behind": true, it is behind the body. The first is at the back.
under   the same picture of the element without its parts, an element of its own, for a part that leaves much of what is under it bare. With
        none, the body goes on a little way under each part, and across a part that lies all inside it.
pin     a point that the picture is held or bent by, on the body or "on" a part. What is near a pin goes with it, so what stays still beside what
        bends needs pins of its own, which do not move.
move    "to": how far from its rest, where all is 0 and "scale" 1; or "by", from where it is. A part: x, y, rotation, scale; a pin: x, y.
        "ease": inOut (default), in, out, linear or hold. The body is a part too: "body".

It draws elements/<name>/<act>/look.png: the element, its parts apart, and twelve moments of the act.
"""
from __future__ import annotations

import argparse
import json
import re

from lib import paths, record

ASKED = "الأجزاء: هل في كل منها كل ما هو منه وحده، وهل بقي الجسد تحتها سليمًا؟ واللحظات: هل تُرى الحركة وتُفهم، بوزن وتوقيت طبيعيين، بلا فجوة عند مفصل ولا جزء ينجر مع غيره؟"


def look(act) -> list:
    from PIL import Image
    from lib import sheets

    def on(im):
        out = Image.new("RGBA", im.size, "#6E7078")
        out.alpha_composite(im)
        return out
    files = sorted(act.dir.glob("frame_*.png"))
    at = sorted({round(i * (len(files) - 1) / 11) for i in range(12)})
    tiles = [sheets.Tile(sheets.small(on(p.image), 300, 300), name) for name, p in act.parts.items()] if len(act.parts) > 1 else []
    moments = []
    for i in at:
        with Image.open(files[i]) as im:
            moments.append(sheets.Tile(sheets.small(on(im.convert("RGBA")), 300, 300), f"{i / 30:.2f} s"))
    rows = [sheets.grid(tiles, 6)] if tiles else []
    return [sheets.saved(sheets.stack([*rows, sheets.grid(moments, 6)]), act.dir / "look.png")]


def build(video, given: list[str]) -> int:
    from lib import acts, craft, library, sheets
    from lib.script import plan_of
    names, fails, seen = [], [], []
    for x in given:
        names += [n for n, e in plan_of(video, x).elements.items() if e.acts] if re.fullmatch(r"C\d{2}", x) else [x]
    for name in dict.fromkeys(names):
        found = sorted(f.stem for f in library.folder(video, name).glob("*.jsonl") if f.stem != "drawing")
        missing = [a for x in given if re.fullmatch(r"C\d{2}", x) for a in plan_of(video, x).elements[name].acts if a not in found] if name in names else []
        fails += [f"{name}: no {library.folder(video, name) / a}.jsonl, an act that its row names" for a in missing]
        for one in found:
            try:
                acts.made(video, name, one)
                continue
            except paths.Fail:
                pass
            where = f"{name}/{one}"
            try:
                act = acts.Act(video, name, one)
                if act.bad:
                    raise paths.Fail("\n".join(f"line {n}: {why}" for n, why in act.bad))
                steps = act.build()
                record.passed(video, "AniCraft", where, steps)
                seen += look(act)
                print(f"ok {where}: {act.frames} frames", flush=True)
            except acts.Refused as e:
                record.failed(video, "AniCraft", e.command, e.params, e.message, where)
                fails.append(f"{where}: {e.command} {json.dumps(e.params, ensure_ascii=False)}\n    {e.message}\n    takes {craft.catalogue('anicraft').get(e.command)}")
            except paths.Fail as e:
                fails.append(f"{where}: {e}")
    if seen:
        sheets.together("the acts", seen, ASKED)
    print("\n".join(f"FAIL {f}" for f in fails) or "every act is built as it is written")
    return 1 if fails else 0


def run() -> int:
    import stage
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("names", nargs="+", metavar="element or chapter")
    a = ap.parse_args()
    video = paths.video(a.video)
    code = record.timed(video, f"act.py {' '.join(a.names)}", build, video, a.names)
    if not code:
        stage.goes_on(video)
    return code


if __name__ == "__main__":
    paths.main(run)
