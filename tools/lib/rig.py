"""What moves inside one element: the parts that its picture is cut into, each turning about its joint, and the pins that a picture bends by. A
scene's script names them (lib/scene.py), and EffectCraft carries them out in a composition of the element's own (lib/build.py)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lib import cutting, library, motion, pictures

BODY = "body"
STILL = {"x": 0, "y": 0, "rotation": 0, "scale": 1}
WIDEST = 200      # px: the most that EffectCraft's mesh goes past the edge of a picture


class Part:
    """A piece of the element that turns, moves and grows as one about its pivot, on what it is on; and bends by its pins."""

    def __init__(self, name: str, on: Part | None = None, pivot=(0, 0), behind: bool = False):
        self.name, self.on, self.pivot, self.behind = name, on, pivot, behind
        self.track, self.pins, self.image, self.corner = motion.Track(STILL), {}, None, (0, 0)

    def matrix(self, f: int) -> tuple:
        s, (px, py) = self.track.state(f), self.pivot
        own = motion.times(motion.matrix(px + s["x"], py + s["y"], s["rotation"], s["scale"]), motion.matrix(-px, -py))
        return motion.times(self.on.matrix(f), own) if self.on else own


class Rig:
    """The parts and the pins of one element in one scene, in the element's own px."""

    def __init__(self, video: Path, name: str, under: str = ""):
        self.video, self.name, self.under = video, name, under
        self.parts: dict[str, Part] = {BODY: Part(BODY)}
        self.cuts: list[dict] = []
        if library.told(video, name).get("kind") == "background":
            raise ValueError(f"{name} is a background: what moves in it is an element of its own")

    def add(self, d: dict, on: Part) -> Part:
        if not ("outline" in d) ^ ("word" in d):
            raise ValueError('a part has "outline", drawn on the element\'s grid, or "word", which SAM 3 finds it by')
        x, y = d["pivot"]
        part = self.parts[d["part"]] = Part(d["part"], on, (float(x), float(y)), bool(d.get("behind")))
        self.cuts.append(d)
        return part

    @property
    def order(self) -> list[Part]:
        """From the back to the front."""
        return [*(p for p in self.parts.values() if p.behind), self.parts[BODY], *(p for p in self.parts.values() if not p.behind and p.name != BODY)]

    # ---------- its pieces ----------

    def cut(self) -> None:
        """Cuts the element into its parts, and carries what is under them on beneath them."""
        im = pictures.read(library.image(self.video, self.name)).convert("RGBA")
        whole = np.asarray(im, np.float32) / 255
        rgb, alpha = whole[..., :3], whole[..., 3]
        left = np.ones(alpha.shape, np.float32)
        for d in reversed(self.cuts):      # what is drawn last is in front, and is cut first
            lines = self.asked(d["word"], im) if "word" in d else [cutting.outline(x) for x in ([d["outline"]] if isinstance(d["outline"], str) else d["outline"])]
            m = cutting.box(cutting.mask(im.size, lines, [cutting.outline(d["without"])] if "without" in d else ()), 1) * left
            if (m * alpha).max(initial=0) < 0.5:
                raise ValueError(f"{d['part']}: nothing of {self.name} is in its outline")
            left *= 1 - m
            keep(self.parts[d["part"]], rgb, alpha * m)
        body = self.parts[BODY]
        if self.under:
            base = pictures.read(library.image(self.video, self.under))
            a, b = (library.told(self.video, x) for x in (self.name, self.under))
            if a.get("size") != b.get("size") or base.mode != "RGBA":
                raise ValueError(f"{self.under} is on another canvas than {self.name}: it is the same picture without the part, of the same size")
            body.image, body.corner = base, (b["box"][0] - a["box"][0], b["box"][1] - a["box"][1])
        elif self.cuts:
            deep = beneath(alpha, left)
            keep(body, np.where((left > 0.98)[..., None], rgb, cutting.spread(rgb, (left > 0.98) & (alpha > 0.98))), alpha * np.maximum(left, deep))
        else:
            keep(body, rgb, alpha)

    def asked(self, word: str, im: Image.Image) -> list:
        """What SAM 3 found for a part's word, asked once."""
        file = library.folder(self.video, self.name) / "found.json"
        said, of = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}, pictures.digest(library.image(self.video, self.name))
        if said.get("of") != of:
            said = {"of": of}
        if word not in said:
            if not cutting.key():
                raise ValueError(f'no {cutting.KEY}, so «{word}» is cut by an "outline"')
            on = Image.new("RGBA", im.size, "#808080")
            on.alpha_composite(im)
            if not (lines := cutting.chosen(cutting.ask(on, [cutting.split(word)[0]]), word)):
                raise ValueError(f"SAM 3 found no «{word}» in {self.name}: another word, or its outline")
            said[word] = lines
            file.write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
        return said[word]

    def bounds(self, frames: int) -> tuple:
        """The box around all that is ever seen of it, in its own px."""
        xs, ys = [], []
        for p in self.order:
            (x, y), (w, h) = p.corner, p.image.size
            bend = max((abs(t.at(k, f)) for _, _, t in p.pins.values() for f in range(0, frames, 2) for k in ("x", "y")), default=0) * 1.3
            bend += 0.15 * max(w, h) * any(t.moves["rotation"] or t.moves["scale"] for _, _, t in p.pins.values())
            for f in range(frames):
                for c in ((x - bend, y - bend), (x + w + bend, y - bend), (x - bend, y + h + bend), (x + w + bend, y + h + bend)):
                    px, py = motion.put(p.matrix(f), *c)
                    xs.append(px)
                    ys.append(py)
        return min(xs) - 4, min(ys) - 4, max(xs) + 4, max(ys) + 4


def keep(part: Part, rgb, alpha) -> None:
    im = Image.fromarray((np.dstack([rgb, alpha]).clip(0, 1) * 255).round().astype(np.uint8), "RGBA")
    at = im.getchannel("A").point(lambda v: 255 if v > 3 else 0).getbbox()
    part.image, part.corner = im.crop(at), at[:2]


def beneath(alpha: np.ndarray, left: np.ndarray) -> np.ndarray:
    """Where the element goes on under its parts: a few px beside what is left of it, and wherever it is on both sides of them, above and below or
    left and right."""
    here, gone = (left > 0.5) & (alpha > 0.5), left < 0.5
    between = np.zeros(alpha.shape, bool)
    for axis in (0, 1):
        at = np.arange(alpha.shape[axis]).reshape((-1, 1) if axis == 0 else (1, -1))
        known = here | (alpha < 0.5)
        last = np.maximum.accumulate(np.where(known, at, 0), axis)
        after = np.flip(np.minimum.accumulate(np.flip(np.where(known, at, alpha.shape[axis] - 1), axis), axis), axis)
        between |= np.take_along_axis(here, last, axis) & np.take_along_axis(here, after, axis)
    return (gone & (between | (cutting.box(here.astype(np.float32), 4) > 0.01))).astype(np.float32)


def reach(im: Image.Image, pins: dict[str, tuple[float, float]]) -> int:
    """How many px past its half-clear edge the mesh of a picture must go to hold all of it, soft hair and loose pieces too: what the mesh does not
    hold, EffectCraft does not draw. pins: where each stands, in the picture's own px."""
    k = max(1, max(im.size) // 500)
    alpha = np.asarray(im.getchannel("A").resize((-(-im.width // k), -(-im.height // k)), Image.BOX), np.float32) / 255
    first = None
    for name, (x, y) in pins.items():
        i, j = int(x // k), int(y // k)
        near = alpha[max(j - 1, 0):j + 2, max(i - 1, 0):i + 2] if 0 <= i < alpha.shape[1] and 0 <= j < alpha.shape[0] else np.zeros((1, 1))
        if near.max(initial=0) < 0.5:
            raise ValueError(f"the pin {name} stands on nothing of its picture")
        first = first or (i, j)
    for far in (3, 6, 12, 25, 50, 100, WIDEST):
        grown = cutting.box((alpha >= 0.5).astype(np.float32), max(1, int(far / 1.42 / k))) > 0 if far / 1.42 >= k else alpha >= 0.5
        held = Image.fromarray(np.where(grown, 255, 0).astype(np.uint8)).copy()
        if held.getpixel(first) == 255:
            ImageDraw.floodfill(held, first, 128)
        if alpha[np.asarray(held) == 128].sum() > 0.998 * alpha.sum():
            return far
    raise ValueError(f"its picture falls into pieces farther than {WIDEST} px apart, and pins bend one: the others are elements of their own")
