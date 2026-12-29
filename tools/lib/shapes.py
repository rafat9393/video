"""A picture drawn in shapes of one colour each, by itself: its light falls into steps, and the steps that matter least are joined to those beside
them until so many are left as the drawing is to have (after Mumford and Shah). What it looks at is colour as the eye has it, and how long two
shapes touch, so a thin light on an edge and the features of a face stay, and what is nearly even becomes one."""
from __future__ import annotations

import numpy as np

from lib import contour
from lib.cutting import box

STEPS = 128        # colours that the picture is first seen in
SPECK = 8          # px: what is smaller is no shape
CRUMB = 150        # px: what is smaller stands apart from no thing, and is no opening in it
UNDER = 0.04       # of the shapes, larger, lie under all the others, so that no gap shows between two
LAPS = 0.8, 2.5      # px that a shape goes on under the one drawn after it, and those beneath


# ---------- areas of a label: as they are in rafat9393/Reels, tools/lib/shapes.py ----------

def even(rgb: np.ndarray) -> np.ndarray:
    """Colours in Oklab, where equal steps look equal, × 100; a little lifted, because on a screen two blacks look the same."""
    c = (np.asarray(rgb, np.float32) + 10) / 265
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    c = np.cbrt(c @ np.array([[0.4122214708, 0.2119034982, 0.0883024619], [0.5363325363, 0.6806995451, 0.2817188376],
                              [0.0514459929, 0.1073969566, 0.6299787005]], np.float32))
    return c @ np.array([[0.2104542553, 1.9779984951, 0.0259040371], [0.7936177850, -2.4285922050, 0.7827717662],
                         [-0.0040720468, 0.4505937099, -0.8086757660]], np.float32) * 100


def areas(label: np.ndarray) -> np.ndarray:
    """The areas of one label that hold together, numbered."""
    new = np.ones(label.shape, bool)
    new[:, 1:] = label[:, 1:] != label[:, :-1]
    run = np.cumsum(new).reshape(label.shape) - 1      # a stretch of one row
    n, same = int(run[-1, -1]) + 1, label[1:] == label[:-1]
    a, b = np.divmod(np.unique(run[:-1][same] * n + run[1:][same]), n)
    top = np.arange(n)
    while True:
        was, low = top.copy(), np.minimum(top[a], top[b])
        np.minimum.at(top, top[a], low)
        np.minimum.at(top, top[b], low)
        while not np.array_equal(top[top], top):
            top = top[top]
        if np.array_equal(was, top):
            return np.unique(top, return_inverse=True)[1][run]


def spread(m: np.ndarray, by: int) -> np.ndarray:
    """A mask grown by so many pixels each way."""
    for axis in (0, 1):
        reach, left = 0, by
        while left:      # each step at most doubles what it covers
            k = min(left, reach + 1)
            grown = m.copy()
            a, b = [slice(None)] * 2, [slice(None)] * 2
            a[axis], b[axis] = slice(k, None), slice(None, -k)
            grown[tuple(a)] |= m[tuple(b)]
            grown[tuple(b)] |= m[tuple(a)]
            m, reach, left = grown, reach + k, left - k
    return m


def depth(m: np.ndarray, beyond: int) -> np.ndarray:
    """How far each pixel of a mask is from the first outside it, up, down, left or right; beyond: how far off the picture's own
    edge counts as outside."""
    out = np.full(m.shape, 1 << 14, np.int32)
    for axis in (0, 1):
        n = np.arange(m.shape[axis], dtype=np.int32).reshape((-1, 1) if axis == 0 else (1, -1))
        before = n - np.maximum.accumulate(np.where(m, -beyond, n), axis)
        past = np.flip(np.minimum.accumulate(np.flip(np.where(m, m.shape[axis] - 1 + beyond, n), axis), axis), axis) - n
        out = np.minimum(out, np.minimum(before, past))
    return out


def flood(gone: np.ndarray, sy: np.ndarray, sx: np.ndarray, k: int) -> np.ndarray:
    """For each pixel gone, the nearest that is not, by jump flooding: each asks those k away, k/2, ... 1 what they have found so
    far. sy, sx hold it for the whole picture; answers how far it is, squared, in the order of np.nonzero."""
    h, w = gone.shape
    y, x = (v.astype(np.int32) for v in np.nonzero(gone))
    me, sy, sx = y * w + x, sy.ravel(), sx.ravel()
    by, bx = sy[me], sx[me]
    best = (by - y) ** 2 + (bx - x) ** 2
    while k:
        for dy in (-k, 0, k):
            row = np.clip(y + dy, 0, h - 1) * w
            for dx in (-k, 0, k):
                at = row + np.clip(x + dx, 0, w - 1)
                cy, cx = sy.take(at), sx.take(at)
                d = (cy - y) ** 2 + (cx - x) ** 2
                near = d < best
                best, by, bx = np.where(near, d, best), np.where(near, cy, by), np.where(near, cx, bx)
        sy[me], sx[me] = by, bx
        k //= 2
    return best


def nearest(own: np.ndarray, hole: np.ndarray, gone: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Whose the nearest pixel outside the hole is, for each pixel of the hole (in the order of np.nonzero), and how far it is,
    squared; gone: other pixels that do not count. A wide hole is first filled on every fourth pixel."""
    gone = hole if gone is None else hole | gone
    y, x = np.nonzero(gone)
    cut = slice(max(y.min() - 1, 0), y.max() + 2), slice(max(x.min() - 1, 0), x.max() + 2)
    own, hole, gone = own[cut], hole[cut], gone[cut]

    def seeds(gone):
        sy, sx = (v.astype(np.int32) for v in np.mgrid[0:gone.shape[0], 0:gone.shape[1]])
        sy[gone] = sx[gone] = -20000
        return sy, sx
    (sy, sx), wide = seeds(gone), int(min(depth(gone, 1 << 13)[gone].max(), max(gone.shape)))
    if wide > 24 and not (few := gone[::4, ::4]).all():
        fy, fx = seeds(few)
        flood(few, fy, fx, 1 << max(few.shape).bit_length() - 1)
        y, x = np.nonzero(gone)
        sy[gone], sx[gone] = fy[y // 4, x // 4] * 4, fx[y // 4, x // 4] * 4
        wide = 7
    off = flood(gone, sy, sx, 1 << max(wide, 2).bit_length() - 1)
    asked = hole[gone]
    return own[sy[hole], sx[hole]], off[asked]


# ---------- the picture in its steps of light ----------

def smooth(rgb: np.ndarray, r: int = 2, eps: float = 0.001) -> np.ndarray:
    """The picture without its grain, its edges kept (a guided filter by itself)."""
    mean = box(rgb, r)
    much = np.maximum(box(rgb * rgb, r) - mean * mean, 0).sum(-1, keepdims=True)
    keep = much / (much + eps)
    return box(keep, r) * rgb + box(mean * (1 - keep), r)


def closest(px: np.ndarray, colours: np.ndarray) -> np.ndarray:
    """Which of these colours each of the others is nearest to."""
    out, own = np.empty(len(px), np.int32), (colours * colours).sum(1)
    for i in range(0, len(px), 200_000):
        out[i:i + 200_000] = (own - 2 * px[i:i + 200_000] @ colours.T).argmin(1)
    return out


def palette(px: np.ndarray, most: int) -> np.ndarray:
    """The colours that a picture is made of (k-means, the same every time)."""
    rng = np.random.default_rng(1)
    px = px[rng.permutation(len(px))[:40_000]]
    found = [px[0]]
    off = ((px - found[0]) ** 2).sum(1)
    while len(found) < most and off.max() > 1e-3:
        found.append(px[rng.choice(len(px), p=off / off.sum())])
        off = np.minimum(off, ((px - found[-1]) ** 2).sum(1))
    colours = np.array(found)
    for _ in range(12):
        of = closest(px, colours)
        many = np.bincount(of, minlength=len(colours))
        colours = (np.stack([np.bincount(of, px[:, k], len(colours)) for k in range(3)], 1) / np.maximum(many, 1)[:, None])[many > 0].astype(np.float32)
    return colours


def borders(own: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Every two areas that touch, and along how many px. own is -1 outside the picture's thing."""
    n, pairs = int(own.max()) + 1, []
    for a, b in ((own[1:], own[:-1]), (own[:, 1:], own[:, :-1])):
        meet = (a != b) & (a >= 0) & (b >= 0)
        pairs.append(np.minimum(a, b)[meet].astype(np.int64) * n + np.maximum(a, b)[meet])
    pair, long = np.unique(np.concatenate(pairs), return_counts=True)
    return pair // n, pair % n, long.astype(np.float64)


def joined(own: np.ndarray, lab: np.ndarray, most: int) -> np.ndarray:
    """The areas joined to those beside them until this many are left, and no speck. What joining two costs is how far their colours are, for their
    size, by the length of their border. Many are joined at once: two that are each other's nearest, or a few to one that stays."""
    rng, inside = np.random.default_rng(1), own >= 0
    flat, n = own[inside], int(own.max()) + 1
    size, total = np.bincount(flat, minlength=n).astype(np.float64), np.stack([np.bincount(flat, lab[..., k][inside], n) for k in range(3)], 1)
    a, b, long = borders(own)
    name, limit = np.arange(n), 1.0
    while len(a):
        n, colour = len(size), total / size[:, None]
        far = ((colour[a] - colour[b]) ** 2).sum(1)
        cost = far * size[a] * size[b] / (size[a] + size[b]) / long
        tiny_a, tiny_b = size[a] < SPECK, size[b] < SPECK
        if n <= most and not (tiny_a | tiny_b).any():
            break
        cost_a, cost_b = np.where(tiny_a, 1e-3 * far, cost), np.where(tiny_b, 1e-3 * far, cost)      # a speck goes to what is most like it
        best = np.full(n, np.inf)
        np.minimum.at(best, a, cost_a)
        np.minimum.at(best, b, cost_b)
        wants_a, wants_b = (cost_a <= best[a]) & (cost_a < limit), (cost_b <= best[b]) & (cost_b < limit)
        if n <= most:
            wants_a, wants_b = wants_a & tiny_a, wants_b & tiny_b
        if not (wants_a | wants_b).any():
            limit *= 1.6 if n > 8 * most else 1.25
            continue
        to, both = np.arange(n), wants_a & wants_b
        to[b[both]] = a[both]
        busy = np.zeros(n, bool)
        busy[a[both]] = busy[b[both]] = True
        stays = rng.random(n) < 0.5
        x, y = np.concatenate([a[wants_a], b[wants_b]]), np.concatenate([b[wants_a], a[wants_b]])
        fits = ~busy[x] & ~busy[y] & ~stays[x] & stays[y]
        to[x[fits]] = y[fits]
        gone = np.nonzero(to != np.arange(n))[0]
        if n > most > n - len(gone):
            back = gone[np.argsort(best[gone], kind="stable")[n - most:]]
            to[back] = back
        while not np.array_equal(to[to], to):
            to = to[to]
        kept = to == np.arange(n)
        to, n = (np.cumsum(kept) - 1)[to], int(kept.sum())
        size, total, name = np.bincount(to, size, n), np.stack([np.bincount(to, total[:, k], n) for k in range(3)], 1), to[name]
        x, y = to[a], to[b]
        apart = x != y
        pair = np.minimum(x, y)[apart].astype(np.int64) * n + np.maximum(x, y)[apart]
        pair, back = np.unique(pair, return_inverse=True)
        long = np.bincount(back, long[apart], len(pair))
        a, b = pair // n, pair % n
    return np.where(inside, name[own], -1)


# ---------- the shapes ----------

def traced(rgb: np.ndarray, alpha: np.ndarray, most: int) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """A picture (colours and how much there is of it at each pixel, 0 to 1) as shapes, the colour of each and its outline: first those that
    lie under it all, its whole outline and the same thing in a few large ones; then its own, side by side, which hide nothing of each other."""
    alpha = box(alpha, 2)
    inside = alpha > 0.5
    apart = areas(inside)
    crumbs = (np.bincount(apart.ravel()) < CRUMB)[apart]
    inside, alpha = inside ^ crumbs, np.where(crumbs, 1 - inside, alpha).astype(np.float32)
    lab = even(smooth(rgb) * 255)
    own = np.full(alpha.shape, -1)
    own[inside] = closest(lab[inside], palette(lab[inside], STEPS))
    fine = joined(numbered(areas(own), inside), lab, max(most, 1))
    coarse = joined(fine, lab, max(round(most * UNDER), 1))
    return layer(np.where(inside, 0, -1), rgb, alpha, 0) + layer(coarse, rgb, alpha, LAPS[1]), layer(fine, rgb, alpha, LAPS[0])


def numbered(own: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """The labels in the thing from 0 on, and -1 outside it."""
    out = np.full(own.shape, -1)
    out[inside] = np.unique(own[inside], return_inverse=True)[1]
    return out


def layer(own: np.ndarray, rgb: np.ndarray, alpha: np.ndarray, lap: float) -> list[tuple[str, str]]:
    """Areas that lie side by side as shapes with their holes, each going on so far under those drawn after it, which are the smaller."""
    (high, wide), n, inside = own.shape, int(own.max()) + 1, own >= 0
    flat = own[inside]
    colour = np.stack([np.bincount(flat, rgb[..., k][inside], n) for k in range(3)], 1) / np.bincount(flat, minlength=n)[:, None]
    e = contour.edges(own)
    order, starts = contour.rings(e.after)
    long = np.diff(np.append(starts, len(order)))
    ring, first = np.repeat(np.arange(len(starts)), long), order[starts]
    x, y = (v[order].astype(np.float64) for v in (e.corner % (wide + 3), e.corner // (wide + 3)))
    on = np.arange(1, len(order) + 1)
    on[np.append(starts[1:], len(order)) - 1] = starts
    holds = np.bincount(ring, (x * y[on] - y * x[on]) / 2)      # a hole's is below 0
    fills = np.zeros(n)
    np.maximum.at(fills, e.own[first], holds)
    rank = np.empty(n, int)
    rank[np.argsort(-fills, kind="stable")] = np.arange(n)

    # how far from each pixel's middle its edge lies: where the thing ends, by how much of it is there; between two colours, by how they mix
    (px, py), past = e.at.T, e.at + e.way
    framed = (past >= 0).all(1) & (past < (wide, high)).all(1)
    qx, qy = np.clip(past, 0, (wide - 1, high - 1)).T
    ends = e.beside < 0
    here, there = alpha[py, px], np.where(framed, alpha[qy, qx], 0)
    reach = np.where(ends & framed, np.clip((here - 0.5) / np.maximum(here - there, 1e-3), 0, 1), 0.5)
    i = np.nonzero(~ends)[0]
    way = colour[e.own[i]] - colour[e.beside[i]]
    whole = np.maximum((way * way).sum(1), 1e-5)
    here, there = (((rgb[v, u] - colour[e.beside[i]]) * way).sum(1) / whole for u, v in ((px[i], py[i]), (qx[i], qy[i])))
    falls = here - there
    reach[i] = np.where(falls > 0.15, np.clip((here - 0.5) / np.where(falls > 0.15, falls, 1), -0.2, 1.2), 0.5) + lap * (rank[e.beside[i]] > rank[e.own[i]])
    reach[~framed] = 4      # what the picture's own side cuts goes on past it
    points = (e.at + e.way * reach[:, None])[order]

    seen = long >= 6
    seen_starts = np.cumsum(np.append(0, long[seen]))[:-1]
    of, line = contour.curves(points[seen[ring]], seen_starts)
    said = [[] for _ in range(n)]
    whose = e.own[first][seen]
    for k, d in enumerate(contour.path(of, line)):
        said[whose[k]].append(d)
    shades = (colour * 255).round().clip(0, 255).astype(int).tolist()
    return [("#%02x%02x%02x" % tuple(shades[k]), "".join(said[k])) for k in np.argsort(rank).tolist() if said[k]]
