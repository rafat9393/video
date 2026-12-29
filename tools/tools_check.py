#!/usr/bin/env python3
"""Every tool the video is made with, checked by a real call after an install, and by stage.py when it opens a step.

  python3 tools/tools_check.py                 # all of them
  python3 tools/tools_check.py --stage 04      # what stage 04 needs

The Craft programs answer with their pinned version and start their server; Pillow joins Arabic letters; CairoSVG draws; the fonts are the pinned files; ffmpeg and
ffprobe run.
FAIL (exit 1): one of them is missing or is not the pinned one, so the stage stops: bash tools/install_tools.sh.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from lib import paths

STAGES = {"01": ["python"], "02": ["python", "pillow", "cairosvg", "fonts"], "03": ["python", "pillow", "cairosvg", "fonts", "ffmpeg", "vectorcraft", "effectcraft"],
          "04": ["python", "pillow", "cairosvg", "fonts", "ffmpeg", "vectorcraft", "anicraft", "effectcraft"], "05": ["python", "pillow", "ffmpeg", "filmcraft"]}


def first_line(*argv: str) -> str:
    try:
        ran = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise paths.Fail(f"{argv[0]}: {e}") from e
    if ran.returncode:
        raise paths.Fail(f"{' '.join(argv)}: {ran.stderr.strip()[:200]}")
    return (ran.stdout.splitlines() or [""])[0]


def pinned(package: str, found: str, name: str) -> str:
    want = paths.pins()[name]
    if found != want:
        raise paths.Fail(f"{package} {found}, not the pinned {want}")
    return f"{package} {found}"


def python() -> str:
    if sys.version_info < (3, 12) or Path(sys.prefix).resolve() != (paths.root() / "tools" / "venv").resolve():
        raise paths.Fail(f"the tools' own Python is not in {paths.root() / 'tools' / 'venv'}")
    return sys.version.split()[0]


def pillow() -> str:
    import numpy
    import PIL
    from PIL import features
    if not features.check("raqm"):
        raise paths.Fail("Pillow without libraqm: Arabic would come out unjoined")
    return f"{pinned('Pillow', PIL.__version__, 'PILLOW_VERSION')} with raqm, {pinned('numpy', numpy.__version__, 'NUMPY_VERSION')}"


def cairosvg() -> str:
    try:
        import cairosvg as it
        it.svg2png(bytestring=b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><path d="M0 0H4V4Z"/></svg>')
    except OSError as e:
        raise paths.Fail(f"cairosvg finds no cairo library: apt-get install -y libcairo2 ({e})") from e
    return pinned("CairoSVG", it.__version__, "CAIROSVG_VERSION")


def fonts() -> str:
    from lib.cards import PLAIN, TITLES, font_file
    font_file(*PLAIN)
    return "; ".join(f"{name}: {font_file(file, sha).name}" for name, (file, sha, _) in TITLES.items())


def craft(name: str) -> str:
    from lib.mcp import Session
    exe = paths.program(name)
    said = pinned(name, first_line(exe, "--version").split()[-1], f"{name.upper()}_VERSION")
    with tempfile.TemporaryDirectory() as tmp:
        roots = ["--automation-read-root", tmp, "--automation-write-root", tmp]
        session = Session([exe, "mcp", *{"vectorcraft": ["--headless", *roots], "anicraft": roots}.get(name, [])], 120)
        try:
            return f"{said}, its server answers with {len(session.tools())} tools"
        finally:
            session.close()


def ffmpeg() -> str:
    return "; ".join(first_line(x, "-version").split(" Copyright")[0] for x in ("ffmpeg", "ffprobe"))


CHECKS = {"python": python, "pillow": pillow, "cairosvg": cairosvg, "fonts": fonts, "ffmpeg": ffmpeg, **{name: lambda name=name: craft(name) for name in ("vectorcraft", "anicraft", "effectcraft", "filmcraft")}}


def check(stage: str | None = None) -> int:
    fails = 0
    for name in STAGES.get(stage, CHECKS):
        try:
            print(f"ok {name}: {CHECKS[name]()}")
        except (paths.Fail, ImportError) as e:
            print(f"FAIL {name}: {e}")
            fails += 1
    print(f"Result: {'FAIL' if fails else 'PASS'} ({fails} fail)" + (": bash tools/install_tools.sh" if fails else ""))
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=sorted(STAGES))
    return check(ap.parse_args().stage)


if __name__ == "__main__":
    paths.main(run)
