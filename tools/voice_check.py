#!/usr/bin/env python3
"""Takes in the voice and its timing file as they were sent, and works out when each line of a chapter is said (stage 03).

  python3 tools/voice_check.py <video> C01

The files, in <video>/voice/: one of the chapter, C01.wav (or mp3, m4a …) with C01.srt; or one of the whole video, film.wav with film.srt,
out of which each chapter takes its part. The timing file is SRT or WebVTT; or a CSV, TSV or markdown table with a header, holding start and
end (seconds, mm:ss.ms or hh:mm:ss.ms) and a line id or the text (id/المعرف، start/البداية، end/النهاية، text/النص). A cue that starts with a
line id, L01-02, is matched by it; otherwise the cues follow the script, one a line, each checked by the words it shares with its line.

The voice is never cut, stretched or re-timed. Writes voice/C01.json when everything passes.

FAIL (exit 1): a line with no cue, or cues without ids that are not as many as the lines; a cue that shares under a third of its line's words;
a cue that ends before it starts, comes out of order, overlaps the next by over 0.1 s, or ends after the audio; and a line whose words are not those
that this voice was recorded for.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

from lib import paths, record      # paths goes on in the tools' own Python, so it comes before what needs its packages
from lib.chapters import files_of
from lib.media import duration
from lib.script import LINE, cells, script_of, words

AUDIO = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".aif", ".aiff")
TIMINGS = (".srt", ".vtt", ".csv", ".tsv", ".md", ".txt")
COLUMNS = {"id": "id", "المعرف": "id", "المعرّف": "id", "line": "id", "start": "start", "البداية": "start", "from": "start",
           "end": "end", "النهاية": "end", "to": "end", "text": "text", "النص": "text"}


def given(video: Path, cid: str) -> tuple[Path, Path, bool] | None:
    """The voice of a chapter, its timing file, and whether they are of the whole video; None while they are not there."""
    for name in (cid, "film"):
        found = [[f for f in sorted((video / "voice").glob(f"{name}.*")) if f.suffix.lower() in kinds] for kinds in (AUDIO, TIMINGS)]
        if many := next((x for x in found if len(x) > 1), None):
            raise paths.Fail(f"{' and '.join(f.name for f in many)}: one of them is the {'chapter' if name == cid else 'video'}'s, the other goes")
        if all(found):
            return found[0][0], found[1][0], name == "film"
    return None


# ---------- the timing file ----------

def seconds(t: str, where: str) -> float:
    parts = t.strip().replace(",", ".").split(":")
    if len(parts) > 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise paths.Fail(f"{where}: {t.strip()!r} is not a time (seconds, mm:ss.ms or hh:mm:ss.ms)")
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    return total


def subtitles(raw: str) -> list[dict]:
    cues, cur = [], None
    for n, line in enumerate(raw.splitlines(), 1):
        if m := re.match(r"\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", line):
            cur = {"start": seconds(m.group(1), f"line {n}"), "end": seconds(m.group(2), f"line {n}"), "id": "", "text": ""}
            cues.append(cur)
        elif not line.strip():
            cur = None
        elif cur and not (line.strip().isdigit() and cur["text"]):      # the next cue's number
            cur["text"] = f"{cur['text']} {line.strip()}".strip()
    return cues


def rows(raw: str) -> list[dict]:
    if raw.lstrip().startswith("|"):
        found = [r for r in (cells(x) for x in raw.splitlines() if x.strip().startswith("|")) if not all(re.fullmatch(r":?-+:?", c) for c in r if c)]
    else:
        first = raw.lstrip().splitlines()[0] if raw.strip() else ""
        found = list(csv.reader(raw.splitlines(), delimiter=max("\t;,", key=first.count)))
    head = [COLUMNS.get(c.strip().lower(), "") for c in found[0]] if found else []
    if "start" not in head or "end" not in head:
        raise paths.Fail("the timing table needs start and end columns (start/end or البداية/النهاية) under a header")
    cues = []
    for n, r in enumerate(found[1:], 2):
        if any(c.strip() for c in r):
            said = {"id": "", "text": "", "start": "", "end": "", **{h: r[i].strip() for i, h in enumerate(head) if h and i < len(r)}}
            cues.append({**said, "start": seconds(said["start"], f"row {n}"), "end": seconds(said["end"], f"row {n}")})
    return cues


def read_cues(file: Path) -> list[dict]:
    raw = file.read_text(encoding="utf-8-sig")
    try:
        cues = subtitles(raw) if "-->" in raw else rows(raw)
    except paths.Fail as e:
        raise paths.Fail(f"{file.name}: {e}") from e
    if not cues:
        raise paths.Fail(f"{file.name}: no timed cues in it")
    for c in cues:
        if m := LINE.match(c["id"] or c["text"]):
            c["text"] = c["text"] if c["id"] else c["text"][m.end():].strip(" :-–")
        c["id"] = m.group(0) if m else ""
    return cues


def shares(cue: str, line: str) -> float:
    """How much of a line's words its cue holds."""
    theirs, ours = Counter(words(re.sub(r"<[^>]+>", " ", cue))), Counter(words(line))
    return sum((theirs & ours).values()) / max(1, sum(ours.values()))


# ---------- the check ----------

def match(cues: list[dict], order: list[str]) -> tuple[dict[str, dict], list[str]]:
    """Each line's cue, by its id or by its place, and what is wrong."""
    if all(c["id"] for c in cues):
        timed, fails = {}, []
        for c in cues:
            fails += [f"cue {c['id']}: " + ("timed twice" if c["id"] in timed else "no such line in the script")] if c["id"] in timed or c["id"] not in order else []
            timed.setdefault(c["id"], c)
        return {x: timed[x] for x in order if x in timed}, fails + [f"{x}: no cue in the timing file" for x in order if x not in timed]
    if len(cues) != len(order):
        return {}, [f"{len(cues)} cues for {len(order)} lines, and not every cue has a line id: one cue a line, in order, or ids"]
    return dict(zip(order, cues)), []


def in_order(timed: dict[str, dict], lines: dict) -> list[str]:
    fails = []
    for lid, c in timed.items():
        if c["end"] <= c["start"]:
            fails.append(f"{lid}: ends at {c['end']:.2f} s, before it starts at {c['start']:.2f} s")
        if c["text"] and (part := shares(c["text"], lines[lid].text)) < 1 / 3:
            fails.append(f"{lid}: the cue «{c['text'][:40]}» shares {part:.0%} of the line's words: wrong order or wrong line")
    for (a, x), (b, y) in zip(list(timed.items()), list(timed.items())[1:]):
        if y["start"] < x["start"]:
            fails.append(f"{b} starts before {a}: cues out of the script's order")
        elif y["start"] < x["end"] - 0.1:
            fails.append(f"{b} starts {x['end'] - y['start']:.2f} s before {a} ends")
    return fails


def check(video: Path, cid: str) -> int:
    script = script_of(video)
    if cid not in script.chapters:
        raise paths.Fail(f"the script has no chapter {cid}")
    if not (files := given(video, cid)):
        raise paths.Fail(f"no voice of {cid} with its timing file in {video / 'voice'}: {cid}.wav and {cid}.srt, or film.wav and film.srt")
    (audio, timing, whole), out = files, video / "voice" / f"{cid}.json"
    timed, fails = match(read_cues(timing), list(script.lines) if whole else script.order(cid))
    fails += in_order(timed, script.lines)
    length = duration(audio)
    if (last := max((c["end"] for c in timed.values()), default=0.0)) > length + 0.2:
        fails.append(f"the last cue ends at {last:.2f} s, after the audio's {length:.2f} s")
    said, of = {x: words(script.lines[x].text) for x in script.order(cid)}, files_of(video, str(audio.relative_to(video)), str(timing.relative_to(video)))
    old = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    if old.get("of") == of and (other := [x for x in said if x in old["said"] and old["said"][x] != said[x]]):
        raise paths.Fail(f"{', '.join(other)}: the words changed after this voice was recorded: a new voice of them from Rafat. Where the voice says them so already, remove {out} first")
    out.unlink(missing_ok=True)      # times that do not pass never serve a later stage
    if not fails:
        first = [0.0, *(timed[script.order(c)[0]]["start"] for c in list(script.chapters)[1:]), length] if whole else [0.0, length]
        at = list(script.chapters).index(cid) if whole else 0
        start, end = first[at], first[at + 1]
        lines = {x: {k: round(timed[x][k] - start, 3) for k in ("start", "end")} for x in script.order(cid)}
        out.write_text(json.dumps({"files": [str(audio.relative_to(video)), str(timing.relative_to(video))], "of": of, "said": said, "from": round(start, 3), "length": round(end - start, 3), "lines": lines}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{audio.name}: {cid} is {end - start:.2f} s" + (f" of it, from {start:.2f} s" if whole else ""))
        print("\n".join(f"{x} {t['start']:.2f}–{t['end']:.2f}: {script.lines[x].text}" for x, t in lines.items()))
    print(f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)" + "".join(f"\nFAIL {f}" for f in fails)
          + ("\nthe voice and its times are Rafat's: tell him in a line what does not pass, and wait for a mended file" if fails else ""))
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("chapter")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, f"voice_check.py {a.chapter}", check, video, a.chapter)


if __name__ == "__main__":
    paths.main(run)
