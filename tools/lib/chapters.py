"""A chapter on the times of the voice: its scenes, each from its first line to the first of the next, with no gap and no overlap."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field as made
from pathlib import Path

from lib import pictures
from lib.frame import FPS
from lib.paths import Fail
from lib.script import Plan, plan_of, script_of, words

TIME = re.compile(r"(L\d{2}-\d{2})(\.end)?([+-]\d+(?:\.\d+)?)?")      # a line of the voice: L01-02, L01-02.end, L01-02+0.3


def voice_of(video: Path, cid: str) -> dict:
    """The chapter's part of the voice, as voice_check.py wrote it: its file, where in it the chapter starts, how long it is, and when each
    of its lines is said, from the chapter's start."""
    file = video / "voice" / f"{cid}.json"
    if not file.is_file():
        raise Fail(f"no {file}: python3 tools/voice_check.py {video} {cid}")
    said, script = json.loads(file.read_text(encoding="utf-8")), script_of(video)
    if said["said"] != {x: words(script.lines[x].text) for x in script.order(cid)} or said["of"] != files_of(video, *said["files"]):
        raise Fail(f"{file} is of another voice, or of other lines than the script's: python3 tools/voice_check.py {video} {cid}")
    return said


def files_of(video: Path, audio: str, timing: str) -> str:
    """What the voice's two files are, short."""
    return f"{(video / audio).stat().st_size if (video / audio).is_file() else 0} {pictures.digest(video / timing)}"


@dataclass
class Scene:
    """A scene's folder and its time in its chapter."""
    video: Path
    cid: str
    id: str
    lines: list[str]
    first: int      # its first frame in the chapter
    frames: int
    times: dict = made(default_factory=dict)      # when each line of the chapter is said, in seconds from the scene's start

    @property
    def dir(self) -> Path:
        return self.video / "chapters" / self.cid / "scenes" / self.id

    @property
    def script(self) -> Path:
        return self.dir / "scene.jsonl"

    @property
    def movie(self) -> Path:
        return self.dir / "scene.mp4"

    @property
    def length(self) -> float:
        return self.frames / FPS

    def second(self, said) -> float:
        """A time as a script says it: seconds from the scene's start, or a line of the voice."""
        if isinstance(said, (int, float)) and not isinstance(said, bool):
            return float(said)
        m = TIME.fullmatch(str(said))
        if not m or m[1] not in self.times:
            raise ValueError(f"{said!r} is no time: seconds from the scene's start, or a line of this chapter, L01-02, L01-02.end, L01-02+0.3")
        return self.times[m[1]]["end" if m[2] else "start"] + float(m[3] or 0)

    def frame(self, said) -> int:
        return min(max(round(self.second(said) * FPS), 0), self.frames)


def frames_of(video: Path, cid: str) -> int:
    """How many frames a chapter has. Where one file holds the whole voice, chapters meet where its frames do."""
    v = voice_of(video, cid)
    return round((v["from"] + v["length"]) * FPS) - round(v["from"] * FPS)


def scenes(video: Path, cid: str, plan: Plan | None = None) -> list[Scene]:
    plan, voice = plan or plan_of(video, cid), voice_of(video, cid)
    lines, total = voice["lines"], frames_of(video, cid)
    known = [s for s in plan.scenes if s.lines and all(x in lines for x in s.lines)]
    starts = [0, *(round(lines[s.lines[0]]["start"] * FPS) for s in known[1:]), total]
    return [Scene(video, cid, s.id, s.lines, a, b - a, {lid: {k: t[k] - a / FPS for k in ("start", "end")} for lid, t in lines.items()})
            for s, a, b in zip(known, starts, starts[1:])]


def named(video: Path, names: list[str]) -> list[Scene]:
    """The scenes that a command names: a chapter, C01, or scenes, S01-03."""
    out = []
    for name in names:
        cid = f"C{name[1:3]}"
        found = [s for s in scenes(video, cid) if name in (cid, s.id)] if re.fullmatch(r"C\d{2}|S\d{2}-\d{2}", name) else []
        if not found:
            raise Fail(f"{name} is no chapter and no scene of this video")
        out += [s for s in found if s.id not in {x.id for x in out}]
    return out
