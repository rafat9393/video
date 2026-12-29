#!/usr/bin/env python3
"""The commands of a Craft program whose id holds a word, or the effects of EffectCraft, each with what it takes, as the installed program says.

  python3 tools/commands.py photocraft dustAnd levels
  python3 tools/commands.py effectcraft setTrackMatte layer.style
  python3 tools/commands.py filmcraft transition audioGain
  python3 tools/commands.py effects glow "light rays"      # an effect's values with their defaults; of a list of names, one is its value
  python3 tools/commands.py styles innerShadow             # the same of a layer style; with no word, their names
"""
from __future__ import annotations

import argparse

from lib import paths
from lib.craft import NAMES, catalogue


STYLES = ("dropShadow", "innerShadow", "outerGlow", "innerGlow", "bevelEmboss", "satin", "colorOverlay", "gradientOverlay", "stroke")


def effect(e: dict) -> str:
    """An effect and its values in one line."""
    def value(p):
        if p.get("options"):
            return f"{'|'.join(o['label'] for o in p['options'])} ({next((o['label'] for o in p['options'] if o['value'] == p['default']), '')})"
        v = p.get("default")
        return "[x, y]" if p["type"] == "vec2" else "#rrggbb" if p["type"] == "color" else f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    return f"{e['id']} {e['name']}: " + ", ".join(f"{p['id']} {value(p)}" for p in e.get("params", []))


def styles(words: list[str]) -> list[str]:
    from lib.effectcraft import EffectCraft
    with EffectCraft(paths.root()) as fx:
        fx.run("comp.new", name="styles", width=100, height=100, frameRate=30, duration=1)
        out = []
        for name in (x for x in STYLES if any(w.lower() in x.lower() for w in words)):
            layer = fx.run("layer.newSolid", name=name, color="#FFFFFF", width=50, height=50)["layer"]
            fx.run("layer.style.add", style=name, layers=[layer])
            out.append(effect({"id": name, "name": "", "params": [{**p, "id": k, "default": p.get("default", p.get("value"))} for k, p in fx.values(layer, f"layerStyles/{name}").items()]}))
    return out


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program", choices=[*NAMES, "effects", "styles"])
    ap.add_argument("word", nargs="*")
    a = ap.parse_args()
    if not a.word:
        print(", ".join(STYLES) if a.program == "styles" else "a word of what is looked for")
        return a.program != "styles"
    if a.program == "styles":
        print("\n".join(hits := styles(a.word)) or f"the styles are {', '.join(STYLES)}")
    elif a.program == "effects":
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
