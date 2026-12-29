"""A scene's script, chapters/C01/scenes/S01-01/scene.jsonl, worked out before EffectCraft: what stands in it, where and how far, and how
each thing goes on every frame. Places are said as they are seen on the frame, and here they become places in the depth of the scene."""
from __future__ import annotations

import functools
import hashlib
import json
from dataclasses import dataclass, field as made
from pathlib import Path

from PIL import Image, ImageOps

from lib import acts, cards, library, motion, pictures
from lib.chapters import Scene
from lib.frame import FPS, H, W, ZOOM
from lib.paths import Fail
from lib.script import colour, field, plan_of, style_of

PLACED = {"x", "y", "depth", "rotation", "alpha", "tilt", "turn", "at", "until", "in", "blend", "as"}
KEYS = {"add": PLACED | {"size", "flip", "anchor"}, "solid": PLACED | {"size", "color"}, "line": PLACED - {"x", "y"} | {"points", "color", "width", "closed"},
        "text": PLACED - {"as"} | {"size", "ink", "accent"}, "light": {"as", "kind", "x", "y", "depth", "color", "intensity", "aim", "values"},
        "camera": set(), "effect": {"on", "values", "as"}, "style": {"on", "values", "as"}, "act": {"of", "at", "until"}, "swap": {"to", "at"},
        "remove": {"at"}, "sound": {"at"}, "cmd": {"params", "as"}, "move": {"at", "for", "to", "by", "from", "ease"}}
CAMERA = {"x": W / 2, "y": H / 2, "zoom": 1, "roll": 0, "tilt": 0, "turn": 0, "focus": 0, "aperture": 0}
SOFT = 2.5      # a drawing shown larger than this many times the pixels of the picture that it was drawn from has too little in it
NEARER = 1.4      # and one shown so many times larger than its row says, too few shapes; an act, too few pixels
LARGEST = 4096      # px: the longer side of a picture that a scene takes


@dataclass
class Show:
    """What an element shows from a frame on: its picture, or one of its acts, or another element in its place."""
    start: int
    element: str
    act: str = ""
    end: int | None = None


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

    def element(self, name: str) -> tuple[int, int]:
        """The size of an element that is drawn."""
        if name not in self.chapter.elements:
            raise ValueError(f"«العناصر» has no {name}")
        library.image(self.scene.video, name)
        return library.size(self.scene.video, name)

    def _add(self, n: int, d: dict) -> None:
        (wide, high), name = self.element(d["add"]), str(d.get("as") or d["add"])
        behind = self.chapter.elements[d["add"]].kind == "background" or library.told(self.scene.video, d["add"]).get("kind") == "background"
        d = self.at_home(d, wide, high, behind)
        item = self.stand(n, name, "picture", d)
        item.wide, item.k, item.shows = (wide, high), d["size"] / max(wide, high), [Show(item.start, d["add"])]
        if "anchor" in d:
            item.anchor = tuple(float(v) for v in d["anchor"])

    def at_home(self, d: dict, wide: int, high: int, behind: bool) -> dict:
        """Where it stands when its line does not say: a background fills the frame, and a thing is where it was in the picture of this scene."""
        if {"x", "y", "size"} <= set(d):
            return d
        if d.get("in") and (on := self.found(d["in"])).shows and library.drawn_over(self.scene.video, d["add"]) == on.shows[0].element:
            return {"x": on.wide[0] / 2, "y": on.wide[1] / 2, "size": max(on.wide), **d}      # it lies on it as it was drawn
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

    def _act(self, n: int, d: dict) -> None:
        item, start = self.found(d["of"]), self.scene.frame(d.get("at", 0))
        if item.kind != "picture":
            raise ValueError(f"{d['of']} is no element")
        self.change(item, Show(start, item.shows[-1].element, d["act"], self.scene.frame(d["until"]) if "until" in d else None))
        acts.made(self.scene.video, item.shows[-1].element, d["act"])

    def _swap(self, n: int, d: dict) -> None:
        item = self.found(d["swap"])
        self.element(d["to"])
        self.change(item, Show(self.scene.frame(d["at"]), d["to"]))

    def change(self, item: Item, show: Show) -> None:
        if show.start < item.shows[-1].start:
            raise ValueError(f"{item.name} changes at {show.start / FPS:.2f} s, before its change that is written above it: they go in the order of their time")
        if show.start == item.shows[-1].start:
            item.shows.pop()
        item.shows.append(show)

    def _remove(self, n: int, d: dict) -> None:
        self.found(d["remove"]).end = max(self.scene.frame(d["at"]), 1)

    def _sound(self, n: int, d: dict) -> None:
        self.sounds.append((round(self.scene.frame(d.get("at", 0)) / FPS, 2), str(d["sound"])))

    def _cmd(self, n: int, d: dict) -> None:
        self.commands.append((n, d))

    def _move(self, n: int, d: dict) -> None:
        if not (track := self.names.get(d["move"])):
            raise ValueError(f"nothing named {d['move']}; there are {', '.join(self.names)}")
        said = motion.moved(d, self.scene.second, FPS)
        if any(e["name"] == d["move"] for e in self.effects) and (new := [k for part in said[2:5] for k in part if k not in track.rest]):
            raise ValueError(f'{", ".join(dict.fromkeys(new))}: what a move changes in an effect or a style stands in its "values" first')
        track.move(*said)

    # ---------- what is made of it ----------

    def largest(self, item: Item) -> float:
        """The most px of the frame that one of its own ever takes."""
        frames = [*range(item.start, item.end, 3), item.end - 1]
        return max(item.own * item.seen(f, self.camera) for f in frames)

    def soft(self) -> list[str]:
        """What is shown larger than it was drawn for."""
        out, video = [], self.scene.video
        for i in (i for i in self.items.values() if i.kind == "picture"):
            k = self.largest(i)
            for name in dict.fromkeys(s.element for s in i.shows):
                said, px = library.told(video, name), round(k * max(i.wide))
                if said and (times := k * library.drawn_px(said)) > SOFT:
                    out.append(f"{i.name} is shown {times:.1f} times the size of the picture that it is drawn from: it bears {SOFT:g}; a larger picture of it, or a smaller place")
                elif said and said["kind"] != "background" and px > NEARER * (was := library.seen(video, name) or px):
                    out.append(f"{name} is seen {px} px large, and its row says {was}: the number in its row, then vectors.py {video} {name}, and what the drawing changed")
            for s in i.shows:
                if s.act and k > NEARER * (was := acts.made(video, s.element, s.act)["scale"]):
                    out.append(f'{s.element}/{s.act} is seen {k / was:.1f} times the size it was drawn at: "large": {min(k, 2):.1f} in its first line, then act.py {video} {s.element}')
        return out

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
        for name in dict.fromkeys((s.element, s.act) for i in self.items.values() for s in i.shows):
            h.update((library.digest(sc.video, name[0]) + (pictures.digest(library.folder(sc.video, name[0]) / f"{name[1]}.jsonl") if name[1] else "")).encode())
        return h.hexdigest()[:16]


# ---------- the pictures of an element, all on one canvas ----------

@dataclass
class Laid:
    """What an element shows, each on the same canvas, so that one takes the place of another without a jump."""
    box: tuple      # the canvas in the element's own px: left, top, right, bottom
    scale: float      # px of its files for one of its first element's
    files: dict = made(default_factory=dict)      # (element, act) -> its picture, or the folder of its frames
    acts: dict = made(default_factory=dict)


def lay(plan: Plan, item: Item, out: Path) -> Laid:
    """Writes an element's pictures at the size they are shown at, so that EffectCraft takes them pixel for pixel."""
    video, first, flip = plan.scene.video, item.shows[0].element, bool(item.said.get("flip"))
    where, boxes, sharp, laid_acts = {}, [], [], {}
    for element, act in dict.fromkeys(x for s in item.shows for x in ((s.element, s.act), *([(s.element, "")] if s.end is not None else []))):
        x, y, k = over(video, first, element, item)
        size, at = library.size(video, element), (0, 0)
        if act:
            laid_acts[element, act] = said = acts.made(video, element, act)
            size, at = [v / said["scale"] for v in said["size"]], said["corner"]
            sharp.append(said["scale"] / k)
        left, top = x + at[0] * k, y + at[1] * k
        where[element, act] = (left, top, size[0] * k, size[1] * k, k)
        boxes.append((left, top, left + size[0] * k, top + size[1] * k))
    box = tuple(f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
    laid = Laid(box, min(plan.largest(item), LARGEST / max(box[2] - box[0], box[3] - box[1]), *sharp), acts=laid_acts)      # an act is as sharp as it was drawn
    canvas = max(1, round((box[2] - box[0]) * laid.scale)), max(1, round((box[3] - box[1]) * laid.scale))

    def put(im: Image.Image, left: float, top: float, wide: float, high: float) -> Image.Image:
        size = max(1, round(wide * laid.scale)), max(1, round(high * laid.scale))
        im = im if size == im.size else im.resize(size, Image.LANCZOS)
        if size != canvas:
            whole = Image.new("RGBA", canvas)
            whole.paste(im, (round((left - box[0]) * laid.scale), round((top - box[1]) * laid.scale)))
            im = whole
        return ImageOps.mirror(im) if flip else im
    for (element, act), (*at, k) in where.items():
        name = f"{item.name}-{element}{'-' + act if act else ''}"
        if act:
            target = out / name
            target.mkdir(parents=True)
            for f in sorted((library.folder(video, element) / act).glob("frame_*.png")):
                put(pictures.read(f), *at).save(target / f.name, compress_level=1)
        else:
            target = out / f"{name}.png"
            put(pictures.read(library.larger(video, element, k * laid.scale)), *at).save(target, compress_level=1)
        laid.files[element, act] = target
    return laid


def over(video: Path, first: str, other: str, item: Item) -> tuple[float, float, float]:
    """Where another element lies on the first, in the first's px, and how many of these one of its own is: as they lie on one canvas when
    their pictures are of one size, or anchor on anchor and as high."""
    if first == other:
        return 0, 0, 1.0
    a, b = library.told(video, first), library.told(video, other)
    if a and b and a["size"] == b["size"]:
        px = library.drawn_px(a)
        return (b["box"][0] - a["box"][0]) * px, (b["box"][1] - a["box"][1]) * px, px / library.drawn_px(b)
    (w, h), (w2, h2) = item.wide, library.size(video, other)
    k = h / h2
    return item.anchor[0] * (w - w2 * k), item.anchor[1] * (h - h2 * k), k
