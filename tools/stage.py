#!/usr/bin/env python3
"""Opens a step of the work and hands it over, each in one command, and writes 00-state.md on the way (WORKFLOW.md §3 and §6).

  python3 tools/stage.py new   <video-id> <text.txt>      # a new video: its folder and its state, and step 01 opened
  python3 tools/stage.py open  <video>                    # the work as it stands: the step in hand, or the end block that waits for a reply
  python3 tools/stage.py open  <video-id>.zip             # the same from the video's one file, wherever its folder is gone or is older
  python3 tools/stage.py open  <video> 03-C02             # back to a step: notes on what was handed over, or a change after its approval
  python3 tools/stage.py close <video> 03-C02             # the step's checks, then the video's one file, <video>/<video-id>.zip, and its end block
  python3 tools/stage.py next  <video>                    # «التالي»: what was handed over is approved, and the next step opened

The steps: 01, 02, then for each chapter 03-C01 and 04-C01, and 05 once every chapter has gone through both.

An opening holds, every time, all that the work goes on from: what WORKFLOW.md says of every step, the step's card, what READS names for the job
that its files show to be in hand, learned.md where a Craft program is used, and what the step has made so far. After notes it holds every job's.
The command that ends a job prints what the next one needs and has not been printed since the opening. All of it is kept as open.md.

close FAILs (exit 1), and hands nothing over, on whatever the step's own checks fail, and on:
  any      a step that is not the one in hand: a change to an earlier one starts with open <video> and its name
  03       an element that is not made of its picture or its script as it is now, or a scene that scene.py look has not passed as it is written
  04       a scene that is not rendered as it is written now, or no preview of these scenes
  05       no renders/film-v<k>.mp4 of these scenes and this edit/film.jsonl that passed its check; no publish/package-v<k>.md
next goes to the first step that was not approved yet. Before it, one that was approved and that a later change has left behind: the motion of a
chapter, or the video, is opened again in a new version; of any other it says what brings it up to date, and stops.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import re
import shutil
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lib import paths, record

STEP = re.compile(r"01|02|0[34]-C\d{2}|05")
CRAFT = {"03": ("VectorCraft", "EffectCraft"), "04": ("AniCraft", "EffectCraft"), "05": ("FilmCraft",)}
TEMPLATE = paths.REPO / "stages" / "01-script" / "state-template.md"
END = "— آخر الفتح —"
GOES_ON = "الأمر التالي:"
AMMAN = timezone(timedelta(hours=3))
# what each job of a stage reads, in the order of its jobs: a skill without its description, a rule in these sections alone, a tool as its --help;
# START, what of the video the job starts from
START = "start"
SCENES, LOOK, DRAW, BUILD = (f"skills/{x}/SKILL.md" for x in ("chapter-scenes", "general-style", "vectorcraft-drawing", "effectcraft-scenes"))
READS = {"01": ((("skills/script-writing/SKILL.md", ""), ("stages/01-script/script-template.md", ""), (START, "")),),
         "02": (((LOOK, ""), ("rules/DESIGN.md", ""), ("stages/02-style/style-template.md", ""), (START, "")),),
         "03": (((SCENES, "§0 §1"), ("rules/DESIGN.md", ""), ("rules/ARABIC-TEXT.md", "§1"), ("stages/03-chapter-pictures/chapter-template.md", ""), (START, "")),
                ((SCENES, "§0 §2"), ("rules/DESIGN.md", "§2 §3")),
                ((SCENES, "§0 §3"), ("tools/images.py", "")),
                ((BUILD, "§1 §2"), ("rules/ARABIC-TEXT.md", "§2"), ("tools/scene.py", ""), (START, ""))),
         "04": ((("skills/anicraft-acts/SKILL.md", ""), ("tools/act.py", ""), (BUILD, "§1 §3"), ("rules/DESIGN.md", "§2 §4"), ("tools/scene.py", ""), (START, "")),),
         "05": ((("skills/filmcraft-assembly/SKILL.md", ""), ("tools/film.py", ""), (START, "")),)}
DRAWN = ((DRAW, ""), ("tools/vectors.py", ""))      # what the third job of 03 reads too, when an element of the chapter is drawn
# what each stage makes, its rounds among it: an opening shows the newest of what is written, and names the rest
MADE = {"01": ("script/script-v*.md",), "02": ("style/style-v*.md", "style/look-*"), "03": ("chapters/{c}/chapter-v*.md", "chapters/{c}/images/S*", "chapters/{c}/scenes/S*/scene.jsonl"),
        "04": ("chapters/{c}/rounds.md",), "05": ("edit/film.jsonl", "edit/music/*", "edit/sfx/*", "publish/package-v*.md")}
# what is written again as its next version when a step is opened again
WRITTEN = {"01": ("script", "script"), "02": ("style", "style"), "03": ("chapters/{c}", "chapter"), "05": ("publish", "package")}
# what the video's one file holds (WORKFLOW.md §2): the rest is built from it
KEPT = ("00-state.md", "learned.md", "time.log", "source/*", "script/script-v*.md", "style/style-v*.md", "style/look-*", "voice/*", "elements/*/source.*", "elements/*/cut.json",
        "elements/*/drawn.txt", "elements/*/*.jsonl", "elements/*/*-found.json", "chapters/C*/*.md", "chapters/C*/images/S*.*", "chapters/C*/scenes/S*/scene.json*", "edit/film.jsonl",
        "edit/music/*", "edit/sfx/*", "publish/*")
VOICE = ("سجّل الاسكربت بصوتك، وأرسل ملفك بعد هندسته ومعه ملف توقيتات أسطره المأخوذ منه (SRT أو VTT، أو جدول فيه بداية كل سطر ونهايته): ملف للفيديو كله، أو ملف لكل فصل "
         "قبل أن يبدأ. فالمشاهد تُبنى على توقيتك.\n\n")


# ---------- the state ----------

class State:
    """00-state.md: its fields, and the approvals of its gates."""

    def __init__(self, video: Path):
        self.file = video / "00-state.md"
        if not self.file.is_file():
            raise paths.Fail(f"no {self.file} (WORKFLOW.md §6)")
        self.text = self.file.read_text(encoding="utf-8")

    def __getitem__(self, key: str) -> str:
        m = re.search(rf"^{key}:[ \t]*(.*)$", self.text, flags=re.M)
        return m.group(1).strip() if m else ""

    def __setitem__(self, key: str, value) -> None:
        self.text = re.sub(rf"^{key}:.*$", lambda _: f"{key}: {value}", self.text, count=1, flags=re.M)

    @property
    def step(self) -> str:
        if not STEP.fullmatch(said := self["step_current"]):
            raise paths.Fail(f"{self.file}: step_current is {said!r}: 01, 02, 03-C01, 04-C01 … or 05")
        return said

    @property
    def version(self) -> int:
        return int(re.sub(r"\D", "", self["output_version"]) or 1)

    def approved(self, step: str) -> int:
        """The version Rafat approved at a step's gate, or 0."""
        m = re.search(rf"^\|\s*{step}\s*\|[^|]*?v(\d+)", self.text, flags=re.M)
        return int(m.group(1)) if m else 0

    def version_of(self, step: str) -> int:
        """The version that a step is making, or the last that was approved."""
        return self.version if step == self.step else self.approved(step) or 1

    def approve(self) -> None:
        row, there = f"| {self.step} | v{self.version} | {datetime.now(AMMAN):%Y-%m-%d} |", rf"^\|\s*{self.step}\s*\|.*$"
        self.text = re.sub(there, row, self.text, count=1, flags=re.M) if re.search(there, self.text, flags=re.M) else re.sub(r"((?:^\|.*\n)+)", lambda m: f"{m[0]}{row}\n", self.text, count=1, flags=re.M)
        self["step_status"] = "approved"
        self.write()

    def begin(self, step: str, version: int, status: str) -> None:
        self["step_current"], self["step_status"], self["output_version"] = step, status, f"v{version}"
        self.write()

    def write(self) -> None:
        """The state with its next version, and the command that the work goes on with from it."""
        self["state_version"] = int(re.sub(r"\D", "", self["state_version"]) or 0) + 1
        run_ = lambda what, then="": f"`python3 ~/video/tools/repo/tools/stage.py {what} {self.file.parent.name}{then}`"
        on = (f"بعد رد رافت، «التالي» {run_('next')}، أو ملاحظة {run_('open', f' {self.step}')}" if self["step_status"] == "delivered" else run_("next" if self["step_status"] == "approved" else "open"))
        self.text = re.sub(rf"\n*^{GOES_ON}.*", "", self.text, flags=re.M | re.S).rstrip() + f"\n\n{GOES_ON} {on}\n"
        self.file.write_text(self.text, encoding="utf-8")


def steps(video: Path) -> list[str]:
    """Every step of the video in its order, as its script has its chapters."""
    from lib.script import script_of
    cids = list(script_of(video).chapters) if [*video.glob("script/script-v*.md")] else []
    return ["01", "02", *(f"{n}-{c}" for c in cids for n in ("03", "04")), "05"]


def parts(step: str) -> tuple[str, str]:
    stage, _, cid = step.partition("-")
    return stage, cid


# ---------- the video's folder and its one file ----------

def with_folders(video: Path) -> Path:
    for d in ("source", "script", "style", "voice", "elements", "chapters", "edit/music", "edit/sfx", "renders", "publish"):
        (video / d).mkdir(parents=True, exist_ok=True)
    return video


def packed(video: Path) -> Path:
    """The video's one file, made again: all that its folder is built from."""
    out = video / f"{video.name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for f in dict.fromkeys(f for pattern in KEPT for f in sorted(video.glob(pattern)) if f.is_file()):
            z.write(f, Path(video.name) / f.relative_to(video))
    return out


def unpacked(given: str) -> str | Path:
    """A video as an opening names it. Its one file is unpacked into videos/, unless its folder is there and has gone as far; an older folder is
    kept beside it, under the version of its state."""
    if not zipfile.is_zipfile(file := Path(given).expanduser()):
        return given
    version = lambda text: int(re.search(r"^state_version:\s*(\d+)", text, flags=re.M)[1])
    with zipfile.ZipFile(file) as z:
        if not (state := next((n for n in z.namelist() if re.fullmatch(r"[\w-]+/00-state\.md", n)), None)):
            raise paths.Fail(f"{file} is no video's file: a close makes it, <video-id>.zip")
        video = paths.root() / "videos" / Path(state).parent
        if (video / "00-state.md").is_file():
            if (here := version((video / "00-state.md").read_text(encoding="utf-8"))) >= version(z.read(state).decode()):
                return video
            video.rename(video.with_name(f"{video.name}-{here}"))
        z.extractall(video.parent)
    if cids := " ".join(d.name for d in sorted(video.glob("chapters/C*")) if [*d.glob("chapter-v*.md")]):
        print(f"{video} is made again from its one file. Two commands build in it first what the work goes on from: vectors.py {video} {cids}, then act.py {video} {cids}. "
              f"The scenes of a chapter that was approved are rendered again before step 05: scene.py render\n")
    return with_folders(video)


# ---------- a stage's card ----------

def card(stage: str) -> Path:
    return next((paths.REPO / "stages").glob(f"{stage}-*/STAGE.md"))


def title(video: Path, step: str) -> str:
    from lib.script import script_of
    stage, cid = parts(step)
    said = card(stage).read_text(encoding="utf-8").splitlines()[0].partition(":")[2].strip()
    return f"{said} {cid} «{script_of(video).chapters.get(cid, '')}»" if cid else said


def document(name: str, sections: str = "", first: bool = True) -> str:
    """A file of the repository as an opening prints it. first: with what stands ahead of its sections."""
    text = (paths.REPO / name).read_text(encoding="utf-8")
    if name.endswith(".py"):
        return re.search(r'"""(.*?)"""', text, flags=re.S).group(1).strip()
    head, *found = re.split(r"^(?=## )", re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S), flags=re.M)
    return ((head if first else "") + "".join(p for p in found if not sections or p[3] in sections)).strip()


def refused(video: Path, stage: str) -> str:
    """learned.md, with what the tools wrote in it of this stage's programs alone, or nothing while it has no row."""
    kept = (video / "learned.md").read_text(encoding="utf-8").strip() if (video / "learned.md").is_file() else ""
    lines = [ln for ln in kept.splitlines() if not (m := re.match(r"\| (\w+Craft) \|", ln)) or m[1] in CRAFT[stage]]
    return "" if "\n".join(lines) in ("", record.HEAD.strip()) else "\n".join(lines)


# ---------- what a step starts from ----------

def heard(run, *args) -> tuple[bool, str]:
    """A tool's run inside this one: whether it passed, and what it printed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            passed = not run(*args)
        except Exception as e:      # one part that stops must not hide the others
            print(f"FAIL {'' if isinstance(e, paths.Fail) else type(e).__name__ + ': '}{e}")
            passed = False
    return passed, out.getvalue().strip()


def the_text(video: Path, _) -> str:
    return (video / "source" / "text.txt").read_text(encoding="utf-8-sig").strip()


def the_script(video: Path, _) -> str:
    from lib.script import script_of
    script = script_of(video)
    return "\n\n".join([f"العنوان: {script.title}", *(f"{cid}: {name}\n" + " ".join(line.text for line in script.of[cid]) for cid, name in script.chapters.items())])


def identity(video: Path) -> str:
    from lib.script import field, style_of
    text = style_of(video)
    return "\n".join(f"{x}: {field(text, x)}" for x in ("المشهد النموذج", "النمط المختار", "الهوية", "الكاميرا والحركة"))


def voiced(video: Path, cid: str) -> tuple[bool, str]:
    """A chapter's lines on the voice's times, taken in again when its files or the script are newer."""
    import voice_check
    from lib.chapters import voice_of
    from lib.script import script_of
    with contextlib.suppress(paths.Fail):
        lines, times = script_of(video).lines, voice_of(video, cid)["lines"]
        return True, "\n".join(f"{x} {t['start']:.2f}–{t['end']:.2f}: {lines[x].text}" for x, t in times.items())
    return heard(voice_check.check, video, cid)


def to_picture(video: Path, cid: str) -> str:
    """The style, the chapter's lines on the voice's times, the scenes before it, and the elements that the video has."""
    from lib import library
    from lib.script import field, plan_of, script_of
    cids = list(script_of(video).chapters)
    out = [identity(video), f"{cid}: {script_of(video).chapters[cid]}\n{voiced(video, cid)[1]}"]
    if cids.index(cid):
        with contextlib.suppress(paths.Fail):
            before = plan_of(video, cids[cids.index(cid) - 1])
            out.append("the scenes of the chapter before it:\n" + "\n".join(f"{s.id}: {field(s.card or '', 'ماذا نرى')}؛ {field(s.card or '', 'التكوين والعمق')}" for s in before.scenes))
    if made := [f"{name} ({of}): {row.said}؛ يتحرك وحده فيه: {row.moves}" for name, (of, row) in library.owners(video).items() if of != cid]:
        out.append("elements that other chapters made, «مكتبة»:\n" + "\n".join(made))
    return "\n\n".join(out)


def to_build(video: Path, cid: str) -> str:
    """Every scene of a chapter with its time, its texts and its elements, for its script."""
    from lib import chapters, library
    from lib.frame import SIZES
    from lib.script import field, plan_of, script_of
    plan, script, out = plan_of(video, cid), script_of(video), [identity(video)]
    for s in chapters.scenes(video, cid, plan):
        rows = [f"{s.id}, {s.length:.2f} s: " + " ".join(f"[{x} {s.times[x]['start']:.2f}] {script.lines[x].text}" for x in s.lines), f"    التحول: {field(plan.card(s.id), 'التحول')}"]
        rows += [f"    {t.id} «{t.text}», {t.size}, {SIZES[t.size][0]} px" for t in plan.texts.values() if t.scene == s.id]
        for e in plan.elements.values():
            if s.id in e.scenes:
                with contextlib.suppress(paths.Fail):
                    (w, h), said = library.size(library.image(video, e.name)), library.told(video, e.name)
                    rows.append(f"    {e.name} {w}×{h} px: {e.said}" + ("، من صورة هذا المشهد" if Path(said.get("file", "")).stem == s.id else "") + (f"، حركاته: {'، '.join(e.acts)}" if e.acts else ""))
        out.append("\n".join(rows))
    return "\n\n".join(out)


def to_move(video: Path, cid: str) -> str:
    """What the chapter's scenes are, how far each is, and their scripts as they are."""
    import scene
    from lib import chapters
    out = [to_build(video, cid)]
    for s in chapters.scenes(video, cid):
        if s.script.is_file():
            why = heard(lambda: print(scene.unlooked(s) or scene.rendered(s) or "rendered"))[1].removeprefix(f"{s.id}: ")
            out.append(f"{s.script.relative_to(video)} ({why}):\n{s.script.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(out)


def to_assemble(video: Path, _) -> str:
    """Where each chapter and scene starts on the video's time, its change, which says how it is joined to the one before, and the name of the sound
    file of every moment that has one."""
    import film
    from lib.frame import FPS
    from lib.script import field, plan_of, script_of, style_of
    scenes, _, starts = film.timeline(video)
    total, plans, asked = sum(s.frames for s in scenes.values()), {cid: plan_of(video, cid) for cid in starts}, film.wanted(scenes)
    out = [f"جو الموسيقى: {field(style_of(video), 'جو الموسيقى')}", f"the video: {total} frames, {total / FPS:.2f} s"]
    for cid, at in starts.items():
        out.append(f"\n{cid} from {at / FPS:.2f} s: {script_of(video).chapters[cid]}")
        for s in (s for s in scenes.values() if s.id[1:3] == cid[1:]):
            out.append(f"{s.id} from {s.start / FPS:.2f} s: {field(plans[cid].card(s.id), 'التحول')}")
            out += [f"    edit/sfx/{sid}-{t:g}.wav: {said}" for sid, t, said in asked if sid == s.id]
    return "\n".join(out)


STARTS = {"01": (("النص كما أرسله رافت", the_text),), "02": (("الاسكربت", the_script),), "03": (("الستايل، وأسطر الفصل على زمن الصوت، وما قبله", to_picture), None, None, ("مشاهد الفصل ومما يُصنع كل منها", to_build)),
          "04": (("مشاهد الفصل وسكربتاتها", to_move),), "05": (("المشاهد على زمن الفيديو", to_assemble),)}


def in_hand(video: Path, step: str) -> int:
    """Which of its jobs a step is at, as its files show it."""
    stage, cid = parts(step)
    if stage != "03" or not [*video.glob(f"chapters/{cid}/chapter-v*.md")]:
        return 0
    import chapter
    from lib import pictures
    from lib.script import plan_of
    plan = plan_of(video, cid)
    if not plan.elements and not heard(chapter.check, video, cid)[0]:
        return 0      # the ideas of the scenes, until each is whole
    if not plan.elements or not all(pictures.find(video / "chapters" / cid / "images", s.id) for s in plan.scenes):
        return 1      # every scene in one picture, then what it is made of
    return 2 if unmade(video, cid) else 3      # its elements, then the scenes composed of them


def unmade(video: Path, cid: str) -> list[str]:
    """The elements of a chapter that are not made as they are now."""
    import vectors
    from lib import library
    from lib.script import plan_of
    out = []
    for name, row in plan_of(video, cid).elements.items():
        try:
            if row.source == "drawn" and vectors.due(video, name):
                out.append(f"{name} is not drawn as its script is now: vectors.py {video} {cid}")
            elif row.source in ("scene", "made", "web") and library.due(video, cid, row):
                out.append(f"{name} is not made of its picture as it is now: images.py cut {video} {cid}")
            elif row.source == "library":
                library.image(video, name)
        except paths.Fail as e:
            out.append(str(e))
    return out


def reads(video: Path, step: str, job: int) -> tuple:
    stage, cid = parts(step)
    if stage == "03" and job == 2:
        from lib.script import plan_of
        with contextlib.suppress(paths.Fail):
            if any(e.source == "drawn" for e in plan_of(video, cid).elements.values()):
                return (*READS["03"][2], *DRAWN)
    return READS[stage][job]


def titled(name: str, sections: str = "") -> str:
    return f"{name} --help" if name.endswith(".py") else f"{name} {sections}".strip()


def told(video: Path, step: str, job: int, printed=()) -> list[tuple[str, str]]:
    """What a job reads, each under its title, but for what stands under one of these titles already."""
    out, had, (stage, cid) = [], {}, parts(step)
    for title_ in printed:
        name, _, sections = title_.partition(" ")
        had.setdefault(name, set()).update(re.findall(r"§\d", sections) or [""])
    for name, sections in reads(video, step, job):
        if name == START:
            label, begins = STARTS[stage][job]
            if label not in printed and (said := heard(lambda: print(begins(video, cid)))[1]):
                out.append((label, said))
        elif "" not in had.get(name, ()) and not (name.endswith("-template.md") and [*video.glob(MADE[stage][0].format(c=cid))]):      # once written, the file itself is shown
            if left := [x for x in sections.split() or [""] if x not in had.get(name, ())]:
                out.append((titled(name, " ".join(left)), document(name, " ".join(left), name not in had)))
    return out


def goes_on(video: Path) -> None:
    """What a command that ended a job of the step in hand prints: what the next job reads and was not printed since the opening."""
    kept = video / "open.md"
    if not (video / "00-state.md").is_file() or not kept.is_file():
        return
    step, before = State(video).step, kept.read_text(encoding="utf-8")
    if parts(step)[0] == "03":
        print(f"the video's one file, as it stands: {packed(video)}")      # its pictures may be made elsewhere, and the work wait for them
    if new_ := told(video, step, in_hand(video, step), re.findall(r"^═══ (.*)$", before, flags=re.M)):
        text = "\n\n".join([*(f"═══ {what}\n\n{x}" for what, x in new_), END]) + "\n"
        kept.write_text(f"{before}\n{text}", encoding="utf-8")
        print(f"\nthe next job goes on from this, to «{END}»; it is in {kept} too\n\n{text}", end="")


def opening(video: Path, state: State) -> int:
    """Prints all that the job in hand goes on from, and keeps it in open.md. Notes may touch any job, so they bring them all."""
    import tools_check
    step, (stage, cid) = state.step, parts(state.step)
    ok, tools = heard(tools_check.check, stage)
    shown = [(titled(p, s), document(p, s)) for p, s in (("WORKFLOW.md", "§3 §4 §7" if stage in CRAFT else "§3 §4"), (str(card(stage).relative_to(paths.REPO)), ""))]
    for job in [in_hand(video, step)] if state["step_status"] == "in_progress" else range(len(READS[stage])):
        shown += told(video, step, job, [what for what, _ in shown])
    if stage in CRAFT and (rows := refused(video, stage)):
        shown.append(("learned.md", rows))
    if not ok:
        shown.append(("tools", tools))
    for pattern in (p.format(c=cid) for p in MADE[stage]):
        if files := sorted((f for f in video.glob(pattern) if f.is_file()), key=lambda f: (paths.version(f), str(f))):
            written = files[-1].suffix in (".md", ".jsonl") and "S*" not in pattern
            shown.append((f"{files[-1].relative_to(video) if written else pattern}، كما هو الآن",
                          files[-1].read_text(encoding="utf-8").strip() if written else "  ".join(str(f.relative_to(video)) if "S*/" in pattern else f.name for f in files)))
    head = [f"# الخطوة {step}: {title(video, step)}، الإصدار v{state.version}", f"This answer ends with «{END}»; the whole of it is in {video / 'open.md'}"]
    text = "\n\n".join(["\n".join(head), *(f"═══ {what}\n\n{said}" for what, said in shown), END]) + "\n"
    (video / "open.md").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if ok else 1


# ---------- handing it over ----------

def said_all(fails: list[str]) -> int:
    print("\n".join(f"FAIL {f}" for f in fails))
    return 1 if fails else 0


def composed(video: Path, cid: str) -> int:
    """The chapter's elements and its scenes composed of them, and its board."""
    import scene
    from lib import chapters
    fails = unmade(video, cid) or [why for s in chapters.scenes(video, cid) if (why := scene.unlooked(s))]
    return said_all(fails)


def board(video: Path, cid: str, version: int) -> int:
    import scene
    return scene.board(video, cid, video / "chapters" / cid / f"board-v{version}.png")


def moving(video: Path, cid: str, version: int) -> int:
    """The chapter's scenes as they are rendered, with the preview of this version."""
    import scene
    from lib import chapters
    scenes, out = chapters.scenes(video, cid), video / "chapters" / cid / f"preview-v{version}.mp4"
    fails = [why for s in scenes if (why := scene.rendered(s))]
    if not fails and not (out.is_file() and out.stat().st_mtime >= max(s.movie.stat().st_mtime for s in scenes)):
        fails.append(f"no {out} of these scenes: scene.py render {video} {cid}")
    return said_all(fails)


def left_behind(video: Path, cid: str) -> int:
    """The chapter's scenes that are not as they were rendered. A movie that is only not here is made again before step 05."""
    import scene
    from lib import chapters
    return said_all([f"{s.id}: {why}" for s in chapters.scenes(video, cid) if (why := scene.changed(s))])


def assembled(video: Path, version: int) -> int:
    import json
    import film
    out, kept, fails = video / "renders" / f"film-v{version}.mp4", video / "renders" / "film.json", []
    said = json.loads(kept.read_text(encoding="utf-8")) if kept.is_file() else {}
    if not out.is_file() or (said.get("file"), said.get("of")) != (out.name, film.made_of(video)):
        fails.append(f"no {out} of the scenes and film.jsonl as they are now: film.py {video} --version {version}")
    elif not said.get("passed"):
        fails.append(f"{out.name} did not pass its check")
    if not (package := video / "publish" / f"package-v{version}.md").is_file():
        fails.append(f"no {package}")
    return said_all(fails)


def checks(video: Path, step: str, version: int, after: bool = False) -> list[tuple]:
    """The step's own checks, each a call that answers 0 when it passes. after: those that say whether a later change left an approved step behind."""
    import chapter
    import script_check
    import style
    stage, cid = parts(step)
    whole = {"01": [(script_check.check, video)], "02": [(style.check, video)], "03": [(chapter.check, video, cid), (composed, video, cid)], "04": [(left_behind, video, cid)], "05": [(assembled, video, version)]}
    if after:
        return whole[stage]
    return {"03": [*whole["03"], (board, video, cid, version)], "04": [(chapter.check, video, cid), (moving, video, cid, version)]}.get(stage, whole[stage])


def begun(video: Path, step: str) -> int:
    """The version at which a step that was not approved yet was left, for a change in an earlier one."""
    stage, cid = parts(step)
    folder, stem = WRITTEN.get(stage, ("chapters/{c}", "preview"))
    return max((paths.version(f) for f in (video / folder.format(c=cid)).glob(f"{stem}-v*") if f.suffix != ".zip"), default=1)


def voiceless(video: Path, step: str) -> str:
    """The chapter that a step starts from the voice of, while the voice is not there."""
    import voice_check
    stage, cid = parts(step)
    return cid if stage == "03" and not voice_check.given(video, cid) else ""


def behind(video: Path, state: State, step: str) -> str:
    """What a later change left behind in a step that was approved, or nothing."""
    return next((said for run_, *args in checks(video, step, state.approved(step), True) for ok, said in [heard(run_, *args)] if not ok), "")


def after(video: Path, state: State, step: str) -> str | None:
    """The step that opens after this one: the first past it that was not approved, or that is seen again after a change."""
    order = steps(video)
    return next((s for s in order[order.index(step) + 1:] if not state.approved(s) or parts(s)[0] != "03" and behind(video, state, s)), None)


def voiced_before(video: Path) -> list[str]:
    """The chapters whose words are not those that their voice was recorded for."""
    from lib.chapters import voice_of
    out = []
    for f in sorted((video / "voice").glob("C*.json")):
        try:
            voice_of(video, f.stem)
        except (paths.Fail, KeyError):
            out.append(f.stem)
    return out


def block(video: Path, state: State) -> str:
    """What the message that hands a step over ends with."""
    step, then = state.step, after(video, state, state.step)
    changed = [cid for cid in voiced_before(video) if step == "01"]
    voice = f"تغيّرت كلمات مسجّلة في {'، '.join(changed)}: أرسل صوتها الجديد وملف توقيتاته، لفصلها وحده أو للفيديو كله.\n\n" if changed else VOICE if step == "01" and state.version == 1 else f"ويبدأ {title(video, then)} من صوتك فيه: أرسل مع ردك ملفه وملف توقيتاته.\n\n" if then and voiceless(video, then) else ""
    gate = re.search(r"\*\*البوابة\*\*[^:\n]*:\s*(.*)", card(parts(step)[0]).read_text(encoding="utf-8"))[1]
    return (f"{voice}— انتهت الخطوة {step}: {title(video, step)}، الإصدار {state.version}.\nيُكمَل الفيديو من أي مكان بملف واحد: {video.name}.zip\n\n"
            f"ردّ بكلمة واحدة:\n• تعديل — واكتب ملاحظاتك بعدها في الرسالة نفسها\n• التالي — يعني اعتماد {gate.split('.')[0].strip()}، ثم: {title(video, then) if then else 'اكتمل الفيديو'}")


def close(video: Path, a) -> int:
    state, passed = State(video), True
    if a.step != state.step:
        raise paths.Fail(f"step {state.step} is the one in hand, not {a.step}: python3 tools/stage.py open {video} {a.step}")
    for run_, *args in checks(video, state.step, state.version):
        ok, said = heard(run_, *args)
        passed = passed and ok
        if shown := said if not ok else (m := re.search(r"^(open together|as before), .*", said, flags=re.M | re.S)) and m[0]:
            print(shown)
        if not ok:
            break      # what comes after it is made of it
    if not passed:
        print(f"step {state.step} is not handed over")
        return 1
    if state["step_status"] != "delivered":
        state["step_status"] = "delivered"
        state.write()
    print(f"to hand over with it: {packed(video)}\n\n{block(video, state)}")
    return 0


# ---------- the commands ----------

def begin(video: Path, state: State, step: str, version: int, status: str) -> int:
    """Opens a step in a version of its own, over a copy of the last one."""
    stage, cid = parts(step)
    if stage in WRITTEN and version > 1:
        folder, stem = video / WRITTEN[stage][0].format(c=cid), WRITTEN[stage][1]
        if [*folder.glob(f"{stem}-v*.md")] and not (new_ := folder / f"{stem}-v{version}.md").is_file():
            shutil.copyfile(paths.newest(folder, stem), new_)
    state.begin(step, version, status)
    return opening(video, state)


def open_(video: Path, a) -> int:
    state = State(video)
    status = state["step_status"]
    if a.step and a.step not in steps(video):
        raise paths.Fail(f"the steps of this video are {', '.join(steps(video))}")
    if a.step and (a.step != state.step or status == "delivered"):
        given = state.version if a.step == state.step else state.approved(a.step)      # the last version of it that Rafat saw
        return begin(video, state, a.step, given + 1, "changes_requested" if given else "in_progress")
    if status == "delivered":
        print("\n\n".join([document("WORKFLOW.md", "§4"), f"step {state.step} was handed over, and waits for Rafat's reply", block(video, state)]))
        return 0
    if status == "approved":
        return next_(video, a)
    return opening(video, state)


def next_(video: Path, a) -> int:
    state = State(video)
    if state["step_status"] not in ("delivered", "approved"):
        raise paths.Fail(f"step {state.step} is {state['step_status']}: python3 tools/stage.py close {video} {state.step} hands it over, and Rafat's reply approves it")
    if state["step_status"] == "delivered":
        state.approve()
    for step in steps(video):
        if not state.approved(step):
            if cid := voiceless(video, step):
                print(f"{cid} starts from Rafat's voice of it, and its files are not in {video / 'voice'}: {cid}.wav and {cid}.srt, or film.wav and film.srt of the whole video. "
                      "Ask him for them in a line, and when they come put them there, then this command again")
                return 0
            return begin(video, state, step, begun(video, step), "in_progress")
        wrong = behind(video, state, step)
        if wrong and parts(step)[0] == "03":      # scenes whose elements or times changed are composed again as they are written
            import scene
            passed, said = heard(scene.look, video, argparse.Namespace(names=[parts(step)[1]]))
            wrong = behind(video, state, step) and (wrong if passed else said)
        if wrong:
            if parts(step)[0] in ("04", "05"):      # Rafat sees it again as it comes out now
                return begin(video, state, step, state.approved(step) + 1, "in_progress")
            print(f"step {step} was approved, and a later change has left it behind:\n{wrong}\n"
                  f"what these lines name brings it up to date, then this command again. Where it takes a change in what was approved: python3 tools/stage.py open {video} {step}")
            return 1
    print("the video is approved; nothing is left to open")
    return 0


def new(video_id: str, text: Path) -> Path:
    """A new video's folder, with the text as Rafat sent it and its state; or the one that this text has already."""
    video = paths.root() / "videos" / video_id
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)+", video_id):
        raise paths.Fail(f"{video_id!r}: a video-id is the year, then two or three words in small Latin letters, with - between them")
    if not text.is_file():
        raise paths.Fail(f"no {text}")
    if (video / "00-state.md").exists():
        if (video / "source" / "text.txt").read_bytes() != text.read_bytes():
            raise paths.Fail(f"{video} is there already, from another text: a new video takes another name")
        return video
    shutil.copyfile(text, with_folders(video) / "source" / "text.txt")
    (video / "00-state.md").write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    State(video).begin("01", 1, "in_progress")
    return video


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new")
    p.add_argument("video_id", metavar="video-id")
    p.add_argument("text", type=Path)
    p.set_defaults(fn=open_, step=None)
    for name, fn in (("open", open_), ("close", close), ("next", next_)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn, step=None)
        if name != "next":
            p.add_argument("step", nargs=None if name == "close" else "?")
    a = ap.parse_args()
    video = new(a.video_id, a.text.expanduser()) if a.cmd == "new" else paths.video(unpacked(a.video) if a.cmd == "open" else a.video)
    return record.timed(video, f"stage.py {a.cmd}" + (f" {a.step}" if a.step else ""), a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
