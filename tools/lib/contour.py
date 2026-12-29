"""The outlines of areas of pixels as smooth curves, broken at their corners alone."""
from __future__ import annotations

from typing import NamedTuple

import numpy as np

STEP = 6.0         # px: about how long one curve is
CORNER = 60        # degrees: a turn this sharp is a corner


def loops(inside: np.ndarray, reach: np.ndarray) -> list[np.ndarray]:
    """The closed lines around an area, holes the other way round, a point for every pixel's edge they pass. reach holds, for the edge
    above, right of, below and left of every pixel, how far towards the next pixel's middle the area goes (0 to 1)."""
    m = np.pad(inside, 1)
    h, w = m.shape
    starts, ends, points, pixels = [], [], [], []
    # each edge runs with the area on its right: along the top, down the right, back along the bottom, up the left
    for side, (dy, dx, y0, x0, y1, x1) in enumerate(((-1, 0, 0, 0, 0, 1), (0, 1, 0, 1, 1, 1), (1, 0, 1, 1, 1, 0), (0, -1, 1, 0, 0, 0))):
        y, x = np.nonzero(m & ~np.roll(m, (-dy, -dx), (0, 1)))
        far = reach[side][y - 1, x - 1]
        starts.append((y + y0) * (w + 1) + x + x0)
        ends.append((y + y1) * (w + 1) + x + x1)
        points.append(np.stack([x - 0.5 + dx * far, y - 0.5 + dy * far], 1))
        pixels.append(y * w + x)
    start, end, at, pixel = map(np.concatenate, (starts, ends, points, pixels))
    order = np.argsort(start, kind="stable")
    first = np.searchsorted(start[order], end)
    after = order[first]
    other = order[np.minimum(first + 1, len(order) - 1)]
    after = np.where((start[other] == end) & (pixel[other] == pixel), other, after).tolist()      # two areas that touch at a corner stay two
    seen, out = bytearray(len(start)), []
    for i in range(len(after)):
        loop = []
        while not seen[i]:
            seen[i] = 1
            loop.append(i)
            i = after[i]
        if loop:
            out.append(at[loop])
    return out


class Edges(NamedTuple):
    """Every side of a pixel that parts two areas, once for each of the two."""
    corner: np.ndarray      # where it starts, a corner of the pixels, numbered row by row
    at: np.ndarray          # its pixel: x, y
    way: np.ndarray         # and which way the other area lies
    own: np.ndarray         # its area
    beside: np.ndarray      # the other, -1 for none
    after: np.ndarray       # the one that the outline goes on with


def edges(own: np.ndarray) -> Edges:
    """The outlines of all areas at once, each with its area on its right, holes the other way round. own is -1 where there is none."""
    m, found = np.pad(own, 1, constant_values=-1), []
    wide, many = m.shape[1], int(own.max()) + 1
    for dy, dx, y0, x0, y1, x1 in ((-1, 0, 0, 0, 0, 1), (0, 1, 0, 1, 1, 1), (1, 0, 1, 1, 1, 0), (0, -1, 1, 0, 0, 0)):
        other = np.roll(m, (-dy, -dx), (0, 1))
        y, x = np.nonzero((m >= 0) & (m != other))
        found.append(((y + y0) * (wide + 1) + x + x0, (y + y1) * (wide + 1) + x + x1, np.stack([x - 1, y - 1], 1), np.tile([dx, dy], (len(x), 1)), m[y, x], other[y, x], y * wide + x))
    start, end, at, way, mine, beside, pixel = map(np.concatenate, zip(*found))
    begins, goes = start.astype(np.int64) * many + mine, end.astype(np.int64) * many + mine
    order = np.argsort(begins, kind="stable")
    first = np.searchsorted(begins[order], goes)
    after, other = order[first], order[np.minimum(first + 1, len(order) - 1)]
    return Edges(start, at, way, mine, beside, np.where((begins[other] == goes) & (pixel[other] == pixel), other, after))      # two areas that touch at a corner stay two


def rings(after: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The edges outline after outline, and where each outline starts among them."""
    then, seen, order, starts = after.tolist(), bytearray(len(after)), [], []
    for i in range(len(then)):
        if not seen[i]:
            starts.append(len(order))
            while not seen[i]:
                seen[i] = 1
                order.append(i)
                i = then[i]
    return np.array(order), np.array(starts)


def curves(points: np.ndarray, starts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Closed lines, one after another in points, as cubic curves: which line each curve is of, and its four points."""
    n = len(points)
    size = np.diff(np.append(starts, n))
    ring = np.repeat(np.arange(len(starts)), size)
    at = np.arange(n) - starts[ring]
    go = lambda k: starts[ring] + (at + k) % size[ring]
    p = points
    for _ in range(3):
        p = (p[go(-1)] + 2 * p + p[go(1)]) / 4
    arm = np.clip(size[ring] // 5, 1, 5)
    a, b = p - p[go(-arm)], p[go(arm)] - p
    turn = np.degrees(np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
    sharp = (turn > CORNER) & (turn >= np.max([turn[go(k)] for k in range(-4, 5)], 0) - 1e-9) & (size[ring] > 12)
    sharp &= ~(sharp[go(-1)] & (at > 0))
    true = np.where(sharp[:, None], (points[go(-1)] + 2 * points + points[go(1)]) / 4, p)      # a corner stands where it was before it was smoothed
    step = np.hypot(*(p[go(1)] - p).T)

    # every line from its first corner on, and its knots evenly between its corners
    first, has = np.zeros(len(starts), int), np.zeros(len(starts), bool)
    i = np.nonzero(sharp)[0][::-1]
    first[ring[i]], has[ring[i]] = at[i], True
    order = starts[ring] + (at + first[ring]) % size[ring]
    p, true, sharp, step = p[order], true[order], sharp[order] | (at == 0), step[order]
    piece, begins = np.cumsum(sharp) - 1, np.nonzero(sharp)[0]
    run = np.append(0, np.cumsum(step))
    long = run[np.append(begins[1:], n)] - run[begins]
    many = np.maximum(np.round(long / STEP), np.where(has[ring[begins]], 1, 3))
    slot = np.minimum(np.floor((run[:-1] - run[begins][piece]) / np.maximum(long, 1e-9)[piece] * many[piece]), many[piece] - 1)
    k = np.nonzero(sharp | np.append(True, slot[1:] != slot[:-1]))[0]
    of = ring[k]
    then, last = np.append(k[1:], 0), np.append(of[1:] != of[:-1], True)
    then[last] = starts[of[last]]

    beside = lambda i, d: starts[ring[i]] + (at[i] + d) % size[ring[i]]
    unit = lambda v: v / np.maximum(np.hypot(*v.T), 1e-9)[:, None]
    w = np.clip(size[of] // 6, 1, 3)
    leaves = p[beside(k, w)] - p[beside(k, -w)]
    comes = leaves.copy()
    c = sharp[k] & has[of]
    leaves[c], comes[c] = p[beside(k[c], w[c] + 1)] - true[k[c]], true[k[c]] - p[beside(k[c], -w[c] - 1)]
    place = np.empty(n, int)
    place[k] = np.arange(len(k))
    end = place[then]
    p0, p3 = true[k], true[k][end]
    reach = np.hypot(*(p3 - p0).T)[:, None] / 3
    return of, np.stack([p0, p0 + unit(leaves) * reach, p3 - unit(comes)[end] * reach, p3], 1)


def path(of: np.ndarray, curves: np.ndarray) -> list[str]:
    """Each line's curves as path data."""
    said = np.char.mod("%.1f", curves.reshape(len(curves), 8)).tolist()
    out, was = [], -1
    for line, (x, y, *rest) in zip(of.tolist(), said):
        if line != was:
            out.append([f"M{x} {y}"])
            was = line
        out[-1].append("C" + " ".join(rest))
    return ["".join(one) + "Z" for one in out]
