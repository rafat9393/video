"""The frame, and what the rules set for the text on it (rules/ARABIC-TEXT.md)."""
from __future__ import annotations

W, H, FPS = 1920, 1080, 30
SAFE = (96, 54, 1824, 1026)      # where text may stand: x0, y0, x1, y1
CONTRAST = 4.5
# token -> (px at 1920×1080, line height). t-title takes the title typeface of the video, the others Readex Pro at this weight
SIZES = {"t-title": (150, 1.25), "t-name": (84, 1.3), "t-body": (60, 1.4), "t-label": (44, 1.4)}
WEIGHTS = {"t-name": 600, "t-body": 500, "t-label": 500}
ZOOM = 2000      # px: how far the camera is, at rest, from depth 0. What is d behind it is seen at ZOOM / (ZOOM + d) of its size


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def light(c):
    """The relative luminance of colours, 0–255 in their last axis."""
    import numpy as np
    c = np.asarray(c, np.float64) / 255
    return np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ np.array([0.2126, 0.7152, 0.0722])


def contrast(a, b):
    """The contrast of the colours of two pictures, pixel by pixel."""
    import numpy as np
    x, y = light(a), light(b)
    return (np.maximum(x, y) + 0.05) / (np.minimum(x, y) + 0.05)
