"""An act: what an element does by itself, elements/<name>/<act>.jsonl, worked out frame by frame and carried out in AniCraft. It becomes a
sequence of transparent pictures, elements/<name>/<act>/, that a scene shows in the element's place."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lib import cutting, library, motion, pictures
from lib.frame import FPS
from lib.paths import Fail, program

LARGEST = 2000      # px: the longer side of the element as an act draws it
KEYS = {"act": {"loop"}, "under": set(), "part": {"outline", "without", "word", "pivot", "on", "behind"}, "pin": {"x", "y", "on"}, "move": {"at", "for", "to", "by", "from", "ease"}}
BODY = "body"


class Refused(Exception):
    """A step AniCraft refused."""

    def __init__(self, command: str, params: dict, message: str):
        super().__init__(message)
        self.command, self.params, self.message = command, params, message


class AniCraft:
    """One AniCraft session (`anicraft-cli serve`): a request a line in, an answer a line out."""

    def __init__(self):
        self.err, self.steps = tempfile.TemporaryFile("w+", encoding="utf-8"), []
        self.proc = subprocess.Popen([program("anicraft"), "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, encoding="utf-8", bufsize=1)
        if not self._read().get("ready"):
            raise Fail("anicraft-cli serve did not start")

    def __enter__(self) -> AniCraft:
        return self

    def __exit__(self, *_) -> None:
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def _read(self) -> dict:
        raw = self.proc.stdout.readline()
        if not raw:
            self.err.seek(0)
            raise Fail(f"AniCraft stopped: {self.err.read().strip() or 'no message'}")
        return json.loads(raw)

    def run(self, command: str, **params) -> dict:
        self.proc.stdin.write(json.dumps({"id": len(self.steps), "cmd": command, "params": params}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        answer = self._read()
        self.steps.append((command, params))
        if not answer.get("ok"):
            raise Refused(command, params, str(answer.get("error")))
        return answer.get("result") or {}


class Part:
    """A piece of the element that turns, moves and grows as one, about its pivot, on what it is on; and bends by its pins."""

    def __init__(self, name: str, n: int, on: Part | None = None, pivot=None, behind: bool = False):
        self.name, self.n, self.on, self.pivot, self.behind = name, n, on, pivot or (0, 0), behind
        self.track, self.pins, self.image, self.corner = motion.Track({"x": 0, "y": 0, "rotation": 0, "scale": 1}), {}, None, (0, 0)

    def matrix(self, f: int) -> tuple:
        s, (px, py) = self.track.state(f), self.pivot
        own = motion.times(motion.matrix(px + s["x"], py + s["y"], s["rotation"], s["scale"]), motion.matrix(-px, -py))
        return motion.times(self.on.matrix(f), own) if self.on else own


class Act:
    """An act's script, read and checked, before AniCraft."""

    def __init__(self, video: Path, name: str, act: str):
        self.video, self.name, self.act = video, name, act
        self.script, self.dir = library.folder(video, name) / f"{act}.jsonl", library.folder(video, name) / act
        self.image = pictures.read(library.image(video, name))
        self.seconds, self.loop, self.under, self.bad = 0.0, False, None, []
        self.parts: dict[str, Part] = {BODY: Part(BODY, 0)}
        self.cuts: list[tuple[int, dict]] = []
        if self.image.mode != "RGBA":
            raise Fail(f"{name} is a place: what moves in it is an element of its own")
        if not self.script.is_file():
            raise Fail(f"no {self.script}")
        for n, raw in enumerate(self.script.read_text(encoding="utf-8").splitlines(), 1):
            if raw.strip() and not raw.lstrip().startswith("#"):
                try:
                    self.line(n, json.loads(raw))
                except (ValueError, KeyError, TypeError, Fail) as e:
                    self.bad.append((n, f"it lacks {e}" if isinstance(e, KeyError) else str(e)))
        if not self.seconds and not self.bad:
            self.bad.append((1, 'the first line is {"act": <seconds>}'))
        self.frames = round(self.seconds * FPS)
        if self.loop:
            for p in self.parts.values():
                for t, what in [(p.track, p.name), *((t, pin) for pin, (_, _, t) in p.pins.items())]:
                    if any(abs(t.at(k, self.frames) - t.at(k, 0)) > 0.01 for k in t.rest):
                        self.bad.append((1, f"it loops, and {what} does not end as it began"))

    def line(self, n: int, d: dict) -> None:
        kind = next((k for k in KEYS if k in d), None)
        if not kind or set(d) - KEYS[kind] - {kind}:
            raise ValueError(f"a line is one of {', '.join(KEYS)}" if not kind else f"{kind}: no {', '.join(sorted(set(d) - KEYS[kind] - {kind}))}; it takes {', '.join(sorted(KEYS[kind])) or 'nothing else'}")
        if kind == "act":
            self.seconds, self.loop = float(d["act"]), bool(d.get("loop"))
        elif kind == "under":
            self.under = str(d["under"])
        elif kind in ("part", "pin"):
            on = self.parts.get(d.get("on", BODY))
            if not on:
                raise ValueError(f"no part {d['on']} before it")
            if self.found(d[kind]):
                raise ValueError(f"{d[kind]} is there already")
            if kind == "part":
                if not ("outline" in d) ^ ("word" in d):
                    raise ValueError('a part has "outline", drawn on the element\'s grid, or "word", which SAM 3 finds it by')
                x, y = d["pivot"]
                self.parts[d["part"]] = Part(d["part"], n, on, (float(x), float(y)), bool(d.get("behind")))
                self.cuts.append((n, d))
            else:
                on.pins[d["pin"]] = (float(d["x"]), float(d["y"]), motion.Track({"x": 0, "y": 0}))
        else:
            if not (track := self.found(d["move"])):
                raise ValueError(f"no part and no pin {d['move']} before it; there are {', '.join([*self.parts, *(x for p in self.parts.values() for x in p.pins)])}")
            track.move(*motion.moved(d, float, FPS))

    def found(self, name: str) -> motion.Track | None:
        return next((p.track if p.name == name else p.pins[name][2] for p in self.parts.values() if name == p.name or name in p.pins), None)

    # ---------- what is under what moves ----------

    def pieces(self) -> None:
        """Cuts the element into its parts, and carries what is under them on beneath them."""
        whole = np.asarray(self.image, np.float32) / 255
        rgb, alpha = whole[..., :3], whole[..., 3]
        left = np.ones(alpha.shape, np.float32)
        for n, d in reversed(self.cuts):      # what is drawn last is in front, and is cut first
            if "word" in d:
                lines = self.asked(d["word"])
            else:
                lines = [cutting.outline(x) for x in ([d["outline"]] if isinstance(d["outline"], str) else d["outline"])]
            m = cutting.box(cutting.mask(self.image.size, lines, [cutting.outline(d["without"])] if "without" in d else ()), 1) * left
            if (m * alpha).max(initial=0) < 0.5:
                raise Fail(f"line {n}: {d['part']}: nothing of the element is in its outline")
            left *= 1 - m
            self.keep(self.parts[d["part"]], rgb, alpha * m)
        if self.under:
            base = pictures.read(library.image(self.video, self.under))
            (a, b), (x, y) = ((library.told(self.video, x)["size"], library.told(self.video, x)["box"][:2]) for x in (self.name, self.under)), (0, 0)
            if a[0] != b[0] or base.mode != "RGBA":
                raise Fail(f"{self.under} is on another canvas than {self.name}: it is the same picture without the part, of the same size")
            x, y = b[1][0] - a[1][0], b[1][1] - a[1][1]
            body = self.parts[BODY]
            body.image, body.corner = base, (x, y)
        elif self.cuts:
            deep = beneath(alpha, left)
            self.keep(self.parts[BODY], np.where((left > 0.98)[..., None], rgb, cutting.spread(rgb, (left > 0.98) & (alpha > 0.98))), alpha * np.maximum(left, deep))
        else:
            self.keep(self.parts[BODY], rgb, alpha)

    def keep(self, part: Part, rgb, alpha) -> None:
        im = Image.fromarray((np.dstack([rgb, alpha]).clip(0, 1) * 255).round().astype(np.uint8), "RGBA")
        at = im.getchannel("A").point(lambda v: 255 if v > 3 else 0).getbbox()
        part.image, part.corner = im.crop(at), at[:2]

    def asked(self, word: str) -> list:
        """What SAM 3 found for a part's word, asked once."""
        file = self.dir.with_name(f"{self.act}-found.json")
        said, of = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}, pictures.digest(library.image(self.video, self.name))
        if said.get("of") != of:
            said = {"of": of}
        if word not in said:
            if not cutting.key():
                raise Fail(f'no {cutting.KEY}, so «{word}» is cut by an "outline"')
            on = Image.new("RGBA", self.image.size, "#808080")
            on.alpha_composite(self.image)
            if not (lines := cutting.chosen(cutting.ask(on, [cutting.split(word)[0]]), word)):
                raise Fail(f"SAM 3 found no «{word}» in {self.name}: another word, or its outline")
            said[word] = lines
            file.write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
        return said[word]

    # ---------- AniCraft ----------

    def digest(self) -> str:
        return pictures.digest(self.script, library.image(self.video, self.name), *([library.image(self.video, self.under)] if self.under else []))

    def build(self) -> dict:
        """The act's pictures, cut to what is ever seen in them, and act.json: how they lie on the element."""
        self.pieces()
        k = min(1, LARGEST / max(self.image.size))
        order = [*(p for p in self.parts.values() if p.behind), self.parts[BODY], *(p for p in self.parts.values() if not p.behind and p.name != BODY)]
        left, top, right, bottom = self.bounds(order)
        with AniCraft() as a:
            a.run("file.new", width=round((right - left) * k), height=round((bottom - top) * k), fps=FPS)
            a.run("timeline.insert_frame", frame=self.frames - 1)
            with tempfile.TemporaryDirectory() as tmp:
                for i, p in enumerate(order):
                    im = p.image.resize((max(1, round(p.image.width * k)), max(1, round(p.image.height * k))), Image.LANCZOS)
                    im.save(file := Path(tmp) / f"{i}.png")
                    layer = a.run("layer.new", name=p.name)["layer"]
                    bitmap = a.run("file.drop", paths=[str(file)], to="library")["items"][0]["bitmap"]
                    a.run("timeline.goto", frame=0)
                    a.run("layer.select", layer=layer)
                    element = a.run("library.place", bitmap=bitmap, x=0, y=0)["element"]
                    self.animate(a, p, layer, element, k, (left, top))
            shutil.rmtree(self.dir, ignore_errors=True)
            self.dir.mkdir(parents=True)
            a.run("file.export_png_sequence", dir=str(self.dir), background=False, confirm=True)
        files, seen = sorted(self.dir.glob("frame_*.png")), None
        if len(files) != self.frames:
            raise Fail(f"AniCraft wrote {len(files)} frames of {self.frames}")
        for f in files:
            with Image.open(f) as im:
                if at := im.convert("RGBA").getchannel("A").getbbox():
                    seen = at if not seen else (min(seen[0], at[0]), min(seen[1], at[1]), max(seen[2], at[2]), max(seen[3], at[3]))
        for f in files:
            with Image.open(f) as im:
                im = im.convert("RGBA").crop(seen)
            im.save(f)
        said = {"of": self.digest(), "frames": self.frames, "loop": self.loop, "scale": k, "corner": [seen[0] / k + left, seen[1] / k + top], "size": [seen[2] - seen[0], seen[3] - seen[1]]}
        (self.dir / "act.json").write_text(json.dumps(said), encoding="utf-8")
        return a.steps

    def bounds(self, order: list[Part]) -> tuple:
        """The box around all that the act ever shows, in the element's own pixels."""
        xs, ys = [], []
        for p in order:
            (x, y), (w, h) = p.corner, p.image.size
            bend = max((abs(v) for _, _, t in p.pins.values() for f in range(self.frames) for v in t.state(f).values()), default=0) * 1.3
            for f in range(self.frames):
                for c in ((x - bend, y - bend), (x + w + bend, y - bend), (x - bend, y + h + bend), (x + w + bend, y + h + bend)):
                    px, py = motion.put(p.matrix(f), *c)
                    xs.append(px)
                    ys.append(py)
        return min(xs) - 4, min(ys) - 4, max(xs) + 4, max(ys) + 4

    def animate(self, a: AniCraft, p: Part, layer: int, element: int, k: float, corner: tuple) -> None:
        """The part's place on every frame where it is another, and its pins."""
        def stands(f: int) -> tuple[dict, list]:
            m = motion.times(motion.matrix(-corner[0] * k, -corner[1] * k, 0, k), p.matrix(f))
            size = (m[0] ** 2 + m[1] ** 2) ** 0.5 / k
            x, y = motion.put(m, *p.corner)
            return ({"x": round(x, 3), "y": round(y, 3), "sx": round(max(size, 0.001), 5), "sy": round(max(size, 0.001), 5), "rotation": round(float(np.degrees(np.arctan2(m[1], m[0]))), 4)},
                    [tuple(round(v, 3) for v in motion.put(m, px + t.at("x", f), py + t.at("y", f))) for px, py, t in p.pins.values()])
        was, bent = stands(0)
        still = [p.track.rest | {"x": 0, "y": 0}]
        a.run("element.set_transform", **was)
        ids = []
        if p.pins:
            a.run("warp.add", element=element, resolution=32)
            m = motion.times(motion.matrix(-corner[0] * k, -corner[1] * k, 0, k), p.matrix(0))
            for px, py, _ in p.pins.values():
                x, y = motion.put(m, px, py)
                ids.append(a.run("warp.pin_add", element=element, x=round(x, 3), y=round(y, 3))["pin"])
            for pin, (x, y) in zip(ids, bent):
                a.run("warp.pin_move", element=element, pin=pin, x=x, y=y, frame=0)
        for f in range(1, self.frames):
            now, pins = stands(f)
            if (now, pins) == (was, bent):
                continue
            a.run("timeline.goto", frame=f)
            a.run("timeline.insert_keyframe", layer=layer, frame=f)
            if now != was:
                a.run("layer.select", layer=layer, select=True)
                a.run("element.set_transform", **now)
            for pin, (x, y) in zip(ids, pins):
                a.run("warp.pin_move", element=element, pin=pin, x=x, y=y, frame=f)
            was, bent = now, pins


def beneath(alpha: np.ndarray, left: np.ndarray) -> np.ndarray:
    """Where the element goes on under its parts: a band beside what is left of it, and every hole that is shut in by it."""
    gone = left < 0.5
    ys, xs = np.nonzero(gone & (alpha > 0.1))
    r = int(np.clip(0.15 * min(np.ptp(ys) + 1, np.ptp(xs) + 1), 6, 80)) if len(ys) else 6
    band = cutting.box(((left > 0.5) & (alpha > 0.5)).astype(np.float32), r) > 0.02
    k = max(1, max(alpha.shape) // 300)
    open_ = np.pad(((alpha < 0.5) | gone)[::k, ::k], 1, constant_values=True)
    im = Image.fromarray(open_.astype(np.uint8) * 255).copy()
    ImageDraw.floodfill(im, (0, 0), 128)
    outside = np.repeat(np.repeat(np.asarray(im)[1:-1, 1:-1] == 128, k, 0), k, 1)[: alpha.shape[0], : alpha.shape[1]]
    return (gone & (band | ~np.pad(outside, [(0, alpha.shape[0] - outside.shape[0]), (0, alpha.shape[1] - outside.shape[1])], mode="edge"))).astype(np.float32)


def made(video: Path, name: str, act: str) -> dict:
    """act.json of an act that is built as it is written now."""
    file = library.folder(video, name) / act / "act.json"
    said = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if not said or said["of"] != Act(video, name, act).digest():
        raise Fail(f"{name}/{act} is not built as it is written now: python3 tools/act.py {video} {name}")
    return said
