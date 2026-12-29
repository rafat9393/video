"""A scene's script, chapters/C01/scenes/S01-01/scene.jsonl, worked out before EffectCraft: what stands in it, where and how far, and how
each thing goes on every frame. Places are said as they are seen on the frame, and here they become places in the depth of the scene."""
from __future__ import annotations

import functools
import hashlib
import json
from dataclasses import dataclass, field as made
from pathlib import Path

from PIL import Image, ImageOps

from lib import cards, library, motion, pictures
from lib.chapters import Scene
from lib.frame import FPS, H, W, ZOOM
from lib.paths import Fail
from lib.rig import BODY, STILL, Part, Rig, reach
from lib.script import colour, field, plan_of, style_of

PLACED = {"x", "y", "depth", "rotation", "alpha", "tilt", "turn", "at", "until", "in", "blend", "as"}
KEYS = {"add": PLACED | {"size", "flip", "anchor", "under"}, "solid": PLACED | {"size", "color"}, "line": PLACED - {"x", "y"} | {"points", "color", "width", "closed", "fill"},
        "text": PLACED - {"as"} | {"size", "ink", "accent"}, "light": {"as", "kind", "x", "y", "depth", "color", "intensity", "aim", "values"},
        "camera": set(), "effect": {"on", "values", "as"}, "style": {"on", "values", "as"}, "part": {"of", "outline", "word", "without", "pivot", "behind"}, "pin": {"of", "x", "y"}, "swap": {"to", "at", "under"},
        "remove": {"at"}, "sound": {"at"}, "cmd": {"params", "as"}, "move": {"at", "for", "to", "by", "from", "ease", "until"}}
CAMERA = {"x": W / 2, "y": H / 2, "zoom": 1, "roll": 0, "tilt": 0, "turn": 0, "focus": 0, "aperture": 0}
SOFT = 2.0      # a picture shown larger than this many times its own pixels is soft
LARGEST = 4096      # px: the longer side of a picture that a scene takes


@dataclass
class Show:
    """What an element shows from a frame on: its picture, or another element in its place; and what moves inside it."""
    start: int
    element: str
    under: str = ""
    rig: Rig | None = None


class Item:
    """Something that stands in the scene: a picture, a colour, a line or a text."""

    def __init__(self, n: int, name: str, kind: str, d: dict, start: int, end: int, parent: Item | None):
        self.n, self.name, self.kind, self.said, self.start, self.end, self.parent = n, name, kind, d, start, end, parent
        self.track = motion.Track({"x": float(d.get("x", 0)), "y": float(d.get("y", 0)), "scale": 1, "depth": float(d.get("depth", 0)), "rotation": float(d.get("rotation", 0)),
                                   "alpha": float(d.get("alpha", 1)), "tilt": float(d.get("tilt", 0)), "turn": float(d.get("turn", 0)), **({"draw": 1} if kind == "line" else {})})
        self.k, self.shows, self.anchor, self.wide = 1.0, [], (0.5, 0.5), (0, 0)      # k: px of the frame for one of its own

    @property
    def own(self) -> float:
        """How many px of the frame one of its own took as it was placed."""
        return self.k * (self.parent.own if self.parent else 1)

    @property
    def far(self) -> float:
        """How much larger it is in the scene than it is seen, for how far it was placed."""
        return self.parent.far if self.parent else (ZOOM + self.track.rest["depth"]) / ZOOM

    @property
    def middle(self) -> tuple[float, float]:
        """Its anchor in its own px: what is in it is placed from there."""
        return self.anchor[0] * self.wide[0], self.anchor[1] * self.wide[1]

    def home(self) -> tuple[float, float]:
        """Where its anchor stood on the frame as it was placed."""
        x, y = self.track.rest["x"], self.track.rest["y"]
        if not self.parent:
            return x, y
        (hx, hy), (ax, ay), k = self.parent.home(), self.parent.middle, self.parent.own
        return hx + (x - ax) * k, hy + (y - ay) * k

    def seen(self, f: int, camera: motion.Track) -> float:
        """How many px of the frame one of them as it was placed takes on this frame."""
        s = self.track.at("scale", f)
        if self.parent:
            return s * self.parent.seen(f, camera)
        away = ZOOM / camera.at("zoom", f) + self.track.at("depth", f)
        return s * self.far * ZOOM / away if away > 1 else 0.0

    def clear(self, f: int) -> float:
        """How much of it is seen through what it is in, too."""
        return max(0.0, min(1.0, self.track.at("alpha", f))) * (self.parent.clear(f) if self.parent else 1)


class Plan:
    """What a scene's script makes. errors: what in it cannot be, all of it at once, each with its line."""

    def __init__(self, scene: Scene):
        self.scene, self.errors = scene, []
        self.chapter = plan_of(scene.video, scene.cid)
        self.items: dict[str, Item] = {}
        self.parts: dict[str, tuple[Rig, Part]] = {}
        self.lights: dict[str, dict] = {}
        self.effects: list[dict] = []
        self.commands: list[tuple[int, dict]] = []
        self.sounds: list[tuple[float, str]] = []
        self.camera = motion.Track(CAMERA)
        self.names: dict[str, motion.Track] = {"camera": self.camera}
        if not scene.script.is_file():
            raise Fail(f"{scene.id}: no {scene.script}")
        lines = []
        for n, raw in enumerate(scene.script.read_text(encoding="utf-8").splitlines(), 1):
            if raw.strip() and not raw.lstrip().startswith("#"):
                try:
                    d = json.loads(raw)
                    kind = next((k for k in KEYS if k in d), None) if isinstance(d, dict) else None
                    if not kind:
                        raise ValueError(f"a line is one of {', '.join(KEYS)}")
                    if more := set(d) - KEYS[kind] - {kind}:
                        raise ValueError(f"{kind}: no {', '.join(sorted(more))}; it takes {', '.join(sorted(KEYS[kind])) or 'nothing else'}")
                    lines.append((n, kind, d))
                except ValueError as e:
                    self.errors.append((n, str(e)))
        moves = sorted((x for x in lines if x[1] == "move"), key=lambda x: self.when(x[2]))      # each thing's moves in the order of their time
        for n, kind, d in [x for x in lines if x[1] != "move"] + moves:
            try:
                getattr(self, f"_{kind}")(n, d)
            except (ValueError, KeyError, TypeError, Fail) as e:
                self.errors.append((n, f"it lacks {e}" if isinstance(e, KeyError) else str(e)))
        self.errors += [(0, f"no line for {t.id}, a text of this scene") for t in self.chapter.texts.values() if t.scene == scene.id and t.id not in self.items]
        if not self.items and not self.errors:
            self.errors.append((0, "nothing stands in it"))
        self.errors.sort()

    def when(self, d: dict) -> float:
        try:
            return self.scene.second(d.get("at", 0))
        except ValueError:
            return 0.0

    # ---------- its lines ----------

    def stand(self, n: int, name: str, kind: str, d: dict) -> Item:
        if name in self.names:
            raise ValueError(f'{name} is there already: "as" gives another one a name of its own')
        parent = self.found(d["in"]) if d.get("in") else None
        start, end = self.scene.frame(d.get("at", 0)), self.scene.frame(d["until"]) if "until" in d else self.scene.frames
        if end <= start:
            raise ValueError(f"it leaves at {end / FPS:.2f} s, and enters at {start / FPS:.2f} s")
        item = self.items[name] = Item(n, name, kind, d, start, end, parent)
        self.names[name] = item.track
        return item

    def found(self, name: str) -> Item:
        if name not in self.items:
            raise ValueError(f"nothing named {name} stands before it")
        return self.items[name]

    def element(self, name: str) -> Path:
        if name not in self.chapter.elements:
            raise ValueError(f"«العناصر» has no {name}")
        return library.image(self.scene.video, name)

    def _add(self, n: int, d: dict) -> None:
        file, name = self.element(d["add"]), str(d.get("as") or d["add"])
        wide, high = library.size(file)
        behind = self.chapter.elements[d["add"]].kind == "background" or library.told(self.scene.video, d["add"]).get("kind") == "background"
        d = self.at_home(d, wide, high, behind)
        item = self.stand(n, name, "picture", d)
        item.wide, item.k, item.shows = (wide, high), d["size"] / max(wide, high), [Show(item.start, d["add"], d.get("under", ""))]
        if "anchor" in d:
            item.anchor = tuple(float(v) for v in d["anchor"])

    def at_home(self, d: dict, wide: int, high: int, behind: bool) -> dict:
        """Where it stands when its line does not say: a background fills the frame, and a thing is where it was in the picture of this scene."""
        if {"x", "y", "size"} <= set(d):
            return d
        if behind:
            home = {"x": W / 2, "y": H / 2, "size": max(W / wide, H / high) * max(wide, high)}
        else:
            said, ax, ay = library.told(self.scene.video, d["add"]), *(d.get("anchor") or (0.5, 0.5))
            if Path(said.get("file", "")).stem != self.scene.id:
                raise ValueError('"x", "y" and "size" say where it stands: it is not cut out of the picture of this scene')
            (w, h), (x0, y0, x1, y1) = said["size"], said["box"]
            k = max(W / w, H / h)
            home = {"x": W / 2 + (x0 + ax * (x1 - x0) - w / 2) * k, "y": H / 2 + (y0 + ay * (y1 - y0) - h / 2) * k, "size": max(x1 - x0, y1 - y0) * k}
            if d.get("in"):
                on = self.found(d["in"])
                (hx, hy), (px, py) = on.home(), on.middle
                home = {"x": px + (home["x"] - hx) / on.own, "y": py + (home["y"] - hy) / on.own, "size": home["size"] / on.own}
        return {**home, **d}

    def _solid(self, n: int, d: dict) -> None:
        w, h = d.get("size") or (W * 1.5, H * 1.5)
        item = self.stand(n, d["solid"], "solid", {"x": W / 2, "y": H / 2, **d})
        item.wide = (float(w), float(h))

    def _line(self, n: int, d: dict) -> None:
        if len(d["points"]) < 2 or any(len(p) not in (2, 6) for p in d["points"]):
            raise ValueError('"points" are [x, y], or [x, y, in x, in y, out x, out y] with the two handles of a curve, as they stand')
        xs, ys = [p[0] for p in d["points"]], [p[1] for p in d["points"]]
        item = self.stand(n, d["line"], "line", {**d, "x": (min(xs) + max(xs)) / 2, "y": (min(ys) + max(ys)) / 2})
        item.wide, item.anchor = (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1), (0.5, 0.5)

    def _text(self, n: int, d: dict) -> None:
        t = self.chapter.texts.get(d["text"])
        if not t or t.scene != self.scene.id:
            raise ValueError(f"«النص على الشاشة» has no {d['text']} in {self.scene.id}")
        item = self.stand(n, t.id, "text", {**d, "x": d["x"], "y": d["y"]})
        item.k = float(d.get("size", 1)) / (item.parent.own if item.parent else 1)
        card = self.card(item, 1)
        item.wide = card.size

    def card(self, item: Item, scale: float) -> Image.Image:
        t = self.chapter.texts[item.name]
        return cards.card(t.text, t.size, self.face, item.said.get("ink") or self.ink, item.said.get("accent") or self.accent, scale)

    @functools.cached_property
    def style(self) -> str:
        return style_of(self.scene.video)

    face = property(lambda self: (field(self.style, "خط العناوين") or "").strip("` "))
    ink = property(lambda self: colour(self.style, "لون النص"))
    accent = property(lambda self: colour(self.style, "لون التمييز"))

    def _light(self, n: int, d: dict) -> None:
        name = str(d.get("as") or d["light"])
        if name in self.names:
            raise ValueError(f"{name} is there already")
        self.names[name] = motion.Track({"x": float(d.get("x", W / 2)), "y": float(d.get("y", H / 2)), "depth": float(d.get("depth", -ZOOM / 2)), "intensity": float(d.get("intensity", 100))})
        self.lights[name] = {**d, "n": n}

    def _camera(self, n: int, d: dict) -> None:
        for k, v in d["camera"].items():
            if k not in CAMERA:
                raise ValueError(f"the camera has {', '.join(CAMERA)}; not {k}")
            self.camera.rest[k] = float(v)

    def _effect(self, n: int, d: dict, kind: str = "effect") -> None:
        name = str(d.get("as") or d[kind])
        if name in self.names:
            raise ValueError(f'{name} is there already: "as" gives another one a name of its own')
        on = [d["on"]] if isinstance(d["on"], str) else d["on"]
        if strange := [x for x in on if x not in self.items and not (x == "scene" and kind == "effect")]:
            raise ValueError(f"nothing named {', '.join(strange)} stands before it")
        values = d.get("values") or {}
        self.names[name] = motion.Track({k: float(v) for k, v in values.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
        self.effects.append({"n": n, "name": name, "kind": kind, "what": d[kind], "on": on, "values": values})

    def _style(self, n: int, d: dict) -> None:
        self._effect(n, d, "style")

    def rigged(self, name: str) -> tuple[Rig, Part]:
        """The rig of an element as it stands by now, and the part of it that a name stands for."""
        if name in self.parts:
            return self.parts[name]
        if not (item := self.found(name)).shows:
            raise ValueError(f"{name} is no element")
        show = item.shows[-1]
        show.rig = show.rig or Rig(self.scene.video, show.element, show.under)
        return show.rig, show.rig.parts[BODY]

    def _part(self, n: int, d: dict) -> None:
        if d["part"] in self.names:
            raise ValueError(f"{d['part']} is there already: every part and pin of a scene has a name of its own")
        rig, on = self.rigged(d["of"])
        part = rig.add(d, on)
        self.parts[part.name], self.names[part.name] = (rig, part), part.track

    def _pin(self, n: int, d: dict) -> None:
        if d["pin"] in self.names:
            raise ValueError(f"{d['pin']} is there already: every part and pin of a scene has a name of its own")
        track = self.names[d["pin"]] = motion.Track(STILL)
        self.rigged(d["of"])[1].pins[d["pin"]] = (float(d["x"]), float(d["y"]), track)

    def _swap(self, n: int, d: dict) -> None:
        item = self.found(d["swap"])
        self.element(d["to"])
        if (start := self.scene.frame(d["at"])) <= item.shows[-1].start:
            raise ValueError(f"{item.name} changes at {start / FPS:.2f} s, not after its change that is written above it: they go in the order of their time")
        item.shows.append(Show(start, d["to"], d.get("under", "")))

    def _remove(self, n: int, d: dict) -> None:
        self.found(d["remove"]).end = max(self.scene.frame(d["at"]), 1)

    def _sound(self, n: int, d: dict) -> None:
        self.sounds.append((round(self.scene.frame(d.get("at", 0)) / FPS, 2), str(d["sound"])))

    def _cmd(self, n: int, d: dict) -> None:
        self.commands.append((n, d))

    def _move(self, n: int, d: dict) -> None:
        if not (track := self.names.get(d["move"])):
            raise ValueError(f"nothing named {d['move']}; there are {', '.join(self.names)}")
        said = motion.moved(d, self.scene.second, FPS, self.scene.frames)
        if any(e["name"] == d["move"] for e in self.effects) and (new := [k for part in said[2:5] for k in part if k not in track.rest]):
            raise ValueError(f'{", ".join(dict.fromkeys(new))}: what a move changes in an effect or a style stands in its "values" first')
        track.move(*said)

    # ---------- what is made of it ----------

    def largest(self, item: Item) -> float:
        """The most px of the frame that one of its own ever takes."""
        frames = [*range(item.start, item.end, 3), item.end - 1]
        return max(item.own * item.seen(f, self.camera) for f in frames)

    def soft(self) -> list[str]:
        """The pictures that are shown larger than their own pixels bear."""
        big = [(i, self.largest(i)) for i in self.items.values() if i.kind == "picture"]
        return [f"{i.name} is shown {k:.1f} times the size of its picture, {i.wide[0]}×{i.wide[1]} px: it bears {SOFT:g}; a larger picture of it, or a smaller size" for i, k in big if k > SOFT]

    def moments(self, most: int = 9) -> list[int]:
        """The frames that tell the scene: its first, its last, and those on which something has come to rest or has changed."""
        ends = {0, self.scene.frames - 1}
        for item in self.items.values():
            ends |= {min(item.start + 6, self.scene.frames - 1), *(min(s.start + 12, self.scene.frames - 1) for s in item.shows[1:])}
        ends |= {min(f1, self.scene.frames - 1) for t in self.names.values() for _, f1 in t.changes()}
        kept = [0]
        for f in sorted(ends):
            if f - kept[-1] >= 10:
                kept.append(f)
        kept[-1] = self.scene.frames - 1 if self.scene.frames - kept[-1] < 10 else kept[-1]
        return kept if len(kept) <= most else [kept[round(i * (len(kept) - 1) / (most - 1))] for i in range(most)]

    def reads(self, item: Item) -> list[int]:
        """Two frames on which a text is still and whole: the first and the last of the longest while that it is so."""
        busy = {f for f0, f1 in item.track.changes() for f in range(f0, f1)}
        for e in self.effects:
            busy |= {f for f0, f1 in self.names[e["name"]].changes() for f in range(f0, f1)} if item.name in e["on"] else set()
        clear = max(item.clear(f) for f in range(item.start, item.end))
        best, run = [], []
        for f in range(item.start, item.end + 1):
            if f < item.end and f not in busy and item.clear(f) >= clear - 0.01:
                run.append(f)
            else:
                best, run = max(best, run, key=len), []
        return [best[0], best[-1]] if best else []

    def digest(self) -> str:
        """What the scene is made of, short: it is rendered again when any of it is another."""
        sc, h = self.scene, hashlib.sha256()
        h.update(sc.script.read_bytes())
        h.update(json.dumps([sc.frames, self.face, self.ink, self.accent, {x: sc.times[x] for x in sc.lines},
                             [(t.id, t.text, t.size) for t in self.chapter.texts.values() if t.scene == sc.id]]).encode())
        for name in dict.fromkeys(x for i in self.items.values() for s in i.shows for x in (s.element, s.under) if x):
            h.update(pictures.digest(library.image(sc.video, name)).encode())
        return h.hexdigest()[:16]


# ---------- the pictures of an element, all on one canvas ----------

@dataclass
class Piece:
    """A part of a rigged element as EffectCraft takes it."""
    part: Part
    file: Path
    scale: float      # px of its file for one of the element's
    reach: int = 0      # how far the mesh that its pins bend goes past its edge


@dataclass
class Laid:
    """What an element shows, each on the same canvas, so that one takes the place of another without a jump."""
    box: tuple      # the canvas in the element's own px: left, top, right, bottom
    scale: float      # px of the canvas for one of the element's
    flip: bool
    shown: list = made(default_factory=list)      # for each of its shows a picture of the whole canvas; or its pieces, and where the element lies: x, y, px of the first for one of its own

    @property
    def size(self) -> tuple[int, int]:
        return max(1, round((self.box[2] - self.box[0]) * self.scale)), max(1, round((self.box[3] - self.box[1]) * self.scale))


def lay(plan: Plan, item: Item, out: Path) -> Laid:
    """Writes an element's pictures at the size they are shown at, so that EffectCraft takes them pixel for pixel."""
    video, lies, boxes = plan.scene.video, [], []
    for s in item.shows:
        x, y, k = over(video, item.shows[0].element, s.element, item)
        box = (0, 0, *library.size(library.image(video, s.element)))
        if s.rig:
            s.rig.cut()
            box = s.rig.bounds(plan.scene.frames)
        lies.append((x, y, k))
        boxes.append((x + box[0] * k, y + box[1] * k, x + box[2] * k, y + box[3] * k))
    box = tuple(f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
    laid = Laid(box, min(plan.largest(item), LARGEST / max(box[2] - box[0], box[3] - box[1])), bool(item.said.get("flip")))
    sized = lambda im, k: im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    for i, (s, (x, y, k)) in enumerate(zip(item.shows, lies)):
        name, k = f"{item.name}-{i}-{s.element}", k * laid.scale
        if s.rig:
            pieces = []
            for p in s.rig.order:
                im = sized(p.image, k)
                im.save(file := out / f"{name}-{p.name}.png", compress_level=1)
                pieces.append(Piece(p, file, k, reach(im, {n: ((px - p.corner[0]) * k, (py - p.corner[1]) * k) for n, (px, py, _) in p.pins.items()}) if p.pins else 0))
            laid.shown.append((pieces, (x, y, k / laid.scale)))
            continue
        im = pictures.read(library.image(video, s.element))
        im = im if round(im.width * k) == im.width else sized(im, k)
        if im.size != laid.size:
            whole = Image.new("RGBA", laid.size)
            whole.paste(im, (round((x - box[0]) * laid.scale), round((y - box[1]) * laid.scale)))
            im = whole
        (ImageOps.mirror(im) if laid.flip else im).save(file := out / f"{name}.png", compress_level=1)
        laid.shown.append(file)
    return laid


def over(video: Path, first: str, other: str, item: Item) -> tuple[float, float, float]:
    """Where another element lies on the first, in the first's px, and how many of these one of its own is: as they lie on one canvas when
    their pictures are of one size, or anchor on anchor and as high."""
    if first == other:
        return 0, 0, 1.0
    a, b = library.told(video, first), library.told(video, other)
    if a and b and a["size"] == b["size"]:
        return b["box"][0] - a["box"][0], b["box"][1] - a["box"][1], 1.0
    (w, h), (w2, h2) = item.wide, library.size(library.image(video, other))
    k = h / h2
    return item.anchor[0] * (w - w2 * k), item.anchor[1] * (h - h2 * k), k
