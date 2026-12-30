"""Turn a function into a polyline that looks right on screen. No UI code."""

from __future__ import annotations

from typing import Callable

import numpy as np

_BISECTIONS = 45
_EARLY_CHECK = 8


def sample(
    function: Callable[[np.ndarray], np.ndarray],
    x_range: tuple[float, float],
    y_range: tuple[float, float],
    points: int = 1500,
) -> tuple[np.ndarray, np.ndarray]:
    """Sample ``function`` across ``x_range``.

    Evenly spaced points alone would join the two sides of an asymptote with a
    false vertical line, and stop short of a domain edge (the ends of a
    semicircle). Both are located by bisection: jumps get a NaN break, and
    edges get an extra point right at the boundary.
    """
    x = np.linspace(*x_range, points)
    y = function(x)
    height = y_range[1] - y_range[0]

    left_ok, right_ok = np.isfinite(y[:-1]), np.isfinite(y[1:])
    with np.errstate(all="ignore"):
        steps = np.abs(np.diff(y))
        jumps = np.flatnonzero(left_ok & right_ok & (steps > height * 0.02))
    edges = np.flatnonzero(left_ok != right_ok)

    new_x, new_y, at = [], [], []

    if jumps.size:
        x0, y0, x1, y1 = x[jumps], y[jumps], x[jumps + 1], y[jumps + 1]
        for iteration in range(_BISECTIONS):
            if iteration == _EARLY_CHECK:
                # Steps on continuous curves have collapsed by now; drop them.
                keep = np.abs(y1 - y0) > steps[jumps] * 0.05
                jumps, x0, y0, x1, y1 = (a[keep] for a in (jumps, x0, y0, x1, y1))
                if not jumps.size:
                    break
            mid = (x0 + x1) / 2
            y_mid = function(mid)
            # Follow the half with the larger step. An undefined midpoint is a
            # hole: NaN compares false, so it stays put and counts as a jump.
            with np.errstate(all="ignore"):
                go_left = np.abs(y_mid - y0) >= np.abs(y1 - y_mid)
            defined = np.isfinite(y_mid)
            left, right = defined & go_left, defined & ~go_left
            x1, y1 = np.where(left, mid, x1), np.where(left, y_mid, y1)
            x0, y0 = np.where(right, mid, x0), np.where(right, y_mid, y0)
        with np.errstate(all="ignore"):
            broken = np.abs(y1 - y0) > steps[jumps] * 0.5
        gap = np.full(broken.sum(), np.nan)
        for xs, ys in ((x0[broken], y0[broken]), (x0[broken], gap), (x1[broken], y1[broken])):
            new_x.append(xs)
            new_y.append(ys)
            at.append(jumps[broken] + 1)

    if edges.size:
        inside_left = left_ok[edges]
        good = np.where(inside_left, x[edges], x[edges + 1])
        bad = np.where(inside_left, x[edges + 1], x[edges])
        for _ in range(_BISECTIONS):
            mid = (good + bad) / 2
            defined = np.isfinite(function(mid))
            good, bad = np.where(defined, mid, good), np.where(defined, bad, mid)
        new_x.append(good)
        new_y.append(function(good))
        at.append(edges + 1)

    if at:
        where = np.concatenate(at)
        x = np.insert(x, where, np.concatenate(new_x))
        y = np.insert(y, where, np.concatenate(new_y))

    # Far-off-screen values can overflow the renderer.
    return x, np.clip(y, y_range[0] - 50 * height, y_range[1] + 50 * height)
