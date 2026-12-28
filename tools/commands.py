#!/usr/bin/env python3
"""The commands of a Craft program whose id holds a word, or the effects of EffectCraft, each with what it takes, as the installed program says.

  python3 tools/commands.py vectorcraft stroke.
  python3 tools/commands.py effectcraft setTrackMatte layer.style
  python3 tools/commands.py filmcraft transition audioGain
  python3 tools/commands.py effects glow "light rays"      # an effect's values with their defaults; of a list of names, one is its value
"""
from __future__ import annotations

import argparse

from lib import paths
from lib.craft import NAMES, catalogue


def effect(e: dict) -> str:
    """An effect and its values in one line."""
    def value(p):
        if p.get("options"):
            return f"{'|'.join(o['label'] for o in p['options'])} ({next((o['label'] for o in p['options'] if o['value'] == p['default']), '')})"
        v = p.get("default")
        return "[x, y]" if p["type"] == "vec2" else "#rrggbb" if p["type"] == "color" else f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    return f"{e['id']} {e['name']}: " + ", ".join(f"{p['id']} {value(p)}" for p in e.get("params", []))


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program", choices=[*NAMES, "effects"])
    ap.add_argument("word", nargs="+")
    a = ap.parse_args()
    if a.program == "effects":
        from lib.effectcraft import EffectCraft
        with EffectCraft(paths.root()) as fx:
            hits = {e["id"]: effect(e) for w in a.word for e in fx.effects(w)}
        print("\n".join(hits.values()) or "no effect holds these words")
    else:
        hits = {k: v for k, v in catalogue(a.program).items() if any(w.lower() in k.lower() for w in a.word)}
        print("\n".join(f"{k} {v}" for k, v in hits.items()) or "no command holds these words")
    return 0 if hits else 1


if __name__ == "__main__":
    paths.main(run)
