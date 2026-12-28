"""Moving pictures and sound by the numbers: a chapter's preview, and the video that leaves FilmCraft."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from lib.frame import FPS, H, W
from lib.paths import Fail

LOUDNESS, PEAK = -14, -1      # LUFS ±1, and the highest true peak in dBTP


def _tool(argv: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True)
    except OSError as e:
        raise Fail(f"{argv[0]} did not start: {e}") from e


def probe(path: Path) -> dict:
    said = _tool(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)])
    if said.returncode:
        raise Fail(f"ffprobe cannot read {path}: {said.stderr.strip()[-300:]}")
    return json.loads(said.stdout)


def duration(path: Path) -> float:
    try:
        return float(probe(path)["format"]["duration"])
    except (KeyError, ValueError) as e:
        raise Fail(f"{path} has no length that ffprobe can read: WAV, MP3 and M4A do") from e


def frames(path: Path) -> int:
    """How many frames a scene's movie has."""
    v = next((s for s in probe(path)["streams"] if s["codec_type"] == "video"), {})
    return int(v.get("nb_frames") or round(float(v.get("duration", 0)) * FPS))


def loudest(path: Path) -> float:
    """The second at which a sound first comes within 1 dB of its loudest twentieth of a second."""
    import numpy as np
    heard = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "2", "-ar", "8000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    power = (np.pad(heard, (0, -len(heard) % 800)).reshape(-1, 800) ** 2).mean(axis=1)
    return int((power >= power.max(initial=0) * 10 ** -0.1).argmax()) / 20 if len(power) else 0.0


def preview(movies: list[Path], out: Path, sound: Path, start: float, length: float) -> None:
    """The scenes of a chapter one after another with the voice under them, for its gate. The video itself is assembled in FilmCraft alone."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", dir=out.parent, encoding="utf-8") as listed:
        listed.write("".join(f"file '{m.resolve()}'\n" for m in movies))
        listed.flush()
        said = _tool(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listed.name, "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(sound),
                      "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", str(out)])
    if said.returncode:
        raise Fail(f"ffmpeg made no preview: {said.stderr.strip()[-400:]}")


def stills(movie: Path, seconds: list[float], wide: int) -> list:
    """Frames of a movie at these seconds."""
    from PIL import Image
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(seconds):
            png = Path(tmp) / f"{i}.png"
            _tool(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(movie), "-frames:v", "1", "-vf", f"scale={wide}:-2", str(png)])
            if png.is_file():
                with Image.open(png) as im:
                    out.append((t, im.convert("RGB")))
    return out


# ---------- the video ----------

def loudness(path: Path) -> tuple[float | None, float | None]:
    said = _tool(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    last = lambda pattern: next((float(x) for x in reversed(re.findall(pattern, said))), None)
    return last(r"I:\s+(-?\d+(?:\.\d+)?) LUFS"), last(r"Peak:\s+(-?\d+(?:\.\d+)?) dBFS")


def unlike(film: Path, length: float) -> list[str]:
    """What an exported file is not and a finished video is, its length among it."""
    info = probe(film)
    kinds = {s["codec_type"]: s for s in reversed(info["streams"])}
    v, au, got = kinds.get("video"), kinds.get("audio"), float(info["format"].get("duration", 0))
    if not v or not au:
        raise Fail(f"{film} holds no {'sound' if v else 'picture'}")
    num, den = (int(x) for x in v.get("r_frame_rate", "0/1").split("/"))
    lufs, peak = loudness(film)
    wants = [("size", f"{v.get('width')}×{v.get('height')}", f"{W}×{H}", (v.get("width"), v.get("height")) == (W, H)),
             ("frame rate", f"{num / (den or 1):.3f}", f"{FPS}", abs(num / (den or 1) - FPS) <= 0.01),
             ("length", f"{got:.2f} s", f"{length:.2f} s, the voice's", abs(got - length) <= 0.2),
             ("codec", v.get("codec_name"), "h264", v.get("codec_name") == "h264"),
             ("pixel format", v.get("pix_fmt"), "yuv420p", v.get("pix_fmt") == "yuv420p"),
             ("audio codec", au.get("codec_name"), "aac", au.get("codec_name") == "aac"),
             ("loudness", f"{lufs} LUFS", f"{LOUDNESS} ±1", lufs is not None and abs(lufs - LOUDNESS) <= 1),
             ("true peak", f"{peak} dBTP", f"{PEAK} at most", peak is not None and peak <= PEAK)]
    print(f"{film.name}: " + ", ".join(f"{what} {has}" for what, has, *_ in wants))
    return [f"{what}: {has}, the video has {want}" for what, has, want, ok in wants if not ok]
