"""A scene's plan carried out in EffectCraft: a composition of layers in depth under one camera."""
from __future__ import annotations

from pathlib import Path

from lib import motion
from lib.effectcraft import EffectCraft, Refused, worth
from lib.frame import FPS, H, W, ZOOM
from lib.scene import Item, Laid, Plan, lay

# how far the straight line between two keys may pass from what lies between them
NEAR = {"position": 0.04, "scale": 0.01, "rotation": 0.004, "rotationX": 0.004, "rotationY": 0.004, "opacity": 0.1, "end": 0.02}


class Builder:
    """Each thing of the scene stands on an empty layer of its own, its rig, which has all its motion and carries what is in it. A step that is
    refused ends its thing alone, so that one build shows every fault."""

    def __init__(self, plan: Plan, fx: EffectCraft, out: Path):
        self.p, self.fx, self.out = plan, fx, out
        self.frames, self.comp, self.camera, self.adjust = plan.scene.frames, 0, 0, 0
        self.rigs: dict[str, int] = {}
        self.layers: dict[str, list[int]] = {}      # the pictures of each thing
        self.sizes: dict[int, tuple] = {}
        self.refused: list[tuple[int, Refused | ValueError]] = []
        self.named: dict[str, int] = {}      # the lights, and what the script's own commands made
        self.trims: dict[str, str] = {}
        self.laid: dict[str, Laid] = {}

    def build(self) -> None:
        p, fx = self.p, self.fx
        for item in p.items.values():
            if item.kind == "picture":
                self.guard(item.n, self.lay, item)
        self.comp = fx.run("comp.new", name=p.scene.id, width=W, height=H, frameRate=FPS, duration=self.frames / FPS, background="#000000")["comp"]
        for item in p.items.values():
            if item.kind != "picture" or item.name in self.laid:
                self.guard(item.n, self.put, item)
        for name, d in p.lights.items():
            self.guard(d["n"], self.light, name, d)
        self.guard(0, self.film)
        for e in p.effects:
            self.guard(e["n"], self.style if e["kind"] == "style" else self.effect, e)
        for item in p.items.values():
            if item.name in self.rigs:
                self.guard(item.n, self.animate, item)
        for n, d in p.commands:
            self.guard(n, self.command, d)

    def guard(self, line: int, step, *args) -> None:
        try:
            step(*args)
        except (Refused, ValueError) as e:
            self.refused.append((line, e))

    # ---------- what moves inside an element ----------

    def lay(self, item: Item) -> None:
        """An element's pictures; and what has parts or pins in a composition of its own, which the scene then takes as one picture. EffectCraft
        works in the composition that was made last, so these come before the scene's."""
        laid = lay(self.p, item, self.out)
        for i, shown in enumerate(laid.shown):
            if isinstance(shown, tuple):
                laid.shown[i] = self.rig(f"{item.name}-{i}", laid, *shown)
        self.laid[item.name] = laid

    def rig(self, name: str, laid: Laid, pieces: list, lies: tuple) -> int:
        """The composition of an element's parts. Each stands on a joint, an empty layer at its pivot that turns, and that carries what is on it."""
        fx, (wide, high), (x, y, k) = self.fx, laid.size, lies
        comp = fx.run("comp.new", name=name, width=wide, height=high, frameRate=FPS, duration=self.frames / FPS)["comp"]
        root, joints = self.joint(name), {}
        left, side = (x - laid.box[0]) * laid.scale, -1 if laid.flip else 1
        self.set(root, transform__position=[wide - left if laid.flip else left, (y - laid.box[1]) * laid.scale], transform__scale=[100 * side * k * laid.scale, 100 * k * laid.scale])

        def jointed(p) -> int:
            if p.name not in joints:
                joints[p.name] = layer = self.joint(p.name, jointed(p.on) if p.on else root)
                (px, py), (ox, oy), t = p.pivot, p.on.pivot if p.on else (0, 0), p.track
                self.keys(layer, "transform/position", lambda f: (px - ox + t.at("x", f), py - oy + t.at("y", f)))
                self.keys(layer, "transform/rotation", lambda f: (t.at("rotation", f),))
                self.keys(layer, "transform/scale", lambda f: (100 * t.at("scale", f),) * 2)
            return joints[p.name]
        for piece in pieces:
            p, got = piece.part, fx.run("file.import", paths=[str(piece.file)])
            layer = fx.run("layer.addItem", item=got["items"][0], time=0)["layer"]
            self.stands(layer, 0, self.frames, jointed(p), False)
            self.set(layer, transform__anchor=[0, 0], transform__position=[p.corner[0] - p.pivot[0], p.corner[1] - p.pivot[1]], transform__scale=[100 / piece.scale] * 2)
            self.pins(layer, piece)
        return comp

    def joint(self, name: str, parent: int | None = None) -> int:
        layer = self.fx.run("layer.newNull", name=name)["layer"]
        self.stands(layer, 0, self.frames, parent, False)
        self.set(layer, transform__anchor=[0, 0])
        return layer

    def pins(self, layer: int, piece) -> None:
        """The pins of a part's picture, all of them at rest before the first moves. One that turns or grows is Advanced to EffectCraft."""
        p, k, at = piece.part, piece.scale, {}
        for name, (x, y, t) in p.pins.items():
            kind = "advanced" if t.moves["rotation"] or t.moves["scale"] else "position"
            got = self.fx.run("puppet.addPin", layer=layer, kind=kind, position=[(x - p.corner[0]) * k, (y - p.corner[1]) * k], time=0, expansion=piece.reach)
            if not got.get("pin"):
                raise ValueError(f"EffectCraft put no pin at {name}")
            at[name] = f"effects/@{got['effect']}/@{got['mesh']}/deform/@{got['pin']}"
        for name, (x, y, t) in p.pins.items():
            self.keys(layer, f"{at[name]}/position", lambda f: ((x - p.corner[0] + t.at("x", f)) * k, (y - p.corner[1] + t.at("y", f)) * k))
            if t.moves["rotation"]:
                self.keys(layer, f"{at[name]}/rotation", lambda f: (t.at("rotation", f),))
            if t.moves["scale"]:
                self.keys(layer, f"{at[name]}/scale", lambda f: (100 * t.at("scale", f),))

    # ---------- layers ----------

    def set(self, layer: int, **values) -> None:
        self.fx.batch([("prop.set", {"layer": layer, "path": path.replace("__", "/"), "value": v}) for path, v in values.items()])

    def stands(self, layer: int, start: int, end: int, parent: int | None = None, depth: bool = True) -> int:
        """A layer that was just made: on top of those before it, in depth, from its first frame to its last."""
        self.fx.batch([("layer.arrange", {"layers": [layer], "to": "front"}), *([("layer.setSwitch", {"layers": [layer], "switch": "threeD", "value": True})] if depth else []),
                       ("layer.timing", {"layers": [layer], "in": start / FPS, "out": end / FPS}),
                       *([("layer.setParent", {"layers": [layer], "parent": parent, "compensate": False})] if parent else [])])
        return layer

    def put(self, item: Item) -> None:
        if item.parent and item.parent.name not in self.rigs:
            raise ValueError(f"{item.parent.name}, which it is in, does not stand")
        rig = self.fx.run("layer.newNull", name=f"{item.name} rig")["layer"]
        self.stands(rig, 0, self.frames, self.rigs[item.parent.name] if item.parent else None)
        self.set(rig, transform__anchor=[0, 0, 0])
        self.rigs[item.name], self.layers[item.name] = rig, []
        getattr(self, f"put_{item.kind}")(item, rig)
        if mode := item.said.get("blend"):
            self.fx.run("layer.setBlendMode", layers=self.layers[item.name], mode=mode)

    def flat(self, item: Item, rig: int, layer: int, size: tuple, middle: tuple, k: float, start: int, end: int) -> None:
        """A picture on its rig. middle: the point of the picture that stands on it; k: px of the frame for one of the picture's."""
        self.stands(layer, start, end, rig)
        self.set(layer, transform__anchor=[*middle, 0], transform__position=[0, 0, 0], transform__scale=[100 * k] * 3)
        self.layers[item.name].append(layer)
        self.sizes[layer] = size

    def put_picture(self, item: Item, rig: int) -> None:
        laid = self.laid[item.name]
        (wide, high), (ax, ay), k = laid.size, item.middle, item.own / laid.scale
        middle = ((ax - laid.box[0]) * laid.scale, (ay - laid.box[1]) * laid.scale)
        if laid.flip:
            middle = (wide - middle[0], middle[1])
        for i, (s, shown) in enumerate(zip(item.shows, laid.shown)):
            start, end = max(s.start, item.start), min(item.shows[i + 1].start if i + 1 < len(item.shows) else item.end, item.end)
            if end > start:
                rigged = isinstance(shown, int)      # its composition goes by the time of the scene
                source = shown if rigged else self.fx.run("file.import", paths=[str(shown)])["items"][0]
                self.flat(item, rig, self.fx.run("layer.addItem", item=source, time=0 if rigged else start / FPS)["layer"], (wide, high), middle, k, start, end)

    def put_text(self, item: Item, rig: int) -> None:
        scale = max(self.p.largest(item), 0.5)
        im = self.p.card(item, scale)
        im.save(file := self.out / f"{item.name}.png")
        got = self.fx.run("file.import", paths=[str(file)])
        layer = self.fx.run("layer.addItem", item=got["items"][0], time=item.start / FPS)["layer"]
        ax, ay = item.said.get("anchor") or (0.5, 0.5)
        self.flat(item, rig, layer, im.size, (ax * im.width, ay * im.height), item.own / scale, item.start, item.end)
        if self.p.lights:
            self.set(layer, materialOptions__acceptsLights=False)      # it is read at any light

    def put_solid(self, item: Item, rig: int) -> None:
        w, h = item.wide
        layer = self.fx.run("layer.newSolid", name=item.name, color=item.said.get("color", "#000000"), width=round(w), height=round(h))["layer"]
        self.flat(item, rig, layer, (w, h), (w / 2, h / 2), item.own, item.start, item.end)

    def put_line(self, item: Item, rig: int) -> None:
        k, scale = (item.parent.own if item.parent else 1), max(self.p.largest(item), 0.5)
        ax, ay = item.said["x"], item.said["y"]
        points = [[(v - (ay if i % 2 else ax)) * k * scale for i, v in enumerate(pt)] for pt in item.said["points"]]
        off = lambda pt, i: [pt[i] - pt[0], pt[i + 1] - pt[1]] if len(pt) == 6 else [0, 0]
        got = self.fx.run("shape.newPath", vertices=[pt[:2] for pt in points], inTangents=[off(pt, 2) for pt in points], outTangents=[off(pt, 4) for pt in points], closed=bool(item.said.get("closed")),
                          space="layer", fill=item.said.get("fill", False), stroke=item.said.get("color", "#FFFFFF"), strokeWidth=item.said.get("width", 6) * scale, name=item.name)
        self.flat(item, rig, got["layer"], (W, H), (0, 0), 1 / scale, item.start, item.end)
        self.trims[item.name] = self.fx.run("layer.addShapeItem", layer=got["layer"], kind="trim")["path"]

    def light(self, name: str, d: dict) -> None:
        kind = d.get("kind", "Point")
        aim = {"poi": self.place(*d["aim"])} if "aim" in d else {}
        layer = self.fx.run("layer.newLight", kind=kind, name=name, color=d.get("color", "#FFFFFF"), **(d.get("values") or {}), **aim)["layer"]
        self.named[name], track = layer, self.p.names[name]
        self.keys(layer, "lightOptions/intensity", lambda f: (track.at("intensity", f),))
        if kind != "Ambient":
            self.keys(layer, "transform/position", lambda f: self.place(*(track.at(k, f) for k in ("x", "y", "depth"))))

    @staticmethod
    def place(x: float, y: float, depth: float) -> list[float]:
        """A point of the frame, so far behind it, as a place in the scene."""
        k = (ZOOM + depth) / ZOOM
        return [W / 2 + (x - W / 2) * k, H / 2 + (y - H / 2) * k, depth]

    def film(self) -> None:
        c, fx = self.p.camera, self.fx
        self.camera = fx.run("layer.newCamera", name="camera", type="oneNode", zoom=ZOOM, position=[W / 2, H / 2, -ZOOM])["layer"]
        fx.run("layer.arrange", layers=[self.camera], to="front")
        away = lambda f: ZOOM / c.at("zoom", f)
        self.keys(self.camera, "transform/position", lambda f: (c.at("x", f), c.at("y", f), -away(f)))
        for k, path in (("roll", "rotation"), ("tilt", "rotationX"), ("turn", "rotationY")):
            self.keys(self.camera, f"transform/{path}", lambda f, k=k: (c.at(k, f),))
        if c.rest["aperture"] or c.moves["aperture"]:
            self.set(self.camera, cameraOptions__dof=True)
            self.keys(self.camera, "cameraOptions/aperture", lambda f: (c.at("aperture", f),))
            self.keys(self.camera, "cameraOptions/focusDistance", lambda f: (away(f) + c.at("focus", f),))

    # ---------- what is on them ----------

    def values(self, e: dict, layer: int, root: str, known: dict) -> None:
        """An effect's values on one layer, and its moves."""
        size, track = self.sizes.get(layer, (W, H)), self.p.names[e["name"]]
        if strange := [k for k in (*e["values"], *track.rest) if k not in known]:
            raise ValueError(f"{e['what']} has no {', '.join(dict.fromkeys(strange))}; it has {', '.join(known)}")
        self.fx.batch([("prop.set", {"layer": layer, "path": f"{root}/{k}", "value": worth(v, known[k], size)}) for k, v in e["values"].items()])
        for k in track.rest:
            if track.moves[k]:
                self.keys(layer, f"{root}/{k}", lambda f, k=k: (track.at(k, f),), 0.01)

    def on(self, e: dict) -> list[int]:
        out = []
        for name in e["on"]:
            if name == "scene":
                if not self.adjust:
                    self.adjust = self.stands(self.fx.run("layer.newAdjustment", name="scene")["layer"], 0, self.frames, depth=False)
                out.append(self.adjust)
            else:
                out += self.layers.get(name, [])
        return out

    def effect(self, e: dict) -> None:
        what = self.fx.effect(e["what"])
        for layer in self.on(e):
            path = self.fx.run("effect.apply", effect=what["id"], layers=[layer])["paths"][0]
            self.values(e, layer, path, {p["id"]: p for p in what["params"]})

    def style(self, e: dict) -> None:
        for layer in self.on(e):
            self.fx.run("layer.style.add", style=e["what"], layers=[layer])
            self.values(e, layer, f"layerStyles/{e['what']}", self.fx.values(layer, f"layerStyles/{e['what']}"))

    def animate(self, item: Item) -> None:
        t, rig, far = item.track, self.rigs[item.name], item.far
        if item.parent:
            (ax, ay), k = item.parent.middle, item.parent.own
            at = lambda f: ((t.at("x", f) - ax) * k, (t.at("y", f) - ay) * k, t.at("depth", f) / far)
            size = lambda f: 100 * t.at("scale", f)
        else:
            at = lambda f: (W / 2 + (t.at("x", f) - W / 2) * far, H / 2 + (t.at("y", f) - H / 2) * far, t.at("depth", f))
            size = lambda f: 100 * t.at("scale", f) * far
        self.keys(rig, "transform/position", at)
        self.keys(rig, "transform/scale", lambda f: (size(f),) * 3)
        for k, path in (("rotation", "rotation"), ("tilt", "rotationX"), ("turn", "rotationY")):
            self.keys(rig, f"transform/{path}", lambda f, k=k: (t.at(k, f),))
        for layer in self.layers[item.name]:
            self.keys(layer, "transform/opacity", lambda f: (100 * item.clear(f),))
        if item.kind == "line":
            self.keys(self.layers[item.name][0], f"{self.trims[item.name]}/end", lambda f: (100 * t.at("draw", f),))

    def keys(self, layer: int, path: str, value, near: float = 0) -> None:
        """A property as it goes: its value on every frame, in as few straight lines as say it."""
        said = motion.few([(f, tuple(round(v, 5) for v in value(f))) for f in range(self.frames + 1)], near or NEAR.get(path.rpartition("/")[2], 0.01))
        plain = lambda v: list(v) if len(v) > 1 else v[0]
        if len(said) == 1:
            self.fx.batch([("prop.set", {"layer": layer, "path": path, "value": plain(said[0][1])})])
            return
        steps = [("prop.addKey", {"layer": layer, "path": path, "time": f / FPS, "timeBase": "comp", "value": plain(v)}) for f, v in said]
        # a place goes round its keys in a curve unless it is told not to
        self.fx.batch([*steps, ("keys.interpolation", {"interpolation": "linear", **({"spatial": "linear"} if path.endswith("/position") else {}), "timeBase": "comp",
                                                       "keys": [{"layer": layer, "prop": path, "index": i} for i in range(len(said))]})])

    def command(self, d: dict) -> None:
        got = self.fx.run(d["cmd"], **self.ids(d.get("params") or {}))
        if d.get("as") and isinstance(got, dict) and "layer" in got:
            self.named[d["as"]] = got["layer"]

    def ids(self, v, inside: bool = False):
        """Parameters with every "@name" as the layer that it stands for: in a list, all the pictures of a thing; "@name rig", what carries it."""
        if isinstance(v, dict):
            return {k: self.ids(x) for k, x in v.items()}
        if isinstance(v, list):
            return [y for x in v for y in (self.ids(x, True) if isinstance(x, str) and x.startswith("@") else [self.ids(x)])]
        if not isinstance(v, str) or not v.startswith("@"):
            return v
        name = v[1:]
        found = ([self.camera] if name == "camera" else [self.adjust] if name == "scene" and self.adjust else [self.rigs[name[:-4]]] if name.endswith(" rig") and name[:-4] in self.rigs else
                 self.layers.get(name) or ([self.named[name]] if name in self.named else []))
        if not found or not inside and len(found) > 1:
            raise ValueError(f"{v} is " + (f"{len(found)} layers: in a list" if found else "nothing in the scene"))
        return found if inside else found[0]
