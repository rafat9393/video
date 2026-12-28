"""One EffectCraft session, with no window, and what its answers say."""
from __future__ import annotations

import functools
import json
from pathlib import Path

from lib.mcp import Session
from lib.paths import program

LONGEST = 3 * 3600      # s: the render of a scene on a machine with no graphics card


class Refused(Exception):
    """A step that EffectCraft refused."""

    def __init__(self, command: str, params: dict, message: str):
        super().__init__(message)
        self.command, self.params, self.message = command, params, message


class EffectCraft:
    """It reads and writes files inside one folder alone."""

    def __init__(self, folder: Path):
        self.session = Session([program("effectcraft"), "mcp", "--headless", "--automation-read-root", str(folder), "--automation-write-root", str(folder)], LONGEST)
        self.steps: list[tuple[str, dict]] = []

    def __enter__(self) -> EffectCraft:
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

    def batch(self, steps: list[tuple[str, dict]]) -> None:
        """Steps carried out as one; a refused one undoes them all."""
        for at in range(0, len(steps), 2000):
            part = steps[at:at + 2000]
            try:
                self.tool("batch", steps=[{"command": c, "params": p} for c, p in part])
            except Refused as e:
                n = next((int(w) for w in e.message.replace("(", " ").split() if w.isdigit()), 1)
                raise Refused(*part[min(n, len(part)) - 1], e.message) from None
        self.steps += steps

    @functools.cache
    def effects(self, word: str) -> list[dict]:
        """The effects whose id or name holds a word, each with its values."""
        return self.tool("list_effects", filter=word)

    def effect(self, name: str) -> dict:
        found = self.effects(name)
        one = next((e for e in found if name.lower() in (e["id"].lower(), e["name"].lower())), None)
        if not one:
            raise ValueError(f"no effect {name!r}" + (f"; near it: {', '.join(e['name'] for e in found[:8])}" if found else "") + ": python3 tools/commands.py effects <word>")
        return one

    def values(self, layer: int, under: str) -> dict[str, dict]:
        """What a layer has under a path: every value by the name it goes by there."""
        flat = self.tool("get_layer", layer=layer, flat=True)["properties"]
        return {p["path"][len(under) + 1:]: p for p in flat if p["path"].startswith(under + "/")}


def worth(said, p: dict, size: tuple[float, float]):
    """A value as EffectCraft takes it: one of a list by its label, and a point as the part of the picture's width and height that it is at."""
    if options := p.get("options"):
        found = [o["value"] for o in options if said in (o["label"], o["value"]) and not isinstance(said, bool)]
        if not found:
            raise ValueError(f"{json.dumps(said, ensure_ascii=False)} is not one of {', '.join(o['label'] for o in options)}")
        return found[0]
    if p.get("type") == "vec2" and isinstance(said, list) and len(said) == 2:
        return [said[0] * size[0], said[1] * size[1]]
    return said
