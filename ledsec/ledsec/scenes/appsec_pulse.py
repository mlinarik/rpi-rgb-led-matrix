"""Screen 1 - APPSEC PULSE.

A quadrant of today's numbers that steps through widening time windows:
24h -> 7d -> 30d -> 1y. Each window holds long enough to read, then glides
one panel across, the same dwell-then-glide motion the KEV cards use.
"""
from __future__ import annotations

from .. import derive, motion, render, theme
from .base import BODY_H, WIDTH, Scene

TILE_W = 63
TILE_H = 23


def _fmt(n) -> str:
    n = int(n or 0)
    if n >= 100000:
        return "%dk" % (n // 1000)
    if n >= 10000:
        return "%.1fk" % (n / 1000.0)
    return "{:,}".format(n)


class AppsecPulseScene(Scene):
    key = "appsec_pulse"
    title = "APPSEC PULSE"

    def build(self, data):
        configured = self.ctx.cfg.get("runtime.pulse_windows") or derive.PULSE_WINDOWS
        self.windows = derive.pulse_windows(data, configured)
        if not self.windows:
            return False

        layer = self.body_layer(width=WIDTH * len(self.windows) + 2)
        draw = render.draw_on(layer)
        for i, win in enumerate(self.windows):
            self._draw_panel(draw, layer, i * WIDTH, win)

        self.layer = layer
        self.scroll = motion.StepList(len(self.windows), WIDTH, visible=1,
                                      dwell=4.0, step_ms=580, hold_end=0.6)
        return True

    def duration(self):
        return max(self.ctx.cfg.get("runtime.min_scene_seconds", 10),
                   min(self.ctx.cfg.get("runtime.max_scene_seconds", 45),
                       self.scroll.cycle_time()))

    def draw_body(self, frame, draw, t):
        self.blit_body(frame, self.layer, self.scroll.offset(t), 0)

    # --- one window panel ---------------------------------------------------

    def _draw_panel(self, draw, layer, x0: int, win: dict) -> None:
        tiny = self.ctx.font("tiny")
        big = self.ctx.font("medium_bold")
        small = self.ctx.font("small")
        label = win["label"]

        # Quadrant rules, kept dim so the numbers carry the eye.
        render.vrule(draw, x0 + TILE_W, 0, BODY_H - 1, theme.RULE)
        render.hrule(draw, TILE_H, x0, x0 + WIDTH - 1, theme.RULE)

        kev_colour = theme.ACCENT["new_kev"] if win["kev"] else theme.FG_BRIGHT
        share = win["crit_high_pct"]
        tiles = [
            (0, 0, "ADVISORIES " + label, _fmt(win["advisories"]), "", theme.FG_BRIGHT),
            (TILE_W + 2, 0, "NEW KEV " + label, _fmt(win["kev"]), "", kev_colour),
            (0, TILE_H + 1, "CRIT/HIGH SHARE", str(share), "%",
             theme.risk_color(share / 100.0)),
        ]

        for x, y, text, value, unit, colour in tiles:
            render.text(draw, x0 + x + 2, y + 1, text, tiny, theme.DIM)
            tx = x0 + x + 3
            ty = y + 8
            w = render.text(draw, tx, ty, value, big, colour)
            if unit:
                render.text(draw, tx + w + 1, ty + 6, unit, small, theme.scale(colour, 0.7))

        render.text(draw, x0 + TILE_W + 4, TILE_H + 2, win["series_label"], tiny, theme.DIM)
        self._draw_spark(draw, x0, win)

        # A partial 1y walk is still worth showing, but say so rather than
        # passing an under-count off as complete.
        if win.get("partial"):
            render.text_right(draw, x0 + WIDTH - 2, 1, "~", tiny, theme.DIM)

    def _draw_spark(self, draw, x0: int, win: dict) -> None:
        series = win["series"]
        if len(series) < 2:
            return
        render.sparkline(draw, x0 + TILE_W + 4, TILE_H + 9, 58, 12, series,
                         self.accent, baseline=theme.mix(theme.BG, self.accent, 0.14))
