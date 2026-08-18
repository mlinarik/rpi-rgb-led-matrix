"""Easing and the three motion patterns the board uses.

Every animation here obeys one rule: crisp when still, smooth when moving.
Movement is expressed in fractional pixels and sampled with sub-pixel
blending (see render.crop_smooth), so a 26 px/s marquee glides instead of
stuttering one LED at a time.
"""
from __future__ import annotations

import math


def ease_in_out(t: float) -> float:
    """Symmetric cubic. Used for every A->B move so nothing starts or stops abruptly."""
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - pow(1 - t, 3)


def ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1, c3 = 1.10158, 2.10158
    return 1 + c3 * pow(t - 1, 3) + c1 * pow(t - 1, 2)


def smoothstep(a: float, b: float, x: float) -> float:
    if b <= a:
        return 1.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


class Marquee:
    """Seamless single-line horizontal loop.

    The caller renders `strip` once at width `content_w`, duplicated with a
    `gap` so the wrap point is invisible; this just supplies the offset.
    """

    def __init__(self, content_w: int, view_w: int, speed: float = 26.0, gap: int = 32,
                 lead_in: float = 1.2):
        self.period_w = max(1, content_w + gap)
        self.view_w = view_w
        self.speed = speed
        self.lead_in = lead_in

    def offset(self, t: float) -> float:
        t = max(0.0, t - self.lead_in)
        return (t * self.speed) % self.period_w

    def cycle_time(self) -> float:
        return self.lead_in + self.period_w / self.speed


class StepList:
    """Dwell-then-glide paging through a vertical or horizontal list.

    This is what makes the data readable: each item sits still long enough to
    actually be read, then eases one pitch over in `step_ms`.
    """

    def __init__(self, count: int, pitch: float, visible: int = 1,
                 dwell: float = 2.4, step_ms: int = 480, hold_end: float = 1.0):
        self.count = max(1, count)
        self.pitch = pitch
        self.visible = max(1, visible)
        self.dwell = dwell
        self.step = step_ms / 1000.0
        self.hold_end = hold_end
        self.stops = max(1, self.count - self.visible + 1)

    def offset(self, t: float) -> float:
        if self.stops <= 1:
            return 0.0
        cycle = self.dwell + self.step
        idx = int(t // cycle)
        frac = (t - idx * cycle) / cycle
        if idx >= self.stops - 1:
            return (self.stops - 1) * self.pitch
        phase = (frac * cycle - self.dwell) / self.step
        if phase <= 0:
            return idx * self.pitch
        return (idx + ease_in_out(phase)) * self.pitch

    def cycle_time(self) -> float:
        if self.stops <= 1:
            return self.dwell
        return (self.stops - 1) * (self.dwell + self.step) + self.dwell + self.hold_end


class Reveal:
    """Staggered entrance progress for a row of elements (bars, tiles, numbers)."""

    def __init__(self, dur: float = 0.85, stagger: float = 0.09, delay: float = 0.25):
        self.dur = dur
        self.stagger = stagger
        self.delay = delay

    def value(self, t: float, index: int = 0) -> float:
        start = self.delay + index * self.stagger
        if t <= start:
            return 0.0
        return ease_out((t - start) / self.dur)


def count_up(t: float, target: float, dur: float = 1.1, delay: float = 0.25) -> float:
    if t <= delay:
        return 0.0
    return target * ease_out((t - delay) / dur)


def pulse(t: float, period: float = 2.0, low: float = 0.55, high: float = 1.0) -> float:
    """Gentle breathing for 'live' indicators - sine, never a hard blink."""
    s = (math.sin(2 * math.pi * t / period) + 1) / 2
    return low + (high - low) * s
