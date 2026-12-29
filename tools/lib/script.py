"""The script and a chapter's plan as the tools read them (the templates in stages/)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from lib.paths import Fail, newest

LINE = re.compile(r"L\d{2}-\d{2}")
CHAPTER = re.compile(r"C\d{2}")
SCENE = re.compile(r"S\d{2}-\d{2}")
TEXT = re.compile(r"T\d{2}-\d{2}")
NAME = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"      # an element's name, or an act's
SCENE_FIELDS = ("ماذا نرى", "التحول", "التكوين والعمق")
KINDS = {"خلفية": "background", "شيء": "thing"}
SOURCES = {"مشهد": "scene", "مولدة": "made", "ويب": "web", "رسم": "drawn", "مكتبة": "library"}
NOTHING = "لا شيء"


def western(s: str) -> str:
    return s.translate({**{0x0660 + i: str(i) for i in range(10)}, **{0x06F0 + i: str(i) for i in range(10)}})


def norm_word(w: str) -> str:
    """A word as it is compared: without marks, with one form of alef, ya and ta marbuta, and without a joined و or ف."""
    w = re.sub("[\u064b-\u0652\u0670\u0640]", "", w)
    w = re.sub("[أإآٱ]", "ا", w).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    w = re.sub(r"[^\w]", "", western(w))
    return w[1:] if len(w) > 3 and w[0] in "وف" else w


def words(text: str) -> list[str]:
    return [w for w in map(norm_word, text.split()) if w]


def count_words(text: str) -> int:
    return sum(1 for x in text.split() if re.search(r"\w", x))


def written(text: str) -> str:
    """A text as the screen writes it, whatever the plan has: no harakat or tanween, digits 0–9, and in Arabic its own punctuation."""
    text = western(re.sub("[\u064b-\u0650\u0652\u0670]", "", text))
    if re.search("[\u0600-\u06ff]", text):
        text = re.sub(r'"([^"]*)"', r"«\1»", re.sub(r"(?<!\d),|,(?!\d)", "،", text)).replace(";", "؛").replace("?", "؟")
    return text


def cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def table(text: str) -> list[list[str]]:
    """The rows of every table in a text."""
    return [cells(r) for r in text.splitlines() if r.strip().startswith("|")]


def field(text: str, label: str) -> str | None:
    """The text after the colon of a «**label** (hint): text» line, or None when there is no such line."""
    m = re.search(r"^\s*(?:-\s*)?\*\*" + re.escape(label) + r"\*\*[^:\n]*:[ \t]*(.*)$", text, flags=re.M)
    return m.group(1).strip() if m else None


def filled(value: str | None, least: int = 3) -> bool:
    return value is not None and len(words(re.sub(r"<[^>]*>", "", value))) >= least


def latin(cell: str) -> list[str]:
    """The names in a cell, as they are written."""
    return [x.strip(".-") for x in re.findall(r"[\w.-]*[A-Za-z][\w.-]*", cell)]


def expand(spec: str, order: list[str]) -> list[str] | None:
    """The lines that a cell names: L01-01..L01-03, L01-05."""
    out = []
    for part in filter(None, map(str.strip, re.split("[,،]", spec))):
        a, dots, b = (x.strip() for x in part.partition(".."))
        if not dots:
            out.append(part)
        elif a not in order or b not in order or order.index(a) > order.index(b):
            return None
        else:
            out += order[order.index(a):order.index(b) + 1]
    return out


# ---------- the script ----------

@dataclass
class Line:
    id: str
    text: str
    type: str = ""
    whole: bool = True      # its row has every cell


class Script:
    """script-v<k>.md: the chapters of «## 3. الاسكربت», each a heading «### C01: title» over the table of its lines."""

    def __init__(self, path: Path):
        self.path, self.text = path, path.read_text(encoding="utf-8")
        body = re.search(r"^##\s*3\s*\.\s*الاسكربت.*?$(.*?)(?=^##\s|\Z)", self.text, flags=re.M | re.S)
        if not body:
            raise Fail(f"no «## 3. الاسكربت» heading in {path}: the script's lines are read from that section alone")
        parts = re.split(r"^###\s*(C\d{2})\s*:\s*(.*)$", body[1], flags=re.M)
        self.chapters: dict[str, str] = dict(zip(parts[1::3], (t.strip() for t in parts[2::3])))
        self.of: dict[str, list[Line]] = {cid: [Line(c[0], c[1] if len(c) > 1 else "", c[2] if len(c) > 2 else "", len(c) > 2)
                                                for c in table(rows) if re.fullmatch(r"L[\d-]+", c[0])] for cid, rows in zip(parts[1::3], parts[3::3])}
        self.rows = [line for lines in self.of.values() for line in lines]
        self.lines = {r.id: r for r in self.rows if r.whole}
        self.title = field(self.text, "عنوان الفيديو") or ""
        said = re.findall(r"^[-*]\s*أسماء وعناوين\s*:(.*)$", self.text, flags=re.M)
        self.names = [x.strip() for s in said for x in re.split("[؛;]", s) if x.strip() and "<" not in x]

    def order(self, cid: str) -> list[str]:
        return [line.id for line in self.of.get(cid, []) if line.whole]


def script_of(video: Path) -> Script:
    return Script(newest(video / "script", "script"))


# ---------- a chapter's plan ----------

@dataclass
class SceneRow:
    """A row of the scene table, and the card under «### S01-01: …»."""
    id: str
    lines: list[str] | None      # None: a range that does not run forward through the chapter
    said: str
    card: str | None = None


@dataclass
class Words:
    """A row of «النص على الشاشة»."""
    id: str
    text: str
    size: str
    scene: str


@dataclass
class ElementRow:
    """A row of «العناصر»."""
    name: str
    said: str
    kind: str
    source: str
    word: str
    scenes: list[str]
    seen: int      # px of the frame that its longer side takes when it is seen largest
    acts: list[str]
    moves: str


class Plan:
    """chapters/C01/chapter-v<k>.md: the chapter's scenes with their cards, its texts, and the elements that its scenes are made of."""

    def __init__(self, path: Path, order: list[str]):
        self.path, self.text = path, path.read_text(encoding="utf-8")
        parts = re.split(r"^###\s+(S\d{2}-\d{2})\b.*$", self.text, flags=re.M)
        self.head = parts[0]
        cards = {sid: re.split(r"^#{1,2}\s", body, maxsplit=1, flags=re.M)[0] for sid, body in zip(parts[1::2], parts[2::2])}
        self.scenes: list[SceneRow] = []
        self.texts: dict[str, Words] = {}
        self.elements: dict[str, ElementRow] = {}
        self.twice: list[str] = []
        for c in table(self.text):
            if SCENE.fullmatch(c[0]):
                said = next((x for x in c[1:] if LINE.match(x)), "")
                self.scenes.append(SceneRow(c[0], expand(said, order), said, cards.get(c[0])))
            elif TEXT.fullmatch(c[0]):
                self.twice += [c[0]] if c[0] in self.texts else []
                self.texts[c[0]] = Words(c[0], written(c[1]), *(x.strip("` ") for x in (c[2:4] + ["", ""])[:2]))
            elif len(c) >= 8 and c[2] in KINDS:
                name = c[0].strip("` ")
                self.twice += [name] if name in self.elements else []
                self.elements[name] = ElementRow(name, c[1], KINDS[c[2]], SOURCES.get(c[3], ""), c[4].strip("` "), SCENE.findall(c[5]),
                                                 int((re.findall(r"\d+", western(c[6])) or [0])[0]), [] if NOTHING in c[7] else latin(c[7]), c[7])

    def card(self, sid: str) -> str:
        """A scene's card with its heading, without what the template says beside each of its fields."""
        m = re.search(rf"^###\s+{sid}\b.*?(?=^#{{1,3}}\s|\Z)", self.text, flags=re.M | re.S)
        return re.sub(r"^(\s*-\s*\*\*[^*\n]+\*\*)\s*\([^)\n]*\):", r"\1:", m.group(0).strip(), flags=re.M) if m else ""


def plan_of(video: Path, cid: str) -> Plan:
    """The newest plan of a chapter, over the newest script."""
    return Plan(newest(video / "chapters" / cid, "chapter"), script_of(video).order(cid))


def style_of(video: Path) -> str:
    return newest(video / "style", "style").read_text(encoding="utf-8")


def colour(text: str, label: str) -> str:
    """A colour that the style names."""
    m = re.search(r"#[0-9A-Fa-f]{6}\b", field(text, label) or "")
    if not m:
        raise Fail(f"the style names no #rrggbb in «{label}»")
    return m[0]
