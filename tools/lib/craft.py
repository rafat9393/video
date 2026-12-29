"""The Craft programs: what each of their commands takes, and a session with one of them."""
from __future__ import annotations

import functools
import json
import re
import subprocess
from pathlib import Path

from lib.mcp import Session, parsed
from lib.paths import Fail, program

# what FilmCraft's commands take without their description naming it each time: a time, and clips
COMMON = {"time", "frame", "seconds", "timecode", "clip", "clips"}
NAMES = {"photocraft": "PhotoCraft", "effectcraft": "EffectCraft", "filmcraft": "FilmCraft"}
LONGEST = 3 * 3600      # s: the render of a scene on a machine with no graphics card


class Refused(Exception):
    """A step that a program refused."""

    def __init__(self, command: str, params: dict, message: str):
        super().__init__(message)
        self.command, self.params, self.message = command, params, message

    def told(self, name: str) -> str:
        """The step as it was given, why it was refused, and what its command takes."""
        return (f"{self.command} {json.dumps(self.params, ensure_ascii=False)[:400]}\n    {self.message}\n    takes {catalogue(name).get(self.command, 'nothing: there is no such command')[:900]}")


class Craft:
    """One session of a program with no window. It reads and writes files inside one folder alone."""

    def __init__(self, name: str, folder: Path):
        self.session = Session([program(name), "mcp", "--headless", "--automation-read-root", str(folder), "--automation-write-root", str(folder)], LONGEST)
        self.steps: list[tuple[str, dict]] = []

    def __enter__(self):
        return self

    def __exit__(self, *_) -> None:
        self.session.close()

    def tool(self, tool_: str, **arguments):
        got = self.session.call(tool_, arguments)
        if got["isError"]:
            raise Refused(tool_, arguments, got["text"])
        return got["value"] if got["value"] is not None else got["text"]

    def run(self, command: str, **params):
        try:
            got = self.tool("command_run", id=command, params=params)
        except Refused as e:
            raise Refused(command, params, e.message) from None
        if isinstance(got, dict) and (wrong := [*(got.get("errors") or []), *(got.get("warnings") or [])]):
            raise Refused(command, params, "; ".join(map(str, wrong)))
        self.steps.append((command, params))
        return got


@functools.cache
def catalogue(name: str) -> dict[str, str]:
    """Every command of a program with its parameters, as its own `commands` prints them."""
    said = subprocess.run([program(name), "commands", "--json"], capture_output=True, text=True, encoding="utf-8")
    listed = parsed(said.stdout)
    rows = listed if isinstance(listed, list) else next((v for v in (listed or {}).values() if isinstance(v, list)), [])
    if not rows:
        raise Fail(f"{NAMES[name]} did not list its commands: {said.stderr.strip() or 'no message'}")
    text = lambda p: p if isinstance(p, str) else json.dumps(p, ensure_ascii=False)
    return {c["id"]: text(c.get("params") or "") for c in rows}


def mentioned(listed: dict[str, str], command: str, deep: int = 0) -> set[str]:
    """Every word in the description of a FilmCraft command, and of the commands it refers to. The descriptions
    follow no one form, so what is in none of these words is no parameter, and nothing more can be said."""
    text = listed.get(command, "")
    more = [mentioned(listed, c.rstrip("."), deep + 1) for c in re.findall(r"\b[a-z]\w*(?:\.\w+)+", text) if deep < 3 and c.rstrip(".") in listed]
    return {*COMMON, *re.findall(r"[A-Za-z_]\w*", text)}.union(*more)


def unfit(command: str, params: dict) -> str:
    """Why FilmCraft would not carry out a step as it is written, or nothing: it ignores a parameter that it does not know and says nothing,
    where the other two refuse it by themselves."""
    listed = catalogue("filmcraft")
    if command not in listed:
        return "FilmCraft has no such command"
    strange = sorted(set(params) - mentioned(listed, command))
    return f"it takes no {', '.join(strange)}, only {listed[command]}" if strange else ""
