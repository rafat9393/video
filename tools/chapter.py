#!/usr/bin/env python3
"""Checks a chapter's plan, chapters/C01/chapter-v<k>.md, on the times of the voice (stage 03), and prints how long each scene is.

  python3 tools/chapter.py <video> C01

A scene starts where its first line does (the first at 0) and ends where the next one starts (the last with the chapter).

FAIL (exit 1):
  scenes      a line in no scene or in two, scenes out of the script's order, or an id that is not S<chapter>-01, -02 …
  card        a scene without its «ماذا نرى», «التحول» or «التكوين والعمق»
  text        a row of «النص على الشاشة» whose size or scene is not one of those there are, or wider than the frame's safe area in its size; or
              one that says a number which is not in the text or the script
and once «العناصر» is written:
  elements    a name that is not small Latin letters and digits with - between them, or that another chapter gave to another thing; a kind,
              a source or a scene that is not one of those there are; a thing out of a picture without the word it is found by; one of «مكتبة»
              that no chapter made; or a row that does not say how large a thing is ever seen, or what moves by itself in it
"""
from __future__ import annotations

import argparse
import re

from lib import paths, record

ASKED = ("الأفكار متتالية كما سيراها المشاهد: هل نرى في كل منها ما يدور عنه الكلام، هو نفسه لا رمزًا له، فيُفهم من نظرة؟ وهل يحدث له ما يُرى ما دام الكلام؟ "
         "وهل يختلف كل مشهد عن جاره في زاويته وقربه وعمقه؟")


def check(video, cid: str) -> int:
    from lib import cards, chapters, library
    from lib.frame import SAFE, SIZES
    from lib.numerals import digits, spoken_numbers
    from lib.script import KINDS, NAME, NOTHING, SCENE_FIELDS, SOURCES, field, filled, plan_of, script_of, style_of, words
    script, plan, fails = script_of(video), plan_of(video, cid), []
    order, owner = script.order(cid), {}
    if not plan.scenes:
        raise paths.Fail(f"no scenes in {plan.path}: a row looks like | S{cid[1:]}-01 | L{cid[1:]}-01..L{cid[1:]}-03 |")
    for i, s in enumerate(plan.scenes, 1):
        if s.id != f"S{cid[1:]}-{i:02d}":
            fails.append(f"scenes: {s.id} stands where S{cid[1:]}-{i:02d} does")
        if not s.lines:
            fails.append(f"scenes: {s.id}: {s.said!r} is no line of {cid}, nor a range that runs forward through it")
        for lid in s.lines or []:
            if lid not in order or lid in owner:
                fails.append(f"scenes: {lid}: " + (f"in {owner[lid]} and {s.id}" if lid in owner else f"not a line of {cid}"))
            owner[lid] = s.id
        if s.card is None:
            fails.append(f"card: {s.id} has none (### {s.id}: …)")
        else:
            fails += [f"card: {s.id}: «{f}» is empty" for f in SCENE_FIELDS if not filled(field(s.card, f))]
    fails += [f"scenes: {lid}: in no scene" for lid in order if lid not in owner]
    if not [f for f in fails if f.startswith("scenes")] and list(owner) != order:
        fails.append("scenes: their lines are not in the script's order")
    ids, face = {s.id for s in plan.scenes}, (field(style_of(video), "خط العناوين") or "").strip("` ")
    source = (video / "source" / "text.txt").read_text(encoding="utf-8-sig")
    said = " \n".join(line.text for line in script.rows)
    known = digits(source) | spoken_numbers(source) | digits(said) | spoken_numbers(said)
    fails += [f"{x} has two rows" for x in plan.twice]
    for t in plan.texts.values():
        if t.size not in SIZES or t.scene not in ids:
            fails.append(f"text: {t.id}: " + (f"{t.size!r} is not one of {', '.join(SIZES)}" if t.size not in SIZES else f"{t.scene!r} is no scene of {cid}"))
        elif not words(t.text):
            fails.append(f"text: {t.id} is empty")
        elif (wide := cards.card(t.text, t.size, face, "#fff", "#fff").width) > SAFE[2] - SAFE[0]:
            fails.append(f"text: {t.id} is {wide} px wide in {t.size}, of {SAFE[2] - SAFE[0]} at most: // breaks it where the phrase ends, or another size")
        if new := digits(t.text) - known:
            fails.append(f"text: {t.id}: {', '.join(sorted(new))} is not in the text")
    made = library.owners(video)
    for e in plan.elements.values():
        if not re.fullmatch(NAME, e.name):
            fails.append(f"elements: {e.name!r}: a name is small Latin letters and digits with - between them")
        if not e.source:
            fails.append(f"elements: {e.name}: its source is one of {', '.join(SOURCES)}")
        if e.source == "library" and e.name not in made:
            fails.append(f"elements: {e.name}: no chapter made it")
        if e.source not in ("library", "") and made.get(e.name, (cid,))[0] != cid:
            fails.append(f"elements: {e.name} is {made[e.name][0]}'s: «مكتبة» if it is the same thing, or another name")
        if not e.scenes or set(e.scenes) - ids:
            fails.append(f"elements: {e.name}: its scenes are {', '.join(e.scenes) or 'none'}")
        if e.kind == "thing" and e.source in ("scene", "web", "made") and not re.search("[A-Za-z]", e.word):
            fails.append(f"elements: {e.name}: no English word that SAM 3 finds it by")
        if not filled(e.said, 1):
            fails.append(f"elements: {e.name}: its row does not say what it is")
        if e.kind == "thing" and not 20 <= e.seen <= 8000:
            fails.append(f"elements: {e.name}: how large it is ever seen: px of the frame that its longer side takes then")
        if not e.acts and NOTHING not in e.moves:
            fails.append(f"elements: {e.name}: what moves by itself in it: the names of its acts, or «{NOTHING}»")
        fails += [f"elements: {e.name}: {x!r} is no act's name: small Latin letters and digits" for x in e.acts if not re.fullmatch(NAME, x)]
    fails += [f"elements: a row of the table has not its eight cells, or is neither «{'» nor «'.join(KINDS)}»: {' | '.join(c)}" for c in odd_rows(plan)]
    if not [f for f in fails if f.startswith("scenes")]:
        print("the scenes in seconds: " + ", ".join(f"{s.id} {s.length:.2f}" for s in chapters.scenes(video, cid, plan)))
    if not plan.elements:
        print(ASKED)
    print("\n".join([*(f"FAIL {f}" for f in fails), f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]))
    return 1 if fails else 0


def odd_rows(plan) -> list[list[str]]:
    from lib.script import KINDS, table
    after = plan.text.partition("العناصر")[2]
    return [c for c in table(after) if len(c) >= 7 and (c[2] not in KINDS or len(c) < 8) and not set(c[0]) <= set(":- ") and c[0] != "الاسم"]


def run() -> int:
    import stage
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("chapter")
    a = ap.parse_args()
    video = paths.video(a.video)
    code = record.timed(video, f"chapter.py {a.chapter}", check, video, a.chapter)
    if not code:
        stage.goes_on(video)
    return code


if __name__ == "__main__":
    paths.main(run)
