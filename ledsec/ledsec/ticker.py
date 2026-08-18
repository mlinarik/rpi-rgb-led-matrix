"""The always-on bottom strip.

It never stops and never restarts, including across screen transitions, which
gives the eye a constant reference and makes the cuts feel like part of one
continuous board rather than a slideshow.
"""
from __future__ import annotations

from . import motion, render, theme
from .scenes.base import TICKER_H, TICKER_Y, WIDTH

GAP = 34

# Colour the leading token so the strip is scannable without reading it.
TOKEN_COLOURS = {
    "KEV": theme.ACCENT["new_kev"],
    "EPSS": theme.ACCENT["exploit_risk"],
    "NPM": theme.ecosystem("npm"),
    "PIP": theme.ecosystem("pip"),
    "PYPI": theme.ecosystem("pip"),
    "MAVEN": theme.ecosystem("maven"),
    "GO": theme.ecosystem("go"),
    "NUGET": theme.ecosystem("nuget"),
    "RUBYGEMS": theme.ecosystem("rubygems"),
    "COMPOSER": theme.ecosystem("composer"),
    "CRATES.IO": theme.ecosystem("crates.io"),
}


class Ticker:
    def __init__(self, fonts, speed: float = 26.0):
        self.font = fonts.get("small")
        self.speed = speed
        self.items: list[str] = []
        self.strip = None
        self.marquee = None
        self._phase = 0.0
        self._last_t = 0.0

    def set_items(self, items) -> None:
        items = [i for i in (items or []) if i.strip()]
        if items == self.items and self.strip is not None:
            return
        self.items = items
        self._rebuild()

    def _measure(self, items) -> int:
        total = 0
        for item in items:
            total += self.font.width(item) + GAP
        return total

    def _rebuild(self) -> None:
        if not self.items:
            self.strip = None
            self.marquee = None
            return

        # Repeat the playlist until one pass is wider than the panel, so the
        # seam between the two copies can never be on screen at once.
        items = list(self.items)
        while self._measure(items) < WIDTH + GAP and len(items) < 200:
            items = items + list(self.items)

        period = self._measure(items)
        strip = render.new_image(period * 2 + 2, TICKER_H)
        draw = render.draw_on(strip)

        for copy_index in range(2):
            x = copy_index * period
            for item in items:
                x = self._draw_item(draw, x, item)

        self.strip = strip
        self.marquee = motion.Marquee(period - GAP, WIDTH, speed=self.speed, gap=GAP, lead_in=0.0)
        self.marquee.period_w = period

    def _draw_item(self, draw, x: int, item: str) -> int:
        head, _, tail = item.partition(" ")
        colour = TOKEN_COLOURS.get(head.upper().strip(":"), theme.mix(theme.DIM, theme.FG, 0.25))
        x += render.text(draw, x, 0, head, self.font, colour)
        if tail:
            x += render.text(draw, x + self.font.cw, 0, tail, self.font, theme.DIM)
        # A drawn dot rather than a glyph: no font dependency, and it sits on
        # the exact optical centre of the gap.
        mid = x + GAP // 2
        draw.rectangle([mid, 3, mid + 1, 4], fill=theme.DIMMER)
        return x + GAP

    def draw(self, frame, t: float) -> None:
        """Advance on wall-clock delta so a rebuild never jumps the position."""
        if self.strip is None or self.marquee is None:
            return
        dt = max(0.0, min(0.25, t - self._last_t))
        self._last_t = t
        self._phase = (self._phase + dt * self.speed) % self.marquee.period_w
        window = render.crop_smooth(self.strip, self._phase, 0, WIDTH, TICKER_H)
        frame.paste(window, (0, TICKER_Y))
