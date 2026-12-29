"""Cutting a thing out of a picture: where it is, by its name through SAM 3, by the flat ground it stands on, or by an outline drawn by
hand; then its edge, soft where hair and cloth are soft, and without the colours of what was behind it.

SAM 3 is asked at Roboflow, which the picture is sent to, with the key in ROBOFLOW_API_KEY. The key is read when it is asked and is in no
file and no message."""
from __future__ import annotations

import base64
import http.client
import io
import json
import os
import re
import urllib.error
import urllib.request

import numpy as np
from PIL import Image, ImageDraw

from lib.paths import Fail

KEY = "ROBOFLOW_API_KEY"
SERVICE = "https://serverless.roboflow.com/sam3/concept_segment"
SENT = 1600        # px: the longer side of the picture that is sent
WORDS, WAIT = 16, 60      # one request takes no more words, and is waited for so many seconds
FLAT = 0.7         # of a picture's edge has its ground's colour, when the ground is one: a bust may leave it by one side


# ---------- where it is ----------

def key() -> str:
    return os.environ.get(KEY, "").strip()


def ask(im: Image.Image, words: list[str]) -> dict[str, list[list]]:
    """What SAM 3 finds in a picture for each word: each find as its outlines, the finds from left to right."""
    k = min(1, SENT / max(im.size))
    held, out = io.BytesIO(), {w: [] for w in words}
    im.convert("RGB").resize((round(im.width * k), round(im.height * k)), Image.LANCZOS).save(held, "JPEG", quality=95)
    for at in range(0, len(words), WORDS):
        body = {"id": "cut", "image": {"type": "base64", "value": base64.b64encode(held.getvalue()).decode()}, "format": "polygon",
                "prompts": [{"type": "text", "text": w} for w in words[at:at + WORDS]]}
        request = urllib.request.Request(SERVICE, json.dumps(body).encode(), {"Content-Type": "application/json", "Accept": "application/json",
                                                                              "User-Agent": "video-tools/1.0", "Authorization": f"Bearer {key()}"})
        try:
            with urllib.request.urlopen(request, timeout=WAIT) as answer:
                said = json.load(answer)
            for r in said["prompt_results"]:
                out[r["echo"]["text"]] += [[[[round(x / k, 1), round(y / k, 1)] for x, y in line] for line in p["masks"] if len(line) > 2] for p in r["predictions"]]
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
            why = e.reason if type(e) is urllib.error.URLError else e
            raise Fail(f"SAM 3 gave no answer: {type(why).__name__} {getattr(why, 'code', None) or getattr(why, 'errno', None) or ''}".rstrip()) from None
    left = lambda find: min(x for line in find for x, _ in line)
    return {w: sorted(filter(None, finds), key=left) for w, finds in out.items()}


def chosen(finds: dict[str, list], word: str) -> list | None:
    """The outlines of what a row names: of «man» all that was found, of «man 2» the second from the left."""
    name, number = split(word)
    got = finds.get(name, [])
    return [line for find in got for line in find] or None if number is None else got[number - 1] if number <= len(got) else None


def split(word: str) -> tuple[str, int | None]:
    m = re.fullmatch(r"(.*\S)\s+(\d+)", word)
    return (m[1], int(m[2])) if m else (word, None)


def outline(text: str) -> list[list[float]]:
    """An outline as it is written by hand: "x,y x,y x,y"."""
    points = [[float(v) for v in p.split(",")] for p in text.split()] if re.fullmatch(r"\s*(-?[\d.]+,-?[\d.]+\s*)+", text) else []
    if len(points) < 3:
        raise Fail(f'{text!r} is no outline: "x,y x,y x,y …", three points or more')
    return points


def mask(size: tuple[int, int], outlines: list, without: list = ()) -> np.ndarray:
    """How much of every pixel lies in the outlines. What reaches a side of the picture goes on past it."""
    im = Image.new("L", (size[0] * 2, size[1] * 2))
    past = lambda v, end: -9 if v < 3 else end + 9 if v > end - 4 else v
    for lines, v in ((outlines, 255), (without, 0)):
        for line in lines:
            ImageDraw.Draw(im).polygon([(past(x, size[0]) * 2, past(y, size[1]) * 2) for x, y in line], fill=v)
    return np.asarray(im.resize(size, Image.BOX), np.float32) / 255


# ---------- its edge ----------

def box(a: np.ndarray, r: int) -> np.ndarray:
    """The mean of the square of r px around every pixel."""
    for axis in (0, 1):
        pad = [(r + 1, r) if k == axis else (0, 0) for k in range(a.ndim)]
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis, dtype=np.float64)
        n = c.shape[axis]
        a = ((np.take(c, range(2 * r + 1, n), axis) - np.take(c, range(n - 2 * r - 1), axis)) / (2 * r + 1)).astype(np.float32)
    return a


def spread(rgb: np.ndarray, known: np.ndarray) -> np.ndarray:
    """The colours of the known pixels carried on over all the others, the nearest first."""
    steps, c, w = [], (rgb * known[..., None]).astype(np.float32), known.astype(np.float32)
    even = lambda a: np.pad(a, [(0, a.shape[0] % 2), (0, a.shape[1] % 2)] + [(0, 0)] * (a.ndim - 2))
    half = lambda a: (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4
    while min(w.shape) > 1 and w.min() < 1:
        steps.append((c, w))
        c, w = half(even(c)), half(even(w))
    out = c / np.maximum(w, 1e-6)[..., None]
    for c, w in reversed(steps):
        up = box(np.repeat(np.repeat(out, 2, 0), 2, 1)[: w.shape[0], : w.shape[1]], 1)
        much = np.minimum(8 * w, 1)[..., None]      # what is known nearby holds over what is known farther off
        out = c / np.maximum(w, 1e-6)[..., None] * much + up * (1 - much)
    return out


def guided(rgb: np.ndarray, p: np.ndarray, r: int, eps: float = 1e-5) -> np.ndarray:
    """A mask bent to the edges of its picture (a guided filter in colour)."""
    mean, mp = box(rgb, r), box(p, r)
    cov = box(rgb * p[..., None], r) - mean * mp[..., None]
    var = box((rgb[..., :, None] * rgb[..., None, :]).reshape(*p.shape, 9), r).reshape(*p.shape, 3, 3) - mean[..., :, None] * mean[..., None, :]
    a = np.linalg.solve(var + eps * np.eye(3, dtype=np.float32), cov[..., None])[..., 0].astype(np.float32)
    b = mp - (a * mean).sum(-1)
    return (box(a, r) * rgb).sum(-1) + box(b, r)


def ground(rgb: np.ndarray) -> tuple[np.ndarray, float]:
    """The colour that most of a picture's edge has, and how much of the edge has it: none when it is no pure green or blue."""
    edge = np.concatenate([rgb[:4].reshape(-1, 3), rgb[-4:].reshape(-1, 3), rgb[:, :4].reshape(-1, 3), rgb[:, -4:].reshape(-1, 3)])
    colour = np.median(edge, 0)
    pure = np.sort(colour)[-1] - np.sort(colour)[-2] > 0.25
    return colour, float((np.abs(edge - colour).max(1) < 0.1).mean()) if pure else 0.0


def off_ground(rgb: np.ndarray, colour: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How much of every pixel is the thing, on a ground of one pure colour, and its own colour without the ground's."""
    k, others = int(colour.argmax()), [c for c in range(3) if c != int(colour.argmax())]
    most = lambda a: a[..., others].max(-1)
    alpha = 1 - np.clip((rgb[..., k] - most(rgb)) / (colour[k] - most(colour)), 0, 1)
    alpha = np.clip((alpha - 0.06) / 0.88, 0, 1).astype(np.float32)
    own = np.clip((rgb - (1 - alpha[..., None]) * colour) / np.maximum(alpha, 0.05)[..., None], 0, 1)
    own[..., k] = np.minimum(own[..., k], most(own))
    return alpha, own


def cut(im: Image.Image, at: np.ndarray | None, edge: int = 0, hair: tuple | None = None) -> tuple[Image.Image, tuple]:
    """A thing out of its picture, and where it was in it. at: its mask, or None for all that stands on a ground of one colour. edge: how
    many px on each side of its outline may be partly it. hair: where its edge is known already, and how much of every pixel there is it."""
    whole = np.asarray(im.convert("RGB"), np.float32) / 255
    if at is not None:
        ys, xs = np.nonzero((at > 0.5) | hair[0] if hair else at > 0.5)
        if not len(ys):
            raise Fail("its outline holds nothing")
        r = edge or max(2, round(0.005 * max(np.ptp(ys), np.ptp(xs))))
        pad = 4 * r
        y0, y1, x0, x1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, im.height), max(xs.min() - pad, 0), min(xs.max() + pad + 1, im.width)
        rgb, m = whole[y0:y1, x0:x1], at[y0:y1, x0:x1]
        near = box(m, r)
        alpha = np.where(near > 0.999, 1, np.where(near < 0.001, 0, np.clip((guided(rgb, m, 2 * r) - 0.15) / 0.7, 0, 1))).astype(np.float32)
        if hair:
            alpha = np.where(hair[0][y0:y1, x0:x1], hair[1][y0:y1, x0:x1], alpha)
        own = np.where((alpha > 0.98)[..., None], rgb, spread(rgb, box((alpha > 0.98).astype(np.float32), 1) > 0.99))      # an edge has no colour of what was behind it
    else:
        colour, share = ground(whole)
        if share < FLAT:
            raise Fail("its ground is not one flat green or blue")
        y0 = x0 = 0
        alpha, own = off_ground(whole, colour)
    out = Image.fromarray(np.dstack([own.clip(0, 1) * 255, alpha * 255]).round().astype(np.uint8), "RGBA")
    if not (inner := out.getchannel("A").point(lambda v: 255 if v > 6 else 0).getbbox()):
        raise Fail("nothing of it is left")
    return out.crop(inner), (int(x0 + inner[0]), int(y0 + inner[1]), int(x0 + inner[2]), int(y0 + inner[3]))
