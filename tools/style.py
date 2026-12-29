#!/usr/bin/env python3
"""The general style of the video, style/style-v<k>.md, and the boards that it is chosen on (stage 02).

  python3 tools/style.py <video>

The looks, as they are given (png, jpg or webp): style/look-1 … style/look-4. It draws style/looks-v<k>.png, the four side by side; and once the
file names one of them, style/board-v<k>.png: that one large, with the video's title in every title typeface, and the sizes of the text in the
style's own.

FAIL (exit 1): a look that is not there; a field of the file without its value; a typeface that is not one of those installed; a colour of the
text that does not stand out from the look it was chosen on (4.5:1) anywhere wide enough for the title.
"""
from __future__ import annotations

import argparse

from lib import paths, record

ASKED = "هل كل منها كولاج من عناصر مقصوصة في طبقات، لا لقطة من فيلم؟ وأيها يحمل موضوع الفيديو كله لا مشهده وحده؟ وهل يختلف كل منها عن الآخر فعلًا في تكوينه وألوانه وضوئه؟"
FIELDS = {"المشهد النموذج": 1, "الهوية": 6, "خط العناوين": 0, "لون النص": 0, "لون التمييز": 0, "الكاميرا والحركة": 3, "جو الموسيقى": 2}


def check(video) -> int:
    from PIL import Image
    from lib import cards, pictures, sheets
    from lib.frame import CONTRAST, H, SIZES, W, contrast, rgb
    from lib.script import colour, field, filled, script_of
    file, folder = paths.newest(video / "style", "style"), video / "style"
    text, version, fails, seen = file.read_text(encoding="utf-8"), paths.version(file), [], []
    pictures.lighter(folder)
    looks = {n: pictures.find(folder, f"look-{n}") for n in range(1, 5)}
    fails += [f"look-{n}: no picture in {folder}" for n, f in looks.items() if not f]
    looks = {n: pictures.framed(pictures.read(f)) for n, f in looks.items() if f}
    if looks:
        seen.append(sheets.saved(sheets.grid([sheets.Tile(sheets.small(im, 900), f"look-{n}") for n, im in looks.items()], 2), folder / f"looks-v{version}.png"))
    fails += [f"«{name}» is empty" for name, least in FIELDS.items() if not filled(field(text, name), least) or not field(text, name) or "<" in field(text, name)]
    one = next((n for n in looks if f"look-{n}" in (field(text, "النمط المختار") or "")), None)
    if len(looks) == 4 and not one:
        fails.append("«النمط المختار» names none of look-1 … look-4")
    if one and not fails:
        face, title = field(text, "خط العناوين").strip("` "), script_of(video).title
        ink, accent = colour(text, "لون النص"), colour(text, "لون التمييز")
        if face not in cards.TITLES:
            raise paths.Fail(f"«خط العناوين» is {face!r}, not one of {', '.join(cards.TITLES)}")
        im = looks[one]
        tiny = im.resize((W // 40, H // 40), Image.BOX)      # the look in patches of 40 px
        for what, c in (("لون النص", ink), ("لون التمييز", accent)):
            stands = (contrast(tiny, rgb(c)) >= CONTRAST).mean()
            if stands < 0.15:
                fails.append(f"«{what}» {c} stands out from {stands:.0%} of look-{one}: text needs a calm area where it does")
        rows = [sheets.small(im, 1500)]
        faces = []
        for name in cards.TITLES:
            c = cards.card(title, "t-title", name, ink, accent, 0.5)
            ground = Image.new("RGB", (740, 130), "#%02x%02x%02x" % tiny.resize((1, 1), Image.BOX).getpixel((0, 0)))
            k = min(1, 700 / c.width, 110 / c.height)
            c = c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.LANCZOS)
            ground.paste(c, ((740 - c.width) // 2, (130 - c.height) // 2), c)
            faces.append(sheets.Tile(ground, name + ("، المختار" if name == face else "")))
        rows.append(sheets.grid(faces, 2, 6))
        seen.append(sheets.saved(sheets.stack(rows), folder / f"board-v{version}.png"))
        print("the sizes of the text on the frame, in px: " + ", ".join(f"{size} {px}" for size, (px, _) in SIZES.items()))
    if seen:
        sheets.together("the style", seen, ASKED)
    print("\n".join(f"FAIL {f}" for f in fails) or "the style is whole")
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    video = paths.video(ap.parse_args().video)
    return record.timed(video, "style.py", check, video)


if __name__ == "__main__":
    paths.main(run)
