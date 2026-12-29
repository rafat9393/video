"""An act: what an element does by itself, elements/<name>/<act>.jsonl, worked out frame by frame and carried out in AniCraft. It becomes a
sequence of transparent pictures, elements/<name>/<act>/, that a scene shows in the element's place."""
from __future__ import annotations

import functools
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from lib import drawing, library, motion, pictures, rig
from lib.frame import FPS
from lib.geometry import IDENT
from lib.paths import Fail, program

KEYS = {"act": {"loop", "large"}, "move": {"at", "for", "to", "by", "from", "ease"}}
REST = {"x": 0, "y": 0, "rotation": 0, "scale": 1}
FINE = {"x": 1, "y": 1, "rotation": 2, "scale": 3}      # decimals: poses nearer than that are one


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


def posed(job: tuple) -> tuple:
    """Writes what bends of a part in one pose, and answers with its box."""
    file, pose, out = job
    data, box = rig.drawn(file, pose)
    out.write_bytes(data)
    return box


class Act:
    """An act's script, read and checked, before AniCraft."""

    def __init__(self, video: Path, name: str, act: str):
        self.video, self.name, self.act = video, name, act
        self.script, self.dir = library.folder(video, name) / f"{act}.jsonl", library.folder(video, name) / act
        library.image(video, name)
        if not (folder := library.folder(video, name) / "rig").is_dir():
            raise Fail(f"{name} has no joint and no part in its drawing.jsonl, so nothing in it moves by itself")
        if not self.script.is_file():
            raise Fail(f"no {self.script}")
        self.rig, self.seconds, self.loop, self.large, self.bad = rig.Rig(folder), 0.0, False, 1.0, []
        self.tracks = {n: motion.Track(REST) for n in self.rig.said}
        for n, raw in enumerate(self.script.read_text(encoding="utf-8").splitlines(), 1):
            if raw.strip() and not raw.lstrip().startswith("#"):
                try:
                    self.line(json.loads(raw))
                except (ValueError, KeyError, TypeError) as e:
                    self.bad.append((n, f"it lacks {e}" if isinstance(e, KeyError) else str(e)))
        if not self.seconds and not self.bad:
            self.bad.append((1, 'the first line is {"act": <seconds>}'))
        self.frames = round(self.seconds * FPS)
        for name_, t in self.tracks.items() if self.loop else ():
            gone = {k: t.at(k, self.frames) - t.at(k, 0) for k in t.rest}
            if any(abs(v - 360 * round(v / 360) if k == "rotation" else v) > 0.01 for k, v in gone.items()):      # a whole turn is where it began
                self.bad.append((1, f"it loops, and {name_} does not end as it began"))

    def line(self, d: dict) -> None:
        kind = next((k for k in KEYS if k in d), None) if isinstance(d, dict) else None
        if not kind or set(d) - KEYS[kind] - {kind}:
            raise ValueError(f"a line is one of {', '.join(KEYS)}: what moves is a part or a joint of drawing.jsonl" if not kind else
                             f"{kind}: no {', '.join(sorted(set(d) - KEYS[kind] - {kind}))}; it takes {', '.join(sorted(KEYS[kind]))}")
        if kind == "act":
            self.seconds, self.loop, self.large = float(d["act"]), bool(d.get("loop")), float(d.get("large", 1))
            if not 1 <= self.large <= 2:
                raise ValueError('"large" is from 1 to 2')
        elif d["move"] not in self.tracks:
            raise ValueError(f"no part and no joint {d['move']} in its drawing; there are {', '.join(self.tracks)}")
        else:
            self.tracks[d["move"]].move(*motion.moved(d, float, FPS))

    def digest(self) -> str:
        return pictures.digest(self.script) + json.loads((library.folder(self.video, self.name) / "drawn.json").read_text(encoding="utf-8"))["of"]

    @functools.cache
    def own(self, f: int) -> dict[str, tuple]:
        """How each part and each joint has moved on this frame, about its pivot."""
        states = {n: {k: round(v, FINE[k]) for k, v in t.state(f).items()} for n, t in self.tracks.items()}
        return {n: IDENT if s == REST else rig.about(self.rig.said[n]["pivot"], s) for n, s in states.items()}

    # ---------- AniCraft ----------

    def build(self) -> tuple[dict, list]:
        """The act's pictures, cut to what is ever seen in them, and act.json: how they lie on the element."""
        with tempfile.TemporaryDirectory() as tmp:
            poses = self.poses(Path(tmp))
            left, top, right, bottom = self.bounds(poses)
            k = self.large
            with AniCraft() as a:
                a.run("file.new", width=round((right - left) * k), height=round((bottom - top) * k), fps=FPS)
                a.run("timeline.insert_frame", frame=self.frames - 1)
                for x in self.rig.layers:
                    self.put(a, x, poses, (left, top))
                shutil.rmtree(self.dir, ignore_errors=True)
                self.dir.mkdir(parents=True)
                a.run("file.export_png_sequence", dir=str(self.dir), background=False, confirm=True)
        files, seen = sorted(self.dir.glob("frame_*.png")), None
        if len(files) != self.frames:
            raise Fail(f"AniCraft wrote {len(files)} frames of {self.frames}")
        drawing.same(pictures.read(files[0]), self.rig.picture(self.own(0), (left, top, right - left, bottom - top), 0.5), "AniCraft's first frame is not the drawing as it stands in it")
        for f in files:
            with Image.open(f) as im:
                if box := im.convert("RGBA").getchannel("A").getbbox():
                    seen = box if not seen else (min(seen[0], box[0]), min(seen[1], box[1]), max(seen[2], box[2]), max(seen[3], box[3]))
        for f in files:
            with Image.open(f) as im:
                im = im.convert("RGBA").crop(seen)
            im.save(f)
        held = {x.name: x for x in self.rig.layers}
        said = {"of": self.digest(), "drawn": pictures.digest(library.folder(self.video, self.name) / "drawn.json"), "frames": self.frames, "loop": self.loop, "scale": k, "corner": [seen[0] / k + left, seen[1] / k + top],
                "size": [seen[2] - seen[0], seen[3] - seen[1]], "shapes": sum(held[name].shapes for name, _ in poses), "poses": sum(held[name].bends for name, _ in poses)}
        (self.dir / "act.json").write_text(json.dumps(said), encoding="utf-8")
        return said, a.steps

    def key(self, x: rig.Layer, f: int) -> tuple:
        """What a layer shows on this frame: a pose of what bends in it, or all of it as it is, ()."""
        return x.name, tuple(sorted((j, tuple(round(v, 4) for v in m)) for j, m in self.rig.pose(x, self.own(f)).items()))

    def poses(self, folder: Path) -> dict[tuple, tuple]:
        """Every pose that the act takes, once: its file, and its box."""
        out, jobs = {}, {}
        for x in self.rig.layers:
            for f in range(self.frames):
                key = self.key(x, f)
                if not key[1]:
                    out[key] = x.file, x.box
                elif key not in jobs:
                    jobs[key] = x.file, dict(key[1]), folder / f"{len(jobs)}.svg"
        if jobs:
            with ProcessPoolExecutor(min(os.cpu_count() or 1, 4, len(jobs))) as pool:
                out |= {key: (job[2], box) for (key, job), box in zip(jobs.items(), pool.map(posed, jobs.values(), chunksize=4))}
        return out

    def bounds(self, poses: dict) -> tuple:
        """The box around all that the act ever shows, in the element's own pixels."""
        points = [p for x in self.rig.layers for f in range(self.frames) for p in rig.corners(poses[self.key(x, f)][1], self.rig.stands(x.goes, self.own(f)))]
        x0, y0, x1, y1 = rig.bound(points)
        return x0 - 4, y0 - 4, x1 + 4, y1 + 4

    def put(self, a: AniCraft, x: rig.Layer, poses: dict, corner: tuple) -> None:
        """A layer of its own for a piece, with its place and its pose on every frame where either is another."""
        middle, symbols = (self.rig.size[0] / 2, self.rig.size[1] / 2), {}      # AniCraft holds a drawing by the middle of its sheet

        def symbol(f: int) -> int:
            if (key := self.key(x, f)) not in symbols:
                symbols[key] = a.run("file.import_to_library", path=str(poses[key][0]), name=f"{x.name} {len(symbols)}")["symbol"]
            return symbols[key]

        def stands(f: int) -> dict:
            m = motion.times(motion.matrix(-corner[0] * self.large, -corner[1] * self.large, 0, self.large), self.rig.stands(x.goes, self.own(f)))
            size, (px, py) = round(max((m[0] ** 2 + m[1] ** 2) ** 0.5 / (self.rig.scale if x.bends else 1), 0.001), 5), motion.put(m, *middle)
            return {"x": round(px, 3), "y": round(py, 3), "sx": size, "sy": size, "rotation": round(float(np.degrees(np.arctan2(m[1], m[0]))), 4)}
        layer, shown, was = a.run("layer.new", name=x.name)["layer"], symbol(0), stands(0)
        a.run("timeline.goto", frame=0)
        a.run("layer.select", layer=layer)
        a.run("library.place", symbol=shown, x=was["x"], y=was["y"])
        a.run("element.set_transform", **was)
        for f in range(1, self.frames):
            now, next_ = stands(f), symbol(f)
            if (now, next_) == (was, shown):
                continue
            a.run("timeline.goto", frame=f)
            a.run("timeline.insert_keyframe", layer=layer, frame=f)
            a.run("layer.select", layer=layer, select=True)
            if next_ != shown:
                a.run("element.swap_symbol", symbol=next_)
            if now != was:
                a.run("element.set_transform", **now)
            was, shown = now, next_


def made(video: Path, name: str, act: str) -> dict:
    """act.json of an act that is built as it is written now."""
    file = library.folder(video, name) / act / "act.json"
    said = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if not said or said["of"] != Act(video, name, act).digest():
        raise Fail(f"{name}/{act} is not built as it is written now: python3 tools/act.py {video} {name}")
    return said


def due(video: Path, name: str, act: str) -> bool:
    """Whether an act is to be built: it is written otherwise now, or its element is drawn with another number of shapes."""
    try:
        return made(video, name, act)["drawn"] != pictures.digest(library.folder(video, name) / "drawn.json")
    except Fail:
        return True
