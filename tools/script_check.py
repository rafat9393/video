#!/usr/bin/env python3
"""Checks the newest script, script/script-v<k>.md, against source/text.txt (stage 01).

  python3 tools/script_check.py <video>

It prints how many words each chapter has, and sets each line that says a number over the sentence of the text that says it, to be read together.

FAIL (exit 1). R1–R9 are the limits of skills/script-writing/SKILL.md:
  copy        a run of 6 normalised words shared with the text (quote lines and declared names left out) (R1)
  number      a number that is not in the text (R2). What the text writes in Arabic words counts as its digits
  total       the whole script outside 1150–1400 words (R5)
  chapter     a chapter outside 90–230 words, or without a title (R5)
  length      a line over 22 words (R9)
  ids         a line id that is malformed, repeated, of another chapter or out of order, or a row without its cells; chapters that are not C01, C02 …
  title       no «عنوان الفيديو»
"""
from __future__ import annotations

import argparse
import re

from lib import paths, record      # paths goes on in the tools' own Python, so it comes before what needs its packages
from lib.numerals import amounts, digits, spoken_numbers
from lib.script import count_words, filled, script_of, words

RUN, TOTAL, CHAPTER, LINE_WORDS = 6, (1150, 1400), (90, 230), 22      # TOTAL: 8 to 10 minutes of an unhurried voice
TYPES = ("نص", "اقتباس")


def copied(script, text: str) -> list[str]:
    def unnamed(x):      # names and titles are no copying
        for name in sorted(script.names, key=len, reverse=True):
            x = re.sub(r"\s+".join(map(re.escape, name.split())), " ", x)
        return words(x)
    runs = lambda ws: [tuple(ws[i:i + RUN]) for i in range(len(ws) - RUN + 1)]
    there = set(runs(unnamed(text)))
    return [f"copy: {line.id}: «{' '.join(r)}» is in the text: rewrite it, or mark the line اقتباس if it is a quotation"
            for line in script.rows if line.type != "اقتباس" for r in dict.fromkeys(runs(unnamed(line.text))) if r in there]


def sources(script, text: str) -> list[str]:
    """Every line that says a number, over the sentences of the text that say it: for each number, the one that shares most of the line's words."""
    said = [(x.strip(), amounts(x), set(words(x))) for x in re.split(r"(?<=[.!؟?])\s+|\n+", text) if x.strip()]
    out = []
    for line in script.rows:
        ours, best = set(words(line.text)), {}
        for n in amounts(line.text):
            if holds := [s for s in said if n in s[1]]:
                best[max(holds, key=lambda s: len(s[2] & ours))[0]] = None
        if best:
            out += [f"{line.id} {line.text}", *(f"    ← {s}" for s in best)]
    return ["the lines with a number, each over what the text says of it:", *out] if out else []


def check(video) -> int:
    script, source, fails = script_of(video), video / "source" / "text.txt", []
    if not source.is_file():
        raise paths.Fail(f"no {source}: the text that the script is made from")
    if not script.rows:
        raise paths.Fail(f"no lines in {script.path}: under «### C01: <title>», a row looks like | L01-01 | <line> | نص |")
    text, seen = source.read_text(encoding="utf-8-sig"), []
    if not filled(script.title, 1):
        fails.append("title: «عنوان الفيديو» is empty")
    if list(script.chapters) != [f"C{i:02d}" for i in range(1, len(script.chapters) + 1)]:
        fails.append(f"ids: the chapters are {', '.join(script.chapters)}: they go C01, C02 …")
    for cid, lines in script.of.items():
        n = sum(count_words(line.text) for line in lines)
        if not CHAPTER[0] <= n <= CHAPTER[1]:
            fails.append(f"chapter: {cid} has {n} words, a chapter has {CHAPTER[0]}–{CHAPTER[1]}")
        if not filled(script.chapters[cid], 1):
            fails.append(f"chapter: {cid} has no title")
        for i, line in enumerate(lines, 1):
            if not line.whole or line.type not in TYPES:
                fails.append(f"ids: {line.id}: a row has an id, a line, and نص or اقتباس")
            if line.id != f"L{cid[1:]}-{i:02d}":
                fails.append(f"ids: {line.id} stands where L{cid[1:]}-{i:02d} does")
            if (long := count_words(line.text)) > LINE_WORDS:
                fails.append(f"length: {line.id}: {long} words, a line has {LINE_WORDS} at most")
    total = sum(count_words(line.text) for line in script.rows)
    if not TOTAL[0] <= total <= TOTAL[1]:
        fails.append(f"total: the script has {total} words; it has {TOTAL[0]}–{TOTAL[1]}")
    known = digits(text) | spoken_numbers(text)
    fails += [f"number: {line.id}: {n} is not in the text" for line in script.rows for n in sorted(digits(line.text) - known)] + copied(script, text)
    print("\n".join([f"{total} words: " + ", ".join(f"{cid} {sum(count_words(x.text) for x in lines)}" for cid, lines in script.of.items()),
                     *sources(script, text), *(f"FAIL {f}" for f in fails), f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]))
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    video = paths.video(ap.parse_args().video)
    return record.timed(video, "script_check.py", check, video)


if __name__ == "__main__":
    paths.main(run)
