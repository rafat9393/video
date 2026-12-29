"""How a thing goes from one state to another, frame by frame."""
from __future__ import annotations

import math

EASES = {"linear": lambda t: t, "in": lambda t: t ** 3, "out": lambda t: 1 - (1 - t) ** 3, "inOut": lambda t: t * t * t * (t * (6 * t - 15) + 10),
         "hold": lambda t: float(t >= 1)}
WAVE = "wave"      # there, as far the other way, and back, over and over


class Track:
    """The properties of one thing, each with its own moves, so that two of them may go at once."""

    def __init__(self, rest: dict[str, float]):
        self.rest, self.moves = dict(rest), {k: [] for k in rest}

    def move(self, f0: int, f1: int, to: dict, by: dict, start: dict, ease) -> None:
        for k in {**to, **by, **start}:
            if k not in self.rest:
                raise ValueError(f"it moves {', '.join(self.rest)}; not {k}")
            if any(k in d and (isinstance(d[k], bool) or not isinstance(d[k], (int, float))) for d in (to, by, start)):
                raise ValueError(f"{k} is a number")
            if self.moves[k] and f0 < self.moves[k][-1][1]:
                raise ValueError(f"{k} is still on its way from the move before, until {self.moves[k][-1][1] / 30:.2f} s")
            at = start.get(k, self.at(k, f0))
            if not self.moves[k] and k in start:
                self.rest[k] = start[k]      # it stands so until its first move
            self.moves[k].append((f0, f1, at, to[k] if k in to else at + by.get(k, 0), ease))

    def at(self, k: str, f: float) -> float:
        v = self.rest[k]
        for f0, f1, a, b, ease in self.moves[k]:
            if f < f0:
                break
            v = a + (b - a) * ease(min((f - f0) / max(f1 - f0, 1e-9), 1))
        return v

    def state(self, f: float) -> dict[str, float]:
        return {k: self.at(k, f) for k in self.rest}

    def changes(self) -> list[tuple[int, int]]:
        return sorted({(f0, f1) for moves in self.moves.values() for f0, f1, a, b, _ in moves if a != b})


def moved(d: dict, second, fps: int, end: int) -> tuple:
    """A "move" line as Track.move takes it. second: what a time in it is, in seconds; end: the frame that the scene ends on."""
    if not isinstance(d.get("for"), (int, float)) or d["for"] < 0:
        raise ValueError('"for" is how many seconds it takes')
    if (ease := d.get("ease", "inOut")) not in (*EASES, WAVE):
        raise ValueError(f"ease is one of {', '.join((*EASES, WAVE))}")
    if not any(isinstance(d.get(k), dict) and d[k] for k in ("to", "by")):
        raise ValueError('a move has "to", where it ends, or "by", how far it goes')
    f0 = round(second(d.get("at", 0)) * fps)
    if ease == WAVE:
        if set(d) & {"to", "from"} or d["for"] * fps < 4:
            raise ValueError('a wave goes "by" so far to each side of where it is, and "for" is how long it takes there and back')
        last = round(second(d["until"]) * fps) if "until" in d else end
        turns = max(1, round((last - f0) / (d["for"] * fps)) if "until" in d else math.ceil((last - f0) / (d["for"] * fps)))
        return f0, f0 + round(turns * d["for"] * fps), {}, d["by"], {}, lambda t: math.sin(math.tau * turns * t)
    if "until" in d:
        raise ValueError('"until" is of a wave; of any other move "for" says how long')
    return f0, max(f0 + round(d["for"] * fps), f0 + (ease == "hold")), d.get("to") or {}, d.get("by") or {}, d.get("from") or {}, EASES[ease]


# ---------- places on a plane ----------

def matrix(x: float, y: float, degrees: float = 0, k: float = 1) -> tuple:
    a = math.radians(degrees)
    return k * math.cos(a), k * math.sin(a), -k * math.sin(a), k * math.cos(a), x, y


def times(m: tuple, n: tuple) -> tuple:
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f


def put(m: tuple, x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def few(values: list[tuple[int, tuple]], near: float) -> list[tuple[int, tuple]]:
    """The keys of a value on every frame that say it all, none of the others farther than this from the straight line between its two."""
    if len(values) < 3:
        return values if len(values) < 2 or values[0][1] != values[-1][1] else values[:1]
    keep, todo = {0, len(values) - 1}, [(0, len(values) - 1)]
    while todo:
        i, j = todo.pop()
        (f0, a), (f1, b), worst, at = values[i], values[j], near, None
        for n in range(i + 1, j):
            f, v = values[n]
            t = (f - f0) / (f1 - f0)
            if (off := max(abs(x + (y - x) * t - z) for x, y, z in zip(a, b, v))) > worst:
                worst, at = off, n
        if at is not None:
            keep.add(at)
            todo += [(i, at), (at, j)]
    out = [values[i] for i in sorted(keep)]
    return out[:1] if all(v == out[0][1] for _, v in out) else out
