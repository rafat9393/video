"""An element drawn: its picture turns by itself into rich shapes (lib/shapes.py), and VectorCraft takes them as a drawing of its own; or it is drawn
from nothing, by VectorCraft's commands alone. What the drawing's script, elements/<name>/drawing.jsonl, says of colours, parts and joints is done on the way."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lib import bend, craft, cutting, library, pictures, rig, shapes, svg
from lib.frame import H, rgb as colour
from lib.paths import Fail
from lib.script import field, style_of

KEYS = {"canvas": set(), "detail": set(), "under": set(), "colors": {"outline", "word", "without"}, "part": {"pivot", "outline", "word", "without", "behind"}, "joint": {"at", "to"}, "command": {"params", "as"}}
COLOURS = {"light", "contrast", "saturation", "tint", "much"}
BACKGROUND = 4     # times as many shapes for one: it is the whole frame, and never moves by itself
OFF = 30           # of 255: how far a block of a picture may be from the same block of another
BLOCKS = 0.05      # of them, more of which are farther off than that when two pictures are not the same drawing


def richness(video: Path) -> int:
    """«غنى الرسم»: how many shapes a thing is drawn with that fills the frame from top to bottom."""
    said = "".join(c for c in (field(style_of(video), "غنى الرسم") or "") if c.isdigit())
    if not said or not 100 <= int(said) <= 20_000:
        raise Fail("«غنى الرسم» in the style is a number from 100 to 20000")
    return int(said)


def count(video: Path, name: str) -> int:
    """How many shapes an element is drawn with, for how large it is ever seen."""
    detail = next((float(d["detail"]) for d in library.lines(video, name) if isinstance(d.get("detail"), (int, float))), 1)
    much = BACKGROUND if library.told(video, name).get("kind") == "background" else min(max((library.seen(video, name) or H) / H, 0.25), BACKGROUND)
    return round(richness(video) * much * detail)


def of(video: Path, name: str) -> str:
    """What an element is drawn from, but for how many shapes it has."""
    under = next((str(d["under"]) for d in library.lines(video, name) if "under" in d), "")
    return pictures.digest(*(library.folder(video, name) / f for f in ("cut.json", "drawing.jsonl")), *([library.folder(video, under) / "cut.json"] if under else []))


def due(video: Path, name: str) -> bool:
    kept = library.folder(video, name)
    said = json.loads((kept / "drawn.json").read_text(encoding="utf-8")) if (kept / "drawn.json").is_file() and (kept / "element.png").is_file() else {}
    return (said.get("of"), said.get("asked")) != (of(video, name), count(video, name) if library.told(video, name) else 0)


class Drawing:
    """An element's script, read and checked, before anything is drawn."""

    def __init__(self, video: Path, name: str):
        self.video, self.name, self.dir, self.said = video, name, library.folder(video, name), library.told(video, name)
        self.colours, self.cuts, self.joints, self.steps, self.lines = [], [], [], [], []
        self.under, self.names, self.bad, self.refused = "", {}, [], []
        self.script, self.found = self.dir / "drawing.jsonl", self.dir / "drawing-found.json"
        for n, raw in enumerate(self.script.read_text(encoding="utf-8").splitlines() if self.script.is_file() else (), 1):
            if raw.strip() and not raw.lstrip().startswith("#"):
                try:
                    self.line(n, json.loads(raw))
                except (ValueError, KeyError, TypeError, Fail) as e:
                    self.bad.append(f"line {n}: " + (f"it lacks {e}" if isinstance(e, KeyError) else str(e)))
        if not self.said and not self.steps:
            self.bad.append("no line says what it draws")
        if not self.bad:
            self.size = library.size(video, name)
        if self.bad:
            raise Fail(f"{len(self.bad)} lines to correct in {self.script}; VectorCraft was not started\n    " + "\n    ".join(self.bad))

    def line(self, n: int, d: dict) -> None:
        kind = next((k for k in KEYS if k in d), None) if isinstance(d, dict) else None
        if not kind or set(d) - KEYS[kind] - {kind}:
            raise ValueError(f"a line is one of {', '.join(KEYS)}" if not kind else f"{kind}: no {', '.join(sorted(set(d) - KEYS[kind] - {kind}))}; it takes {', '.join(sorted(KEYS[kind])) or 'nothing else'}")
        if not self.said and kind not in ("canvas", "joint", "command"):
            raise ValueError(f"{kind} is of what is drawn from a picture; this one is drawn from nothing")
        if self.said and kind == "canvas":
            raise ValueError("canvas is of what is drawn from nothing; this one is drawn from its picture")
        if kind == "canvas" and not isinstance(d["canvas"], str) and not (len(d["canvas"]) == 2 and all(1 <= float(v) <= 8192 for v in d["canvas"])):
            raise ValueError("canvas is [width, height], or the name of an element that it is drawn over")
        if kind == "detail":
            if not 0.2 <= float(d["detail"]) <= 4:
                raise ValueError("detail is from 0.2 to 4, times as many shapes as it would have")
        elif kind == "under":
            self.under = str(d["under"])
        elif kind == "colors":
            if not d["colors"] or set(d["colors"]) - COLOURS:
                raise ValueError(f"colors takes {', '.join(sorted(COLOURS))}")
            colour(d["colors"].get("tint", "#000000"))
            self.colours.append((n, d))
        elif kind == "part":
            if self.said.get("kind") == "background":
                raise ValueError("a background stays as it is: what moves in it is an element of its own")
            if not ("outline" in d) ^ ("word" in d):
                raise ValueError('a part has "outline", drawn on the element\'s grid, or "word", which SAM 3 finds it by')
            d["pivot"] = [float(v) for v in d["pivot"]]
            self.named(d["part"])
            self.cuts.append((n, d))
        elif kind == "joint":
            if self.said.get("kind") == "background":
                raise ValueError("a background stays as it is: what bends in it is an element of its own")
            self.named(d["joint"])
            self.joints.append(bend.joint(d))
        elif kind == "command":
            self.command(n, d)

    def named(self, name: str) -> None:
        if name == rig.BODY or name in (*(d["part"] for _, d in self.cuts), *(j.name for j in self.joints)):
            raise ValueError(f"{name} is there already")
        if not all(part and part.replace("-", "").isalnum() and part.isascii() and part == part.lower() for part in str(name).split(".")):
            raise ValueError(f"{name!r}: a name is small Latin letters and digits, with a . before what the one ahead of it carries: arm.hand")

    def command(self, n: int, d: dict) -> None:
        """A step of VectorCraft's, with every "@name" as the id of what an earlier step made."""
        first = 0 if self.said else 2      # a drawing from nothing has two steps before it

        def ids(v):
            if isinstance(v, dict):
                return {k: ids(x) for k, x in v.items()}
            if isinstance(v, list):
                return [ids(x) for x in v]
            if isinstance(v, str) and v.startswith("@"):
                if v[1:] not in self.names:
                    raise ValueError(f"nothing before it is named {v[1:]}")
                return self.names[v[1:]]
            return v
        step = {"command": d["command"], "params": ids(d.get("params", {}))}
        if wrong := craft.unfit("vectorcraft", step["command"], step["params"]):
            self.refused.append((step["command"], d.get("params", {}), wrong))
            raise ValueError(f"{step['command']} {json.dumps(d.get('params', {}), ensure_ascii=False)}: {wrong}")
        where = craft.made(step["command"])
        for i, x in enumerate(d["as"] if isinstance(d.get("as"), list) else [d["as"]] if d.get("as") else []):
            self.names[x] = f"${len(self.steps) + first}." + (f"ids.{i}" if where.startswith("ids") else where)
        self.steps.append(step)
        self.lines.append(n)

    # ---------- the picture that it is drawn from ----------

    def mask(self, n: int, d: dict) -> np.ndarray:
        """Where a line's outline is, or what SAM 3 finds by its word; all of the element when it has neither."""
        if "word" in d:
            lines = self.asked(d["word"])
        elif "outline" in d:
            lines = [cutting.outline(x) for x in ([d["outline"]] if isinstance(d["outline"], str) else d["outline"])]
        else:
            return np.ones(self.size[::-1], np.float32)
        return cutting.box(cutting.mask(self.size, lines, [cutting.outline(d["without"])] if "without" in d else ()), 1)

    def asked(self, word: str) -> list:
        """What SAM 3 found for a word, asked once."""
        said, now = json.loads(self.found.read_text(encoding="utf-8")) if self.found.is_file() else {}, self.said["of"]
        if said.get("of") != now:
            said = {"of": now}
        if word not in said:
            if not cutting.key():
                raise Fail(f'no {cutting.KEY}, so «{word}» is found by an "outline"')
            on = Image.new("RGBA", self.size, "#808080")
            on.alpha_composite(library.cutout(self.video, self.name).convert("RGBA"))
            if not (lines := cutting.chosen(cutting.ask(on, [cutting.split(word)[0]]), word)):
                raise Fail(f"SAM 3 found no «{word}» in {self.name}: another word, or its outline")
            said[word] = lines
            self.found.write_text(json.dumps(said, ensure_ascii=False), encoding="utf-8")
        return said[word]

    def pieces(self) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        """The element's picture in the video's colours, and cut into its parts, back to front, what is under them carried on beneath them."""
        whole = np.asarray(library.cutout(self.video, self.name).convert("RGBA"), np.float32) / 255
        rgb, alpha = whole[..., :3], whole[..., 3]
        for n, d in self.colours:
            rgb = tuned(rgb, self.mask(n, d), d["colors"])
        left, cut = np.ones(alpha.shape, np.float32), {}
        for n, d in reversed(self.cuts):      # what is written last is in front, and is cut first
            m = self.mask(n, d) * left
            if (m * alpha).max(initial=0) < 0.5:
                raise Fail(f"line {n}: {d['part']}: nothing of the element is in its outline")
            left *= 1 - m
            cut[d["part"]] = rgb, alpha * m
        body = rgb, alpha
        if self.under:
            body = self.other(rgb, alpha)
        elif cut:
            deep = beneath(alpha, left)
            body = np.where((left > 0.98)[..., None], rgb, cutting.spread(rgb, (left > 0.98) & (alpha > 0.98))), alpha * np.maximum(left, deep)
        back = [d["part"] for _, d in self.cuts if d.get("behind")]
        order = [*back, rig.BODY, *(d["part"] for _, d in self.cuts if d["part"] not in back)]
        return {x: {**cut, rig.BODY: body}[x] for x in order}

    def other(self, rgb: np.ndarray, alpha: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The same element without its parts, from a picture of its own, where this one is."""
        a, b = self.said, library.told(self.video, self.under)
        if not b or a["size"] != b["size"]:
            raise Fail(f"{self.under} is on another canvas than {self.name}: it is the same picture without the part, of the same size")
        k = library.drawn_px(a)
        im = library.cutout(self.video, self.under).convert("RGBA")
        im = im.resize([max(1, round((b["box"][i + 2] - b["box"][i]) * k)) for i in (0, 1)], Image.LANCZOS)
        on = Image.new("RGBA", self.size)
        on.paste(im, tuple(round((b["box"][i] - a["box"][i]) * k) for i in (0, 1)))
        whole = np.asarray(on, np.float32) / 255
        out = whole[..., :3]
        for n, d in self.colours:
            out = tuned(out, self.mask(n, d), d["colors"])
        return out, whole[..., 3]

    # ---------- the drawing ----------

    def traced(self, most: int) -> tuple[bytes, dict[str, list]]:
        """The element's picture as an SVG, a group for each part, and each part's pivot."""
        made, pivots = self.pieces(), {d["part"]: d["pivot"] for _, d in self.cuts}
        area = {name: float((alpha > 0.5).sum()) for name, (_, alpha) in made.items()}
        groups = []
        for name, (rgb, alpha) in made.items():
            under, over = shapes.traced(rgb, alpha, max(round(most * area[name] / sum(area.values())), 60))
            say = lambda these: "".join(f'<path fill="{c}" d="{d}"/>' for c, d in these)
            groups.append(f'<g id="part-{name}"><g id="under-{name}">{say(under)}</g>{say(over)}</g>')
        wide, high = self.size
        return f'<svg xmlns="{svg.NS}" viewBox="0 0 {wide} {high}" width="{wide}" height="{high}">{"".join(groups)}</svg>'.encode(), {n: pivots.get(n, [wide / 2, high]) for n in made}

    def build(self) -> dict:
        """Draws it in VectorCraft, and takes apart what moves in it. Answers with what drawn.json says of it."""
        wide, high = self.size
        most, begun, pivots = 0, None, {rig.BODY: [wide / 2, high]}
        for f in (*self.dir.glob("element*.png"), self.dir / "drawn.json"):
            f.unlink(missing_ok=True)
        shutil.rmtree(self.dir / "rig", ignore_errors=True)
        if self.said:
            most, begun = count(self.video, self.name), self.dir / "traced.svg"
            data, pivots = self.traced(most)
            begun.write_bytes(data)
            steps = self.steps
        else:      # no black line round every shape
            steps = [{"command": "file.new", "params": {"width": wide, "height": high}}, {"command": "paint.setStroke", "params": {"none": True, "defaultsOnly": True}}, *self.steps]
        kept, picture = self.dir / "drawing.svg", self.dir / "element.png"
        try:
            craft.draw(steps, [self.dir / "drawing.vectorcraft", kept, picture], wide, begun)
        except craft.Refused as e:
            at = e.number - len(steps) + len(self.steps)
            if not 0 <= at < len(self.steps):
                raise Fail(f"VectorCraft: {e.message}") from e
            step = self.steps[at]
            self.refused.append((step["command"], step["params"], e.message))
            raise Fail(f"line {self.lines[at]}: {step['command']} {json.dumps(step['params'], ensure_ascii=False)[:400]}\n    {e.message}\n    takes {craft.catalogue('vectorcraft').get(step['command'])}") from e
        if begun:
            same(pictures.read(picture), svg.draw(kept.read_bytes() if self.steps else data, wide), "VectorCraft's picture of it is not what it was given")
            begun.unlink()
        if self.joints or self.cuts:
            rig.split(kept, self.dir / "rig", pivots, self.joints)
        said = {"of": of(self.video, self.name), "asked": most, "shapes": len(shapes_in(kept.read_bytes()))}
        (self.dir / "drawn.json").write_text(json.dumps(said), encoding="utf-8")
        return said


def sample(im: Image.Image, most: int) -> Image.Image:
    """A whole picture as it is drawn, with no program: what a look of the style is seen by."""
    rgb = np.asarray(im.convert("RGB"), np.float32) / 255
    under, over = shapes.traced(rgb, np.ones(rgb.shape[:2], np.float32), most)
    said = "".join(f'<path fill="{c}" d="{d}"/>' for c, d in under + over)
    return svg.draw(f'<svg xmlns="{svg.NS}" viewBox="0 0 {im.width} {im.height}" width="{im.width}" height="{im.height}">{said}</svg>'.encode(), im.width).convert("RGB")


def shapes_in(data: bytes) -> list:
    import xml.etree.ElementTree as ET
    from lib.geometry import SHAPES
    return [el for el in ET.fromstring(data).iter() if rig.tag(el) in SHAPES]


def same(one: Image.Image, other: Image.Image, why: str) -> None:
    """Stops when a program's picture is not that of what it was given: a part that is missing, or is somewhere else."""
    small = []
    for im in (one, other):
        on = Image.new("RGBA", im.size, "#808080")
        on.alpha_composite(im.convert("RGBA"))
        small.append(np.asarray(on.convert("RGB").resize((max(1, other.width // 8), max(1, other.height // 8)), Image.BOX), np.int16))
    off = (np.abs(small[0] - small[1]).max(-1) > OFF).mean()
    if off > BLOCKS:
        raise Fail(f"{why}: {off:.0%} of it is something else")


# ---------- the picture's colours, and what is under a part ----------

TO_LMS = np.array([[0.4122214708, 0.2119034982, 0.0883024619], [0.5363325363, 0.6806995451, 0.2817188376], [0.0514459929, 0.1073969566, 0.6299787005]])
TO_LAB = np.array([[0.2104542553, 1.9779984951, 0.0259040371], [0.7936177850, -2.4285922050, 0.7827717662], [-0.0040720468, 0.4505937099, -0.8086757660]])


def tuned(rgb: np.ndarray, mask: np.ndarray, by: dict) -> np.ndarray:
    """A picture in other colours where the mask is: "light", "contrast" and "saturation" times as much, and "tint", a colour that takes the place of
    its own, "much" of it (1: all), while its lights and shades stay."""
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    lab = np.cbrt(linear @ TO_LMS) @ TO_LAB
    here = mask > 0.5
    middle = lab[here][:, 0].mean() if here.any() else 0.5
    lab[..., 0] = np.clip((middle + (lab[..., 0] - middle) * by.get("contrast", 1)) * by.get("light", 1), 0, 1)
    if "tint" in by:
        c = np.array(colour(by["tint"])) / 255
        goal, much = (np.cbrt(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ TO_LMS) @ TO_LAB), by.get("much", 1)
        near = np.clip(4 * lab[..., :1] * (1 - lab[..., :1]), 0, 1) / max(4 * goal[0] * (1 - goal[0]), 0.3)      # black and white take no colour
        lab[..., 1:] += (goal[1:] * near - lab[..., 1:]) * much
    lab[..., 1:] *= by.get("saturation", 1)
    linear = np.clip((lab @ np.linalg.inv(TO_LAB)) ** 3 @ np.linalg.inv(TO_LMS), 0, 1)
    out = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    return (rgb + (out - rgb) * mask[..., None]).astype(np.float32)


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
