#!/usr/bin/env python3
"""The video in FilmCraft, from its scenes, the voice and the executor's script to the checked file (stage 05).

  python3 tools/film.py <video> [--look 12.4,310]       # builds edit/film.fcproj, checks it, and draws the frames at these seconds
  python3 tools/film.py <video> --version 1             # the same, then exports renders/film-v1.mp4 and checks the file

It lays by itself every scene on V1 at its own time, the voice on A1, whole, and from A3 on every sound of edit/sfx, whose name is its scene and its
second in it: S01-02-1.6.wav. Then it runs edit/film.jsonl, the executor's: music on A2, levels, transitions, and any sound that has no such name.
One FilmCraft command a line, as in §2 of the skill (python3 tools/commands.py filmcraft <word>; # starts a comment). "as" names what a line makes
(a list of names for an import of several files), and "@name" is its id in any later line. "@S01-01" is the clip of a scene, "@C01" those of a
chapter, "@scenes" all of them, "@voice" the voice's, "@S01-02-1.6" a sound's and "@sounds" all of theirs; a line whose "clip" is several runs once
for each. A file's path is absolute, or starts from the video's folder.

With --version it FAILs a moment to which a scene's script gives a sound, and no sound of its own that begins, or is loudest, within half a second
of it; and it writes what is published with the video: publish/captions.srt, the lines on the voice's times, and publish/chapters.txt, when each
chapter starts. The exported file is checked by its numbers, and renders/contact.png shows a frame of it every 10 s.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from lib import paths, record

LONGEST = 6 * 3600      # s: an export on a machine with no graphics card
NAMED = re.compile(r"(S\d{2}-\d{2})-(\d+(?:\.\d+)?)")
TICKS = 254016000000      # of FilmCraft, in a second
PRESET = "YouTube 1080p Full HD"
# −14 LUFS under a peak that the AAC encoding after it does not take past −1 dBTP
SETTINGS = {"effects": {"loudness": {"enabled": True, "target_lufs": -14.0, "true_peak_dbtp": -2.0}}}


class Refused(Exception):
    """A step FilmCraft refused."""

    def __init__(self, line: int, command: str, params: dict, message: str):
        super().__init__(message)
        self.line, self.command, self.params, self.message = line, command, params, message


class FilmCraft:
    """One FilmCraft session, its steps, and what their names stand for."""

    def __init__(self):
        from lib.mcp import Session
        self.names, self.items, self.steps = {}, {}, []
        self.session = Session([paths.program("filmcraft"), "mcp"], LONGEST)

    def __enter__(self) -> FilmCraft:
        return self

    def __exit__(self, *_) -> None:
        self.session.close()

    def run(self, command: str, params: dict, line: int = 0):
        from lib.mcp import flagged
        got = self.session.call("command_run", {"id": command, "params": params})
        result = got["value"] if got["value"] is not None else got["text"]
        wrong = [got["text"]] if got["isError"] else [*(map(str, result.get("errors") or []) if isinstance(result, dict) else []), *got["partial"]]
        if wrong:
            raise Refused(line, command, params, "; ".join(wrong))
        self.steps.append((line, command, params))
        if notes := flagged(result):
            print(f"line {line or '-'} {command} ({', '.join(notes)}): {json.dumps(result, ensure_ascii=False)}")
        return result


# ---------- the video's time ----------

@dataclass
class Placed:
    """A scene where it stands in the video."""
    scene: object
    start: int      # its first frame

    id = property(lambda self: self.scene.id)
    frames = property(lambda self: self.scene.frames)


@dataclass
class Voice:
    """A file of the voice, or a part of it, where it stands in the video."""
    file: Path
    start: int
    source: float      # the second of the file that it starts from
    length: float      # what the file has from there
    frames: int = 0


def timeline(video: Path) -> tuple[dict[str, Placed], list[Voice], dict[str, int]]:
    """Every scene at its time, every file of the voice, and the frame at which each chapter starts."""
    from lib import chapters
    from lib.frame import FPS
    from lib.script import script_of
    from lib.media import duration
    scenes, voices, starts, at = {}, [], {}, 0
    for cid in script_of(video).chapters:
        voice, starts[cid], n = chapters.voice_of(video, cid), at, chapters.frames_of(video, cid)
        if not voices or voices[-1].file != video / voice["files"][0]:
            voices.append(Voice(video / voice["files"][0], at, voice["from"], duration(video / voice["files"][0]) - voice["from"]))
        voices[-1].frames += n
        for s in chapters.scenes(video, cid):
            scenes[s.id] = Placed(s, at + s.first)
        at += n
    return scenes, voices, starts


# ---------- before FilmCraft starts ----------

def read(script: Path, video: Path, known: set[str]) -> list[tuple[int, dict]]:
    """The executor's lines, with everything wrong in them found at once."""
    from lib import craft
    if not script.is_file():
        raise paths.Fail(f"no {script}")
    lines, bad = [], []

    def used(v) -> set[str]:
        if isinstance(v, (dict, list)):
            return set().union(*map(used, v.values() if isinstance(v, dict) else v))
        return {v[1:]} if isinstance(v, str) and v.startswith("@") else set()
    for n, raw in enumerate(script.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            d = json.loads(raw)
        except json.JSONDecodeError as e:
            bad.append(f"line {n}: not JSON: {e}")
            continue
        if not isinstance(d, dict) or "id" not in d or set(d) - {"id", "params", "as"} or not isinstance(d.get("params", {}), dict):
            bad.append(f'line {n}: a line is {{"id": "<command>", "params": {{...}}}}, with "as" to name what it makes')
            continue
        params = d.setdefault("params", {})
        if wrong := craft.unfit("filmcraft", d["id"], params):
            bad.append(f"line {n}: {d['id']}: {wrong}")
            record.failed(video, "FilmCraft", d["id"], params, wrong, "film")
        if d["id"] == "file.import":
            params["paths"] = [str(video / Path(p).expanduser()) for p in params.get("paths", [])]
            bad += [f"line {n}: no file {p}" for p in params["paths"] if not Path(p).exists()]
        if missing := used(params) - known:
            bad.append(f"line {n}: nothing before it is named {', '.join(sorted(missing))}")
        known |= set(d["as"]) if isinstance(d.get("as"), list) else {d["as"]} if d.get("as") else set()
        lines.append((n, d))
    if bad:
        raise paths.Fail(f"{len(bad)} lines to correct in {script}; FilmCraft was not started\n" + "\n".join(bad))
    return lines


@dataclass
class Sound:
    """A file of edit/sfx where its name puts it."""
    name: str
    file: Path
    frame: int
    frames: int
    cut: dict                # its length on the sequence, when the video ends before it does
    track: int = 3


def sounds(video: Path, scenes: dict[str, Placed], total: int, script: Path) -> list[Sound]:
    """Every sound by its scene and its second there, each on the first track from A3 that is free then. A file that the script names is
    placed by the script."""
    from lib import media
    from lib.frame import FPS
    found, bad = [], []
    said = script.read_text(encoding="utf-8") if script.is_file() else ""
    for file in sorted((video / "edit" / "sfx").glob("*")):
        if not (m := NAMED.fullmatch(file.stem)) or file.name in said:
            continue
        at, second = scenes.get(m.group(1)), float(m.group(2))
        if not at or second > at.frames / FPS:
            bad.append(f"{file.name}: " + (f"{at.id} is {at.frames / FPS:.2f} s long" if at else f"the video has no {m.group(1)}"))
            continue
        frame, frames = at.start + round(second * FPS), math.ceil(media.duration(file) * FPS)
        found.append(Sound(file.stem, file, frame, frames, {"duration": {"frame": total - frame}} if frame + frames > total else {}))
    if bad:
        raise paths.Fail("sounds with no place in the video\n" + "\n".join(bad))
    free = {}
    for s in sorted(found, key=lambda s: s.frame):
        while free.get(s.track, 0) > s.frame:
            s.track += 1
        free[s.track] = s.frame + s.frames
    return found


def wanted(scenes: dict[str, Placed]) -> list[tuple[str, float, str]]:
    """Every sound that the scenes' scripts ask for: its scene, its second there, and what is heard."""
    from lib.scene import Plan
    return [(at.id, t, said) for at in scenes.values() for t, said in Plan(at.scene).sounds]


def silent(moments: list, scenes: dict[str, Placed], folder: Path) -> list[str]:
    """The moments of the scenes' scripts with no sound of their own: a file that begins within half a second of the moment, or is loudest there."""
    from lib import media
    from lib.frame import FPS
    second = lambda sid, t: scenes[sid].start / FPS + t
    named = [(second(m[1], float(m[2])), f) for f in sorted(folder.glob("*")) if (m := NAMED.fullmatch(f.stem)) and m[1] in scenes]
    points, taken = [(at, at + media.loudest(f)) for at, f in named], {}

    def own(i: int, tried: set) -> bool:      # a file that another moment took is freed when that one has another
        for k in range(len(points)):
            if k not in tried and any(round(abs(p - second(*moments[i][:2])), 3) <= 0.5 for p in points[k]):
                tried.add(k)
                if k not in taken or own(taken[k], tried):
                    taken[k] = i
                    return True
        return False
    return [f"{sid}-{t:g}: {said}" for i, (sid, t, said) in enumerate(moments) if not own(i, set())]


# ---------- the sequence ----------

def lay(fc: FilmCraft, video: Path, scenes: dict[str, Placed], voices: list[Voice], heard: list[Sound]) -> None:
    """What the voice settles: the sequence, the scenes, the voice and the sounds."""
    from lib.frame import FPS, H, W
    place = lambda item, track, frame, **more: fc.run("timeline.place", {"item": item, "track": track, "frame": frame, **more})["clips"][0]
    fc.run("file.newSequence", {"name": video.name, "width": W, "height": H, "fps": FPS, "audio": max([4, *(s.track for s in heard)])})
    items = fc.run("file.import", {"paths": [str(s.scene.movie) for s in scenes.values()]})["items"]
    fc.items = dict(zip(items, scenes))
    for item, (sid, s) in zip(items, scenes.items()):
        fc.names[sid] = place(item, "V1", s.start, duration={"frame": s.frames})
    fc.names["scenes"] = [fc.names[sid] for sid in scenes]
    for sid in scenes:
        fc.names.setdefault(f"C{sid[1:3]}", []).append(fc.names[sid])
    items = fc.run("file.import", {"paths": [str(v.file) for v in voices]})["items"]
    fc.names["voice"] = [place(item, "A1", v.start, **({"sourceIn": {"seconds": v.source}} if v.source else {}), **({"duration": {"frame": v.frames}} if v.length * FPS >= v.frames else {})) for item, v in zip(items, voices)]
    items = fc.run("file.import", {"paths": [str(s.file) for s in heard]})["items"] if heard else []
    for s, item in zip(heard, items):
        fc.names[s.name] = place(item, f"A{s.track}", s.frame, **s.cut)
    fc.names["sounds"] = [fc.names[s.name] for s in heard]


def perform(fc: FilmCraft, lines: list[tuple[int, dict]]) -> None:
    """The executor's lines, each name as the id FilmCraft gave."""
    def ids(v):
        if isinstance(v, dict):
            return {k: ids(x) for k, x in v.items()}
        if isinstance(v, list):
            return [y for x in map(ids, v) for y in (x if isinstance(x, list) else [x])]
        return fc.names[v[1:]] if isinstance(v, str) and v.startswith("@") else v
    for n, d in lines:
        params, made = ids(d["params"]), []
        for clip in params["clip"] if isinstance(params.get("clip"), list) else [None]:
            got = fc.run(d["id"], params if clip is None else {**params, "clip": clip}, n)
            found = next((got[k] for k in ("clips", "items", "transition", "id") if got.get(k) not in (None, [])), None) if isinstance(got, dict) else None
            made += found if isinstance(found, list) else [found]
        if name := d.get("as"):
            if None in made:
                raise Refused(n, d["id"], params, f'it answers with no id that "{name}" could name: {json.dumps(got, ensure_ascii=False)}')
            fc.names.update(zip(name, made) if isinstance(name, list) else {name: made[0] if len(made) == 1 else made}.items())


def standing(fc: FilmCraft, scenes: dict[str, Placed], voices: list[Voice], total: int) -> list[str]:
    """What in the finished sequence is not where the voice puts it."""
    from lib.frame import FPS
    q, bad = fc.session.call("sequence_inspect", {})["value"], []
    clips = sorted((c for t in q["video"] for c in t["items"] if c["item"] in fc.items), key=lambda c: c["startFrame"])
    at, want = [(fc.items[c["item"]], c["startFrame"], c["durationFrames"]) for c in clips], [(s.id, s.start, s.frames) for s in scenes.values()]
    if [a[0] for a in at] != [w[0] for w in want]:
        bad.append(f"the scenes stand in the order {', '.join(a[0] for a in at)}; the voice's is {', '.join(scenes)}")
    else:
        bad += [f"{sid} starts at frame {b} and lasts {n}; the voice gives {b0} and {n0}" for (sid, b, n), (_, b0, n0) in zip(at, want) if (b, n) != (b0, n0)]
    there = {c["clip"]: c for t in q["audio"] for c in t["items"]}
    for clip, v in zip(fc.names["voice"], voices):
        c = there.get(clip)
        if not c:
            bad.append(f"{v.file.name} is not on the sequence")
        elif c["startFrame"] != v.start or abs(c["sourceIn"] / TICKS - v.source) > 1 / FPS or c["speed"] != 1 or c["durationFrames"] < min(v.frames, int(v.length * FPS)) - 1:
            bad.append(f"{v.file.name} starts at frame {c['startFrame']} and lasts {c['durationFrames']}, at speed {c['speed']}: it stands from frame {v.start}, as it was recorded")
    if q["durationFrames"] != total:
        late = [c["name"] for t in q["video"] + q["audio"] for c in t["items"] if c["endFrame"] > total]
        bad.append(f"the video is {q['durationFrames']} frames long, its scenes {total}" + (f": {', '.join(late)} run past the last scene" if late else ""))
    return bad


# ---------- what is published with it ----------

def clock(t: float, comma: bool) -> str:
    ms = round(t * 1000)
    h, m, s = ms // 3600000, ms // 60000 % 60, ms // 1000 % 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms % 1000:03d}" if comma else (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}")


def published(video: Path, starts: dict[str, int]) -> None:
    from lib import chapters
    from lib.frame import FPS
    from lib.script import script_of
    script, cues = script_of(video), []
    for cid, frame in starts.items():
        for lid, t in chapters.voice_of(video, cid)["lines"].items():
            cues.append(f"{len(cues) + 1}\n{clock(frame / FPS + t['start'], True)} --> {clock(frame / FPS + t['end'], True)}\n{script.lines[lid].text}\n")
    out = video / "publish"
    out.mkdir(exist_ok=True)
    (out / "captions.srt").write_text("\n".join(cues), encoding="utf-8")
    (out / "chapters.txt").write_text("".join(f"{clock(frame / FPS, False)} {script.chapters[cid]}\n" for cid, frame in starts.items()), encoding="utf-8")
    print(f"for {out}: captions.srt, and chapters.txt for the description")


def made_of(video: Path) -> str:
    """What the exported video is made of, short."""
    from lib import pictures
    scenes = sorted((video / "chapters").glob("C*/scenes/S*/scene.json"))
    return pictures.digest(video / "edit" / "film.jsonl", *scenes, *sorted((video / "voice").glob("C*.json")), *(f for d in ("music", "sfx") for f in sorted((video / "edit" / d).glob("*"))))


def make(video: Path, version: int | None, looks: list[float]) -> int:
    from lib import craft, media, sheets
    from lib.frame import FPS, H
    from scene import rendered
    edit, script = video / "edit", video / "edit" / "film.jsonl"
    scenes, voices, starts = timeline(video)
    if why := [s for s in scenes.values() if rendered(s.scene)]:
        raise paths.Fail("scenes with no movie of them as they are now, all of a chapter in one command each\n" + "\n".join(
            f"{', '.join(s.id for s in why if s.scene.cid == cid)}: scene.py render {video} {cid}" for cid in dict.fromkeys(s.scene.cid for s in why)))
    total = sum(s.frames for s in scenes.values())
    heard = sounds(video, scenes, total, script)
    lines = read(script, video, {*scenes, *starts, "scenes", "voice", "sounds", *(s.name for s in heard)})
    if version and (none := silent(wanted(scenes), scenes, edit / "sfx")):
        raise paths.Fail(f"moments to which a scene's script gives a sound, with none of their own in {edit / 'sfx'}\n" + "\n".join(none))
    out, seen, of = video / "renders" / f"film-v{version}.mp4" if version else None, [], made_of(video)
    with FilmCraft() as fc:
        try:
            lay(fc, video, scenes, voices, heard)
            perform(fc, lines)
            fc.run("file.saveAs", {"path": str(edit / "film.fcproj")})
            for t in looks:
                got = fc.session.call("render_frame", {"seconds": t, "max_side": H}, edit / "looks", f"at-{t:g}")
                seen += got["images"]
                if not got["images"]:
                    print(f"{t:g} s: {got['text']}")
            if bad := standing(fc, scenes, voices, total):
                raise paths.Fail("the sequence is not the video yet; nothing was exported\n" + "\n".join(bad))
            print(f"built: {len(starts)} chapters, {len(scenes)} scenes, the voice, {len(heard)} sounds, {len(lines)} lines of {script.name}", flush=True)
            if out:
                out.parent.mkdir(parents=True, exist_ok=True)
                got = fc.run("file.exportMedia", {"path": str(out), "preset": PRESET, "range": "entire", "wait": True, "settings": SETTINGS})
                if not out.is_file():
                    raise paths.Fail(f"FilmCraft wrote no {out}: {json.dumps(got, ensure_ascii=False)}")
        except Refused as e:
            record.failed(video, "FilmCraft", e.command, e.params, e.message, "film")
            raise paths.Fail(f"{f'line {e.line} of {script.name}: ' if e.line else ''}{e.command} {json.dumps(e.params, ensure_ascii=False)}\n    {e.message}\n"
                             f"    takes {craft.catalogue('filmcraft').get(e.command)}") from e
    record.passed(video, "FilmCraft", "film", [(c, p) for n, c, p in sorted(fc.steps, key=lambda s: not s[0])])      # the script's own first
    fails = []
    if out:
        fails = media.unlike(out, total / FPS)
        tiles = [sheets.Tile(im, clock(t, False)) for t, im in media.stills(out, [t + 5 for t in range(0, int(total / FPS) - 5, 10)], 320)]
        seen.append(sheets.saved(sheets.grid(tiles, 8), out.parent / "contact.png"))
        published(video, starts)
        print("\n".join(f"FAIL {f}" for f in fails) or f"{out} is as a finished video is")
        (out.parent / "film.json").write_text(json.dumps({"file": out.name, "of": of, "passed": not fails}), encoding="utf-8")
    if seen:
        sheets.together("the video", seen, "الفيديو كله: هل هو عمل واحد من أوله إلى آخره، بلا إطار فارغ ولا مشهد يشبه جاره؟")
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--version", type=int, help="export the video as renders/film-v<version>.mp4, and check the file")
    ap.add_argument("--look", default="", help="frames to see, in seconds of the video: 12.4,310")
    a = ap.parse_args()
    try:
        looks = [float(x) for x in paths.listed(a.look)]
    except ValueError:
        raise paths.Fail("--look takes seconds of the video: 12.4,310") from None
    video = paths.video(a.video)
    return record.timed(video, "film.py" + (f" --version {a.version}" if a.version else ""), make, video, a.version, looks)


if __name__ == "__main__":
    paths.main(run)
