#!/usr/bin/env python3
"""The acts of an element, in AniCraft: what its drawing does by itself, while the scene places it, lights it and moves the camera (stage 04).

  python3 tools/act.py <video> <name>              # builds the acts of this element that are not built as they are written now
  python3 tools/act.py <video> C01                    # those of every element of the chapter

An act is elements/<name>/<act>.jsonl, one JSON object a line (# starts a comment). It moves the joints and the parts that the element's drawing.jsonl
has, by their names; one that is not where it should be is corrected there, and drawn again (tools/vectors.py). Places are in the element's own
pixels, times are seconds from the start of the act.

  {"act": 2.4, "loop": true}
  {"move": "head", "at": 0.2, "for": 0.7, "to": {"rotation": 6}}
  {"move": "arm", "at": 0.3, "for": 0.6, "to": {"rotation": -35}}
  {"move": "arm.hand", "at": 0.45, "for": 0.6, "to": {"rotation": -12}, "ease": "out"}

act     how long it is. "loop": it ends as it began, and can go on again for as long as the scene shows it. "large", 1 to 2: it is drawn so much
        larger, for a scene that comes near.
move    a joint, with all that it carries, a part, or "body", all of it, about the middle of its foot. "to": how far from its rest, where x, y
        and rotation (degrees, clockwise) are 0 and scale 1; or "by", from where it is. "ease": inOut (default), in, out, linear or hold.

It draws elements/<name>/<act>/look.png: twelve moments of the act.
"""
from __future__ import annotations

import argparse
import json
import re

from lib import paths, record

ASKED = "اللحظات: هل تُرى الحركة وتُفهم، بوزن وتوقيت طبيعيين، ويتبع كل شيء ما يحمله، بلا فجوة ولا كسر عند مفصل؟"


def look(act) -> list:
    from PIL import Image
    from lib import sheets
    files, moments = sorted(act.dir.glob("frame_*.png")), []
    for i in sorted({round(i * (len(files) - 1) / 11) for i in range(12)}):
        with Image.open(files[i]) as im:
            on = Image.new("RGBA", im.size, "#6E7078")
            on.alpha_composite(im.convert("RGBA"))
        moments.append(sheets.Tile(sheets.small(on, 300, 300), f"{i / 30:.2f} s"))
    return [sheets.saved(sheets.grid(moments, 6), act.dir / "look.png")]


def build(video, given: list[str]) -> int:
    from lib import acts, craft, library, sheets
    from lib.script import plan_of
    fails, seen, asked = [], [], {}      # each element, and the acts that its rows name
    for x in given:
        for name, acts_ in [(n, e.acts) for n, e in plan_of(video, x).elements.items() if e.acts] if re.fullmatch(r"C\d{2}", x) else [(x, [])]:
            asked.setdefault(name, []).extend(acts_)
    for name, named in asked.items():
        found = sorted(f.stem for f in library.folder(video, name).glob("*.jsonl") if f.stem != "drawing")
        fails += [f"{name}: no {library.folder(video, name) / a}.jsonl, an act that its row names" for a in dict.fromkeys(named) if a not in found]
        for one in found:
            if not acts.due(video, name, one):
                continue
            where = f"{name}/{one}"
            try:
                act = acts.Act(video, name, one)
                if act.bad:
                    raise paths.Fail("\n".join(f"line {n}: {why}" for n, why in act.bad))
                said, steps = act.build()
                record.passed(video, "AniCraft", where, steps)
                seen += look(act)
                print(f"ok {where}: {act.frames} frames, {said['poses']} poses, {said['shapes']} shapes in AniCraft", flush=True)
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
