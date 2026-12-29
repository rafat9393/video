"""What moves by itself in a drawing: its parts, each a layer of its own that turns about its pivot, and the joints at which a part bends in
one piece (lib/bend.py). It is kept in elements/<name>/rig/: split.json, and an SVG for every part, all on the drawing's own sheet."""
from __future__ import annotations

import copy
import functools
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from lib import bend, motion, svg
from lib.geometry import IDENT, SHAPES, mul, parse_transform
from lib.paths import Fail

BODY = "body"      # all of the drawing that is in no other part
MESH = 960         # px: the longer side of a drawing as it bends. lib/bend.py solves for a mesh of fixed squares, all at once, so its time grows fast
HELD = {"defs", "symbol", "clipPath", "mask", "linearGradient", "radialGradient"}      # what they hold is not drawn where it stands


# ---------- an SVG and what is in it: as it is in rafat9393/Reels, tools/lib/rig.py ----------

def tag(el) -> str:
    return el.tag.split("}")[-1]


@dataclass
class Node:
    """An element, with what it takes from those above it."""
    el: ET.Element
    matrix: tuple
    style: dict


def style_of(el) -> dict:
    style = {k: el.get(k) for k in ("fill", "stroke", "stroke-width", "opacity", "display", "visibility", "filter") if el.get(k) is not None}
    for one in (el.get("style") or "").split(";"):
        name, colon, value = one.partition(":")
        if colon:
            style[name.strip()] = value.strip()
    return style


def walk(root) -> list[Node]:
    out = []

    def down(el, matrix, taken):
        style = {**{k: v for k, v in taken.items() if k not in ("display", "visibility", "opacity")}, **style_of(el)}
        matrix = mul(matrix, parse_transform(el.get("transform")))
        out.append(Node(el, matrix, style))
        for child in el:
            down(child, matrix, style)
    down(root, IDENT, {"fill": "#000000"})
    return out


def within(name: str, names) -> str | None:
    """The nearest of these names that one lies in: arm.hand for arm.hand.cup."""
    while name := name.rpartition(".")[0]:
        if name in names:
            return name
    return None


# ---------- taking a drawing apart ----------

def only(root: ET.Element, wanted: str) -> ET.Element:
    """A copy with one part's shapes alone."""
    out = copy.deepcopy(root)

    def keep(el, part):
        for child in list(el):
            m = re.fullmatch(r"part-(.+)", child.get("id") or "")
            inner = m[1] if m else part
            if tag(child) in SHAPES | {"use"}:
                if inner != wanted:
                    el.remove(child)
            elif tag(child) not in HELD:
                keep(child, inner)
                if tag(child) == "g" and not len(child):
                    el.remove(child)
    keep(out, BODY)
    return out


def among(root: ET.Element, wanted: set[int]) -> bytes:
    """A copy with these of its shapes alone, by their place in it."""
    out = copy.deepcopy(root)
    gone = {id(el) for n, el in enumerate(el for el in out.iter() if tag(el) in SHAPES) if n not in wanted}
    for above in reversed(list(out.iter())):
        for el in list(above):
            if id(el) in gone or tag(el) == "g" and not len(el):
                above.remove(el)
    return ET.tostring(out)


def beneath(root: ET.Element) -> int:
    """How many of the shapes of a part lie under all the others, in the group that lib/drawing.py puts them in."""
    group = next((el for el in root.iter() if (el.get("id") or "").startswith("under-")), None)
    return sum(tag(el) in SHAPES for el in group.iter()) if group is not None else 0


def scaled(data: bytes, k: float) -> bytes:
    """An SVG k times its size."""
    root = ET.fromstring(carried(data, (k, 0, 0, k, 0, 0)))
    x, y, wide, high = (v * k for v in svg.box(data))
    root.attrib |= {"viewBox": f"{x:g} {y:g} {wide:g} {high:g}", "width": f"{wide:g}", "height": f"{high:g}"}
    return ET.tostring(root)


def smaller(j: bend.Joint, k: float) -> bend.Joint:
    return j._replace(at=(j.at[0] * k, j.at[1] * k), to=(j.to[0] * k, j.to[1] * k))


def split(drawing: Path, out: Path, parts: dict[str, list], joints: list[bend.Joint]) -> None:
    """Writes a drawing's parts apart. parts: the pivot of each, back to front. Of a part that bends, what lies near none of its joints goes with
    one of them as it is, and is kept on its own; so a pose draws again what bends, and the large shapes that lie under it all, and no more."""
    out.mkdir(parents=True)
    data = drawing.read_bytes()
    root, sheet, pieces, names = ET.fromstring(data), svg.box(data), [], {*parts, *(j.name for j in joints)}
    k = min(MESH / max(sheet[2:]), 1)
    holds = {n: within(n, names) or BODY for n in names if n != BODY}

    def part_of(name: str) -> str:
        return name if name in parts else part_of(holds[name])

    def keep(name: str, data: bytes) -> dict:
        (out / f"{name}.svg").write_bytes(data)
        if not (seen := svg.region(data, sheet, 0.5).getchannel("A").getbbox()):
            raise Fail(f"part {name}: the drawing has nothing in it")
        return {"file": f"{name}.svg", "box": [2 * v for v in seen], "shapes": len(re.findall(rb"<(?:\w+:)?(?:path|rect|circle|ellipse|line|polyline|polygon)\b", data))}
    for name, pivot in parts.items():
        mine = only(root, name)
        piece = {"part": name, "pivot": pivot, "parent": holds.get(name), **keep(name, ET.tostring(mine)), "still": {}}
        x0, y0, x1, y1 = piece["box"]
        if name != BODY and max(x0 - pivot[0], pivot[0] - x1, y0 - pivot[1], pivot[1] - y1) > 0.15 * max(x1 - x0, y1 - y0):
            raise Fail(f"part {name}: its pivot, {pivot[0]:g},{pivot[1]:g}, is off it: the place that it turns about, where it is held")
        if here := [j._replace(on=holds[j.name] if holds[j.name] not in parts else None) for j in joints if part_of(j.name) == name]:
            try:
                bent, under = bend.Bent(scaled(ET.tostring(mine), k), [smaller(j, k) for j in here]), beneath(mine)
            except Fail as e:      # it says a place in the px of its mesh
                raise Fail(re.sub(r"([\d.]+),([\d.]+)", lambda m: f"{float(m[1]) / k:g},{float(m[2]) / k:g}", str(e))) from None
            still = {}
            for n, (_, _, at, _) in enumerate(bent.shapes):
                by = bent.by[at]
                if under and n >= under and not bent.free[by].any() and len(of := set(bent.whose[by].ravel().tolist())) == 1:
                    still.setdefault(of.pop(), set()).add(n)
            whole = set(range(len(bent.shapes)))
            piece |= keep(name, among(mine, whole.difference(*still.values())))
            (out / piece["file"]).write_bytes(scaled((out / piece["file"]).read_bytes(), k))
            piece["still"] = {([name] + [j.name for j in bent.joints])[i]: keep(f"{name} {i}", among(mine, which)) for i, which in sorted(still.items())}
        pieces.append(piece)
    pieces += [{"part": j.name, "file": "split.json", "pivot": [*j.at], "to": [*j.to], "parent": holds[j.name]} for j in joints]
    (out / "split.json").write_text(json.dumps({"size": sheet[2:], "scale": k, "pieces": pieces}, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- as it stands ----------

@dataclass
class Layer:
    """A piece that AniCraft holds as one symbol: of a part, what bends in it, or what goes with one of its joints, or the part, as it is."""
    name: str
    part: str
    goes: str              # the part or the joint that it goes with
    file: Path
    box: list
    shapes: int
    bends: bool


class Rig:
    """A drawing's parts and joints, by their names. own, below, is how each has moved about its pivot, a matrix."""

    def __init__(self, folder: Path):
        said = json.loads((folder / "split.json").read_text(encoding="utf-8"))
        self.folder, self.size, self.scale, self.said, self.layers = folder, tuple(said["size"]), said["scale"], {p["part"]: p for p in said["pieces"]}, []
        self.joints = [n for n, p in self.said.items() if "to" in p]
        for n, p in self.said.items():
            if n not in self.joints:
                self.layers.append(Layer(n, n, n, folder / p["file"], p["box"], p["shapes"], any(self.part_of(j) == n for j in self.joints)))
                self.layers += [Layer(f"{n} {goes}", n, goes, folder / s["file"], s["box"], s["shapes"], False) for goes, s in p["still"].items()]

    def part_of(self, name: str) -> str:
        """The part that a joint bends."""
        while name in self.joints:
            name = self.said[name]["parent"]
        return name

    def stands(self, name: str | None, own: dict[str, tuple], on: str | None = None) -> tuple:
        """Where a part or a joint has gone, with all that carries it; or how far a joint has gone on the part that it is in."""
        return IDENT if name is None or name == on else motion.times(self.stands(self.said[name]["parent"], own, on), own.get(name, IDENT))

    def pose(self, layer: Layer, own: dict[str, tuple]) -> dict[str, tuple]:
        """How far each joint of a layer that bends has carried what it moves; nothing while all of them rest."""
        moved = {j: self.stands(j, own, layer.part) for j in self.joints if layer.bends and self.part_of(j) == layer.part}
        return moved if any(m != IDENT for m in moved.values()) else {}

    def picture(self, own: dict[str, tuple], at: tuple, k: float):
        """The drawing as it stands: a part of its sheet (left, top, width, height), k px to one of its own."""
        from PIL import Image
        out = None
        for x in self.layers:
            pose, m = self.pose(x, own), self.stands(x.goes, own)
            m = motion.times(m, (1 / self.scale, 0, 0, 1 / self.scale, 0, 0)) if x.bends else m
            seen = svg.region(carried(drawn(x.file, pose)[0] if pose else x.file.read_bytes(), m), at, k)
            out = Image.alpha_composite(out, seen) if out else seen
        return out

    def turned(self, name: str, degrees: float) -> dict[str, tuple]:
        """A part or a joint turned about its pivot, and nothing else."""
        return {name: about(self.said[name]["pivot"], {"x": 0, "y": 0, "rotation": degrees, "scale": 1})}

    def reach(self, name: str, own: dict[str, tuple]) -> tuple:
        """The box of what a part or a joint moves, as it stands."""
        carries = lambda n: n is not None and (n == name or carries(self.said[n]["parent"]))
        found = [p for x in self.layers if carries(x.goes) for p in corners(x.box, self.stands(x.goes, own))]
        found += [motion.put(self.stands(name, own), *self.said[name][k]) for k in ("pivot", "to") if k in self.said[name]]
        return bound(found)


@functools.lru_cache(8)
def bent(file: Path, _: float) -> tuple[bend.Bent, float]:
    """What bends of a part, on its mesh, and its scale. Kept while its file is the same."""
    said = json.loads((file.parent / "split.json").read_text(encoding="utf-8"))
    pieces, k = {p["part"]: p for p in said["pieces"]}, said["scale"]
    joint = lambda n: "to" in pieces[n]

    def holds(n: str) -> str:
        return holds(pieces[n]["parent"]) if joint(n) else n
    return bend.Bent(file.read_bytes(), [smaller(bend.Joint(n, tuple(p["pivot"]), tuple(p["to"]), p["parent"] if joint(p["parent"]) else None), k)
                                         for n, p in pieces.items() if joint(n) and pieces[holds(n)]["file"] == file.name]), k


def drawn(file: Path, pose: dict[str, tuple]) -> tuple[bytes, list]:
    """What bends of a part, as its joints stand, at its own scale; and its box, in the drawing's px."""
    one, k = bent(file, file.stat().st_mtime)
    data, box = one.posed({j: (*m[:4], m[4] * k, m[5] * k) for j, m in pose.items()})
    return data, [v / k for v in box]


def about(pivot, s: dict) -> tuple:
    """How a state of a part or a joint (x, y, rotation, scale) moves it, about its pivot."""
    x, y = pivot
    return motion.times(motion.matrix(x + s["x"], y + s["y"], s["rotation"], s["scale"]), motion.matrix(-x, -y))


def corners(box, m: tuple) -> list[tuple]:
    return [motion.put(m, x, y) for x in box[::2] for y in box[1::2]]


def bound(points: list[tuple]) -> tuple:
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def carried(data: bytes, m: tuple) -> bytes:
    """An SVG with all that it draws moved."""
    if m == IDENT:
        return data
    root = ET.fromstring(data)
    held = ET.Element(f"{{{svg.NS}}}g", {"transform": f"matrix({' '.join(f'{v:.6g}' for v in m)})"})
    for el in list(root):
        root.remove(el)
        held.append(el)
    root.append(held)
    return ET.tostring(root)
