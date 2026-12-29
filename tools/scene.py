#!/usr/bin/env python3
"""The scenes of a chapter in EffectCraft: composed in depth from their elements (stage 03), then in motion, and rendered (stage 04).

  python3 tools/scene.py look   <video> S01-02 S01-03          # builds these, checks them, and draws the moments of each; or C01, all of them
  python3 tools/scene.py render <video> C01                    # renders every scene that is not rendered as it is written now, and the chapter with
                                                               # the voice, chapters/C01/preview-v1.mp4

A scene is chapters/C01/scenes/S01-02/scene.jsonl, one JSON object a line (# starts a comment); it is written once, and gains its motion in
stage 04. Times are seconds from the scene's start, or a line of the voice: "L01-02" (it starts), "L01-02.end", "L01-02+0.3". Places are px of the
1920×1080 frame, as they are seen before the camera moves; "depth" is how far behind the frame a thing stands (below 0, in front of it): what is far
moves less than what is near when the camera moves. What is added later stands before what was added earlier when both are as far.

look draws build/look.png in the scene's folder, its picture and its moments; build/motion.png, a frame every part of a second; and build/parts.png,
the parts of its elements apart. It FAILs a line that cannot be, a text of the scene without its line, letters outside the safe area, or that 4.5:1 or
something in front hides, a picture shown at over twice its own size, and a moment on which the frame is not full.

§1 What stands in it

  {"add": "<background>", "depth": 1500}
  {"add": "<name>", "x": 620, "y": 640, "size": 900, "depth": 200}
  {"solid": "haze", "color": "#1A2230", "depth": 600, "alpha": 0.4, "blend": "Screen"}
  {"line": "route", "points": [[420, 300], [610, 340, 540, 260, 680, 420], [900, 380]], "in": "<background>", "color": "#rrggbb", "width": 7}
  {"text": "T01-01", "x": 1330, "y": 300, "depth": -100, "at": "L01-02"}
  {"light": "key", "kind": "Point", "x": 400, "y": 200, "depth": -600, "color": "#rrggbb", "intensity": 110}
  {"camera": {"zoom": 1.05, "aperture": 30, "focus": 200}}
  {"style": "innerShadow", "on": "<name>", "as": "rim", "values": {"blendMode": "Linear Dodge (Add)", "color": "#rrggbb", "opacity": 90, "useGlobalLight": false, "angle": 200, "distance": 10, "size": 16}}
  {"effect": "Fractal Noise", "on": "haze", "values": {"contrast": 140, "transform/scale": 300}}
  {"remove": "<name>", "at": "L01-04"}
  {"cmd": "layer.setSwitch", "params": {"layers": ["@<name>"], "switch": "motionBlur", "value": true}}

add     an element of «العناصر». "size": px of its longer side. With no place said, a background fills the frame, and a thing cut out of this scene's picture
        stands where it was in it. "anchor": the point of it that x, y are of, and that it turns and grows about, [0.5, 1] its middle at the foot.
        "flip": true, it faces the other way.
solid   a sheet of one colour over the whole frame and past it, for light, haze and dust; "size": [w, h] another.
line    a line that can draw itself: a point is [x, y], or [x, y, in x, in y, out x, out y] with the handles of its curve. "closed": true, and
        then "fill": "#rrggbb", an area on a map
text    a text of «النص على الشاشة», its middle at x, y; "size": 1.2 times its own. "ink", "accent": other colours than the style's.
All these take: "depth", "rotation", "alpha", "tilt" and "turn" (degrees, about the lines across and down it), "at", "until", "blend", "as" (a name of
its own, for one more of the same), and "in": what carries it from then on. The places of what is in another are in that one's own px, as on
images.py grid <video> C01 <name> --made; its depth is from that one.
light   Point, Spot, Parallel, Ambient. Once there is one, what stands is lit by the lights alone. "aim": [x, y, depth]; "values": the rest it takes.
camera  how it stands before it moves: x, y (what of the frame is in the middle), zoom, roll, tilt, turn; "aperture": the blur, in px, of what is
        very far from the depth in "focus"; 0 is sharp all over.
effect, style   on one thing, a list of them, or (an effect) the "scene" with all in it. Their names and values: tools/commands.py effects <word>, and
        commands.py styles <name>; a point is [x, y] as parts of the picture's width and height.
cmd     any other command of EffectCraft, last: "@name" is the thing's layer, and in a list all of them; "@name rig" what carries it.

§2 How it moves

  {"move": "camera", "at": 0, "for": 7, "to": {"zoom": 1.2, "x": 1010}, "ease": "inOut"}
  {"move": "haze", "at": 0, "for": 7, "by": {"x": 120}, "ease": "linear"}
  {"swap": "<name>", "to": "<name-2>", "at": 4.2}
  {"sound": "<what is heard>", "at": 2.1}
  {"part": "arm", "of": "<name>", "outline": "640,380 730,380 735,870 640,870", "pivot": [685, 410]}
  {"part": "hand", "of": "arm", "word": "right hand", "pivot": [690, 800]}
  {"move": "arm", "at": "L01-02", "for": 0.6, "to": {"rotation": -35}}
  {"pin": "neck", "of": "<name>", "x": 450, "y": 360}
  {"pin": "chin", "of": "<name>", "x": 450, "y": 210}
  {"move": "chin", "at": 1.2, "for": 0.5, "by": {"x": 14, "rotation": 6}}
  {"move": "<a flag's pin>", "for": 1.8, "by": {"y": 16}, "ease": "wave"}

move    "to", where it ends, "by", how far it goes, "from", where it starts; "ease": inOut (default), in, out, linear, hold; or wave: "by"
        so far to each side, there and back every "for" seconds, to the end or "until". Of a thing: x, y, scale (1, as it was placed), depth, rotation,
        alpha, tilt, turn, and a line's "draw" (0 to 1); of a part or a pin: x, y, rotation and scale, from how it stands in the picture (0, and 1);
        the camera's; a light's x, y, depth, intensity; and the numbers in "values" of an effect or a style, by its name in "as". Two moves of one
        value do not overlap.
swap    another element takes its place, its scale and its motion; the parts and pins written after it are its own.
part    a piece of an element, or "of" a part, that turns, moves and grows as one about its "pivot" and carries what is of it. Its "outline" is
        "x,y x,y …" in the element's own px (images.py grid <video> C01 <name> --made), or a list of them; or "word", which SAM 3 finds it by. "without":
        what inside it is not it. "behind": true, it is behind the body. The first is at the back. The body goes on under a part wherever it is
        on both sides of it; what else a part leaves bare is "under" on the element's "add", the name of the same picture without it.
pin     a point that the picture of an element, or of a part, is held or bent by. What is near a pin goes with it, and what no pin holds follows
        the nearest: beside a pin that moves stand pins that do not.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from lib import paths, record

ASKED = ("اللحظات: هل يُعرف في كل منها ما يُقال فيها وحدها، بلا كلام؟ وهل تعرف العين أين تنظر أولًا، ويُرى تباعد الطبقات، ويبدو كل ما فيها من عمل واحد؟\n"
         "وتتابعها: هل يحدث «التحول» أمام العين ما دام الكلام، ويُرى على هاتف؟ وهل لما يتحرك بأجزائه وزن، بلا فجوة عند مفصل، ولا جزء ناقص أو ينجر مع غيره؟")
EMPTY = 0.002      # of the frame


def built(scene, fx, out: Path):
    """A scene in an EffectCraft session, or what is wrong in it."""
    from lib.build import Builder
    from lib.effectcraft import Refused
    from lib.scene import Plan
    plan = Plan(scene)
    if plan.errors:
        return None, [f"{scene.id} line {n}: {why}" if n else f"{scene.id}: {why}" for n, why in plan.errors]
    out.mkdir(parents=True, exist_ok=True)
    for x in out.iterdir():      # all but the sheets, which say what is as it was
        shutil.rmtree(x) if x.is_dir() else x.unlink() if x.name not in ("look.png", "motion.png", "parts.png", "still.png") else None
    b, fails = Builder(plan, fx, out), []
    b.build()
    for n, e in b.refused:
        said = str(e)
        if isinstance(e, Refused):
            record.failed(scene.video, "EffectCraft", e.command, e.params, e.message, scene.id)
            said = e.told("effectcraft")
        fails.append(f"{scene.id} line {n}: {said}" if n else f"{scene.id}: {said}")
    if not fails:
        record.passed(scene.video, "EffectCraft", scene.id, fx.steps)
        fx.run("file.saveAs", path=str(out / "scene.ecproj"))
    return b, fails


def frame(b, f: int, file: Path, wide: int = 0, clear: bool = False):
    from PIL import Image
    from lib.frame import FPS
    b.fx.tool("render_frame", comp=b.comp, time=f / FPS, max_side=wide, path=str(file), inline=False, transparent=clear)
    with Image.open(file) as im:
        return im.convert("RGBA" if clear else "RGB")


def unread(b, out: Path) -> list[str]:
    """The texts that cannot be read while they are still: letters outside the safe area, and those that do not stand out, or that something hides."""
    import numpy as np
    from PIL import ImageFilter
    from lib.frame import CONTRAST, FPS, SAFE, contrast
    fails = []
    texts = [i for i in b.p.items.values() if i.kind == "text"]
    pictures = [x for name, layers in b.layers.items() for x in layers]
    others = lambda mine: [x for x in (*pictures, *filter(None, [b.adjust])) if x not in mine]
    show = lambda layers, on: b.fx.run("layer.setSwitch", layers=layers, switch="video", value=on) if layers else None
    for t in texts:
        mine, frames = b.layers[t.name], b.p.reads(t)
        if not frames or frames[-1] - frames[0] < 0.6 * FPS:
            fails.append(f"{t.name}: it is never still and whole for as long as it takes to read")
            continue
        for f in dict.fromkeys(frames):
            whole = np.asarray(frame(b, f, out / "a.png"))
            show(mine, False)
            behind = np.asarray(frame(b, f, out / "b.png").filter(ImageFilter.GaussianBlur(1.5)))
            show(mine, True)
            show(others(mine), False)
            letters = np.asarray(frame(b, f, out / "c.png", clear=True).getchannel("A"))
            show(others(mine), True)
            ys, xs = np.nonzero(letters > 40)
            if not len(ys):
                fails.append(f"{t.name}: nothing of it is seen at {f / FPS:.2f} s")
                break
            box = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
            if box[0] < SAFE[0] or box[1] < SAFE[1] or box[2] > SAFE[2] or box[3] > SAFE[3]:
                fails.append(f"{t.name}: at {f / FPS:.2f} s its letters lie at x {box[0]}–{box[2]}, y {box[1]}–{box[3]}, outside x {SAFE[0]}–{SAFE[2]}, y {SAFE[1]}–{SAFE[3]}")
                break
            on = letters >= 0.95 * letters.max()
            ratio = contrast(whole, behind)[on]
            low = float(np.quantile(ratio, 0.04))
            if low < CONTRAST:
                at = np.argwhere(on)[ratio <= low]
                y, x = at.mean(0)
                fails.append(f"{t.name}: at {f / FPS:.2f} s it stands out by {low:.1f}:1 near x {x:.0f}, y {y:.0f}, of {CONTRAST}:1 at least: "
                             "another colour or place, a calmer ground behind it, or nothing in front of it")
                break
    for x in "abc":
        (out / f"{x}.png").unlink(missing_ok=True)
    return fails


def bare(b, out: Path) -> list[str]:
    """The moments on which the frame is not full."""
    import numpy as np
    from PIL import Image
    from lib.frame import FPS
    n = b.frames
    frames = sorted({round(i * (n - 1) / 15) for i in range(16)})
    got = b.fx.tool("render_frame", comp=b.comp, times=[f / FPS for f in frames], columns=4, labels=False, max_side=240, path=str(out / "bare.png"), inline=False, transparent=True)
    with Image.open(out / "bare.png") as im:
        a = np.asarray(im.convert("RGBA").getchannel("A"))
    (out / "bare.png").unlink()
    w, h, fails = got["cellWidth"], got["cellHeight"], []
    for i, f in enumerate(frames):
        cell = a[(i // got["columns"]) * (a.shape[0] // got["rows"]):, (i % got["columns"]) * (a.shape[1] // got["columns"]):][:h, :w]
        hole = cell < 250
        if hole.mean() > EMPTY:
            y, x = np.argwhere(hole).mean(0)
            side = "left" if x < w * 0.35 else "right" if x > w * 0.65 else "top" if y < h * 0.35 else "bottom" if y > h * 0.65 else "middle"
            fails.append(f"at {f / FPS:.2f} s the frame is not full, at its {side} ({hole.mean():.1%}): a larger background, or the camera stays nearer to its middle")
            break
    return fails


def drawn(b, out: Path) -> list[Path]:
    from lib import pictures, sheets
    from lib.frame import FPS
    from lib.script import field
    sc, plan = b.p.scene, b.p
    given = pictures.find(sc.video / "chapters" / sc.cid / "images", sc.id)
    tiles = [sheets.Tile(sheets.small(pictures.framed(pictures.read(given)), 640), f"{sc.id}, its picture")] if given else []
    moments = plan.moments(8 if given else 9)
    tiles += [sheets.Tile(sheets.small(frame(b, f, out / "m.png", 640), 640, safe=True), f"{sc.id}  {f / FPS:.2f} s") for f in moments]
    (out / "m.png").unlink()
    texts = [f for i in plan.items.values() if i.kind == "text" for f in plan.reads(i)[-1:]]
    frame(b, max(texts) if texts else moments[len(moments) // 2], out / "still.png")
    from lib.script import script_of
    lines = script_of(sc.video).lines
    said = [" ".join(lines[x].text for x in sc.lines), f"التحول: {field(plan.chapter.card(sc.id), 'التحول') or ''}"]
    look = [sheets.saved(sheets.under(sheets.grid(tiles, 3), said), out / "look.png")]
    if parts := [sheets.Tile(sheets.small(p.image, 300, 300, ground="#6E7078"), name) for i in plan.items.values() for s in i.shows if s.rig and len(s.rig.parts) > 1 for name, p in s.rig.parts.items() if p.image]:
        look.append(sheets.saved(sheets.grid(parts, 6), out / "parts.png"))
    if not any(t.changes() for t in plan.names.values()) and not any(len(i.shows) > 1 for i in plan.items.values()):
        return look
    step = max(1, round(b.frames / 36))
    b.fx.tool("render_frame", comp=b.comp, times=[f / FPS for f in range(0, b.frames, step)][:64], columns=6, max_side=320, path=str(out / "motion.png"), inline=False)
    return [*look, out / "motion.png"]


def board(video, cid: str, file: Path) -> int:
    """The chapter's scenes, each beside its picture, for their gate."""
    from lib import chapters, pictures, sheets
    from lib.script import script_of
    lines, rows = script_of(video).lines, []
    for s in chapters.scenes(video, cid):
        given = pictures.find(video / "chapters" / cid / "images", s.id)
        pair = [sheets.Tile(sheets.small(pictures.framed(pictures.read(given)), 900), f"{s.id}، صورته")] if given else []
        pair.append(sheets.Tile(sheets.small(pictures.read(folder(s) / "still.png"), 900), f"{s.id}، كما رُكّب"))
        rows.append(sheets.under(sheets.grid(pair, 2), [" ".join(lines[x].text for x in s.lines)], 22))
    sheets.together(f"the scenes of {cid}, each beside its picture", sheets.pages(rows, file, 3))
    return 0


def folder(scene) -> Path:
    return scene.dir / "build"


def look(video, a) -> int:
    from lib import chapters, sheets
    from lib.effectcraft import EffectCraft, Refused
    fails, seen = [], []
    for scene in chapters.named(video, a.names):
        out = folder(scene)
        with EffectCraft(video) as fx:
            try:
                b, wrong = built(scene, fx, out)
                if b and not wrong:
                    wrong = [f"{scene.id}: {x}" for x in (*b.p.soft(), *bare(b, out), *unread(b, out))]
                if b:
                    seen += drawn(b, out)
                if not wrong:
                    keep(scene, looked=b.p.digest())
            except (Refused, paths.Fail) as e:
                wrong = [f"{scene.id}: {e}"]
        fails += wrong
        print(f"{'FAIL' if wrong else 'ok'} {scene.id}" + "".join(f"\n  {w}" for w in wrong), flush=True)
    if seen:
        sheets.together("the scenes", seen, ASKED)
    return 1 if fails else 0


def kept(scene) -> dict:
    """scene.json: what the scene was made of when it was last looked at, and when it was last rendered."""
    file = scene.dir / "scene.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def keep(scene, **said) -> None:
    (scene.dir / "scene.json").write_text(json.dumps({**kept(scene), **said}), encoding="utf-8")


def against(scene, what: str, why: str) -> str:
    from lib.scene import Plan
    plan = Plan(scene)
    if plan.errors:
        return f"{scene.id} line {plan.errors[0][0]}: {plan.errors[0][1]}"
    return "" if kept(scene).get(what) == plan.digest() else f"{scene.id}: {why}"


def unlooked(scene) -> str:
    """Why a scene is not one that was built and checked as it is now, or nothing."""
    return against(scene, "looked", f"not built and checked as it is now: scene.py look {scene.video} {scene.id}")


def changed(scene) -> str:
    """Why a scene was not rendered as it is now, or nothing, wherever its movie is."""
    return against(scene, "rendered", f"not rendered as it is now: scene.py render {scene.video} {scene.cid}")


def rendered(scene) -> str:
    """Why a scene has no movie of it as it is now, or nothing."""
    return changed(scene) or ("" if scene.movie.is_file() else f"{scene.id}: its movie is not here: scene.py render {scene.video} {scene.cid}")


def movie(scene) -> list[str]:
    from lib import media
    from lib.effectcraft import EffectCraft
    out, new = folder(scene), scene.dir / "new.mp4"
    with EffectCraft(scene.video) as fx:
        b, wrong = built(scene, fx, out)
        wrong = wrong or [f"{scene.id}: {x}" for x in (*b.p.soft(), *bare(b, out), *unread(b, out))]
        if wrong:
            return wrong
        new.unlink(missing_ok=True)
        fx.run("renderQueue.add", comp=b.comp, format="h264", output=str(new), bitrate=40000, audio="off", timeSpan="comp")
        said = fx.run("renderQueue.render", wait=True)
        if not new.is_file() or (n := media.frames(new)) != scene.frames:
            return [f"{scene.id}: EffectCraft wrote {n if new.is_file() else 'no'} frames of {scene.frames}: {json.dumps(said, ensure_ascii=False)[:600]}"]
        new.replace(scene.movie)
        keep(scene, looked=b.p.digest(), rendered=b.p.digest())
    for x in out.iterdir():      # what was laid out for EffectCraft is made again when it is needed
        shutil.rmtree(x) if x.is_dir() else None
    return []


def render(video, a) -> int:
    import time
    import stage
    from lib import chapters, media, sheets
    from lib.effectcraft import Refused
    if not re.fullmatch(r"C\d{2}", a.names[0]) or len(a.names) > 1:
        raise paths.Fail("render takes one chapter: C01")
    cid, fails, version = a.names[0], [], a.version or stage.State(video).version_of(f"04-{a.names[0]}")
    all_ = chapters.scenes(video, cid)
    for scene in all_:
        if not rendered(scene):
            continue
        began = time.time()
        try:
            wrong = movie(scene)
        except Refused as e:
            wrong = [f"{scene.id}: {e.command}: {e.message}"]
        fails += wrong
        print(f"{'FAIL' if wrong else 'ok'} {scene.id}: {scene.frames} frames in {time.time() - began:.0f} s" + "".join(f"\n  {w}" for w in wrong), flush=True)
    if fails:
        return 1
    voice, out = chapters.voice_of(video, cid), video / "chapters" / cid / f"preview-v{version}.mp4"
    media.preview([s.movie for s in all_], out, video / voice["files"][0], voice["from"], voice["length"])
    at = [round(i * (sum(s.frames for s in all_) - 1) / 30 / 23, 2) for i in range(24)]
    tiles = [sheets.Tile(im, f"{t:.1f} s") for t, im in media.stills(out, at, 480)]
    print(f"the chapter with the voice: {out}")
    sheets.together("the chapter", [sheets.saved(sheets.grid(tiles, 6), out.with_name(f"preview-v{version}.png"))], "الفصل كله: هل يختلف كل مشهد عن جاره، ويبقى الفيديو واحدًا في ضوئه وألوانه؟")
    return 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("look", look), ("render", render)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.add_argument("names", nargs="+", metavar="scene or chapter")
        p.set_defaults(fn=fn)
        if name == "render":
            p.add_argument("--version", type=int, help="of the preview; by default the step's")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, " ".join(["scene.py", a.cmd, *a.names]), a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
