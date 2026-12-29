"""The Craft programs' own commands: what each takes, and a script of steps run in VectorCraft."""
from __future__ import annotations

import functools
import json
import re
import subprocess
from pathlib import Path

from lib.mcp import parsed
from lib.paths import Fail, program

# what commands take without their description naming it each time: AniCraft's yes, and FilmCraft's ways to give a time and its clips
COMMON = {"confirm", "time", "frame", "seconds", "timecode", "clip", "clips"}
NAMES = {"vectorcraft": "VectorCraft", "anicraft": "AniCraft", "effectcraft": "EffectCraft", "filmcraft": "FilmCraft"}


@functools.cache
def catalogue(name: str) -> dict[str, str]:
    """Every command of a program with its parameters, as its own `commands` prints them."""
    said = subprocess.run([program(name), "commands", *(["--json"] if name in ("filmcraft", "effectcraft") else [])], capture_output=True, text=True, encoding="utf-8")
    listed = parsed(said.stdout)
    rows = listed if isinstance(listed, list) else next((v for v in (listed or {}).values() if isinstance(v, list)), [])
    if not rows:
        raise Fail(f"{NAMES[name]} did not list its commands: {said.stderr.strip() or 'no message'}")
    text = lambda p: p if isinstance(p, str) else json.dumps(p, ensure_ascii=False)
    return {c["id"]: text(c.get("params") or "") for c in rows}


def _split(text: str, at: str) -> list[str]:
    """The text split at a character that stands outside brackets and quotes."""
    out, depth, quote, last = [], 0, "", 0
    for i, c in enumerate(text):
        if quote:
            quote = "" if c == quote else quote
        elif c in "\"`":
            quote = c
        elif c in "{[(":
            depth += 1
        elif c in "}])":
            depth -= 1
        elif c == at and not depth:
            out.append(text[last:i])
            last = i + 1
    return [*out, text[last:]]


def takes(listed: dict[str, str], command: str, deep: int = 0) -> set[str] | None:
    """The parameters of a VectorCraft command, read from its description as VectorCraft itself reads the ones it checks
    (crates/engine/src/cmd/params.rs): {name?|title?: ..., width?: pt, ...as another.command}. None: any."""
    text, keys = listed[command].strip(), set()
    if not text.startswith("{") or deep > 4:
        return None
    while text.startswith("{"):
        whole = _split(text.replace("}", "}\0"), "\0")[0].replace("\0", "")      # its first object, to the brace that closes it
        text = re.sub(r"^\s*(or |\| ?)(?=\{)", "", text[len(whole):])
        for entry in filter(None, map(str.strip, _split(whole[1:-1], ","))):
            if entry.startswith("…"):      # the parameters of the commands it names
                named = [w for w in (x.strip(".,;:()`'") for x in re.findall(r"\b(?:as|of) (\S+)", entry)) if w in listed]
                more = [takes(listed, w, deep + 1) for w in named]
                if not more or None in more:
                    return None
                keys.update(*more)
                continue
            noted = False      # a?|b?: note names two, and in a?: x|y the y is a value
            for one in _split(entry, "|"):
                m = re.match(r"\s*([A-Za-z_]\w*)\s*(\??)\s*(.?)", one)
                if m and (not noted or m.group(2) or m.group(3) == ":"):
                    keys.add(m.group(1))
                noted = noted or bool(re.search("[:=(]", one))
    return keys


def mentioned(listed: dict[str, str], command: str, deep: int = 0) -> set[str]:
    """Every word in the description of an AniCraft or a FilmCraft command, and of the commands it refers to. Their descriptions
    follow no one form, so what is in none of these words is no parameter, and nothing more can be said."""
    text = listed.get(command, "")
    more = [mentioned(listed, c.rstrip("."), deep + 1) for c in re.findall(r"\b[a-z]\w*(?:\.\w+)+", text) if deep < 3 and c.rstrip(".") in listed]
    return {*COMMON, *re.findall(r"[A-Za-z_]\w*", text)}.union(*more)


def unfit(name: str, command: str, params: dict) -> str:
    """Why a program would not carry out a step as it is written, or nothing. VectorCraft, AniCraft and FilmCraft ignore a parameter they
    do not know and say nothing; EffectCraft refuses it by itself."""
    listed = catalogue(name)
    if command not in listed:
        return f"{NAMES[name]} has no such command"
    if name == "effectcraft":
        return ""
    known = takes(listed, command) if name == "vectorcraft" else mentioned(listed, command)
    if known is None or not set(params) - known:
        return ""
    return f"it takes no {', '.join(sorted(set(params) - known))}, only " + (", ".join(sorted(known)) or "nothing" if name == "vectorcraft" else listed[command])


def made(command: str) -> str:
    """Where a step's answer holds the id of what it made: most answer {"id"}, some a list, {"ids"}."""
    answers_list = command == "edit.duplicate" or re.search(r"→ \{ids\b", catalogue("vectorcraft").get(command, ""))
    return "ids.0" if answers_list else "id"


class Refused(Exception):
    """A step that a program refused."""

    def __init__(self, number: int, message: str):
        super().__init__(message)
        self.number, self.message = number, message


def draw(steps: list[dict], exports: list[Path], wide: int, begun: Path | None = None) -> None:
    """Runs steps in VectorCraft, on a drawing that it opens or from nothing, and saves what they make: its document, its SVG, and its picture, on
    nothing, this many px wide."""
    given = exports[0].with_name(exports[0].stem + "-steps.jsonl")
    given.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in steps), encoding="utf-8")
    ran = vectorcraft(*(["--in", begun] if begun else []), *(["--commands", given] if steps else []), *(x for f in exports for x in ("--export", f)), "--width", wide, "--background", "transparent")
    given.unlink()
    if ran.returncode:
        message = ran.stderr.strip()
        at = re.search(r"step (\d+)", message)
        raise Refused(int(at.group(1)) if at else -1, message)


def picture(document: Path, out: Path, wide: int) -> None:
    """A drawing's picture at another size."""
    ran = vectorcraft("--in", document, "--export", out, "--width", wide, "--background", "transparent")
    if ran.returncode:
        raise Fail(f"VectorCraft drew no {out.name}: {ran.stderr.strip()}")


def vectorcraft(*given) -> subprocess.CompletedProcess:
    return subprocess.run([program("vectorcraft"), "run", *map(str, given)], capture_output=True, text=True, encoding="utf-8", errors="replace")
