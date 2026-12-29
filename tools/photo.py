#!/usr/bin/env python3
"""A picture put right in PhotoCraft before it is cut: what does not belong goes, damage goes, its own colours come right (stage 03).

  python3 tools/photo.py <video> C01 <name>           # runs the photo.jsonl of this element, or of several, and draws before and after

The steps are elements/<name>/photo.jsonl, one JSON object a line (# starts a comment), carried out in their order on a copy: the picture that was
given stays as it is. Places are px of that picture, as on images.py grid <video> C01 <name>. images.py cut takes what they make.

  {"remove": "812,240 1010,236 1015,420 808,425"}
  {"remove": ["300,80 322,910", "655,120 640,300"], "size": 14}
  {"cmd": "filter.noise.reduceNoise", "params": {"strength": 5, "removeJpegArtifact": true}}
  {"cmd": "filter.noise.dustAndScratches", "params": {"radius": 2, "threshold": 18}, "not": "410,150 620,150 620,430 410,430"}
  {"match": "S01-02", "fade": 40, "in": "300,90 900,90 980,1500 250,1500"}

remove  goes, and is filled from what is around it: what an outline drawn a little outside it holds; or, with "size", what a stroke of so many px
        passes over, along a scratch or on a spot. Several in one list go together, so that none is filled from another.
cmd     any command of PhotoCraft on the picture: tools/commands.py photocraft <word>. "in": inside this outline alone; "not": outside it alone.
match   brings its colours and light near to those of a picture of a scene, or of an element that is made. "fade": how much of its own stays, 0 to
        100. "in": the thing itself where its background is to be cut away, so that the background does not count.

It FAILs a line that cannot be, a command that PhotoCraft refuses, and steps that change the picture's size.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from lib import paths, record

ASKED = ("قبل وبعد، وما تغيّر مكبّرًا: هل ذهب ما أُريد ذهابه وحده، بلا لطخة ولا تكرار مكانه؟ وهل بقي نسيج البشرة والقماش وما كُتب في الصورة الأصلية من تفاصيل؟ "
         "وهل الوجه هو نفسه، بلا أي تغيير؟")


def shown(name: str, before, after, places: list) -> list:
    """Before and after, whole; and side by side at their own size, where something was removed, or in the middle."""
    from lib import sheets
    w, h = (min(480, x) for x in before.size)
    tiles = [(before, f"{name}, before"), (after, "after")]
    for cx, cy in places or [(before.width / 2, before.height / 2)]:
        x, y = (int(min(max(at - side / 2, 0), full - side)) for at, side, full in ((cx, w, before.width), (cy, h, before.height)))
        tiles += [(before.crop((x, y, x + w, y + h)), f"before, at {x},{y}"), (after.crop((x, y, x + w, y + h)), "after")]
    return [sheets.Tile(sheets.small(im, 480, 480), label) for im, label in tiles]


def put_right(video: Path, cid: str, names: list[str]) -> int:
    from lib import library, photocraft, pictures, sheets
    from lib.script import plan_of
    rows, seen, fails = plan_of(video, cid).elements, [], []
    for name in names:
        try:
            if name not in rows or rows[name].source == "library":
                raise paths.Fail(f"«العناصر» of {cid} has no {name} with a picture of its own")
            if not photocraft.script(video, name).is_file():
                raise paths.Fail(f"no {photocraft.script(video, name)}")
            given = library.source(video, cid, rows[name])
            made = photocraft.put_right(video, name, given)
            seen.append(sheets.saved(sheets.grid(shown(name, pictures.read(given), pictures.read(made), photocraft.removed(video, name, given)), 4), video / "chapters" / cid / "images" / "photo" / f"{name}.png"))
            print(f"ok {name}")
        except paths.Fail as e:
            fails.append(str(e))
    if seen:
        sheets.together("before and after", seen, ASKED)
    print("\n".join(f"FAIL {f}" for f in fails) or f"images.py cut {video.name} {cid} cuts them again")
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("chapter")
    ap.add_argument("names", nargs="+", metavar="element")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, " ".join(["photo.py", a.chapter, *a.names]), put_right, video, a.chapter, a.names)


if __name__ == "__main__":
    paths.main(run)
