"""Screen 1 - APPSEC PULSE. The at-a-glance quadrant of today's numbers."""
from __future__ import annotations

from .. import derive, motion, render, theme
from .base import BODY_H, BODY_Y, WIDTH, Scene

TILE_W = 63
TILE_H = 23


def _fmt(n) -> str:
    n = int(n or 0)
    if n >= 10000:
        return "%.1fk" % (n / 1000.0)
    return "{:,}".format(n)


class AppsecPulseScene(Scene):
    key = "appsec_pulse"
    title = "APPSEC PULSE"
    fixed_duration = 16

    def build(self, data):
        self.p = derive.pulse(data)
        if not any([self.p["advisories_24h"], self.p["advisories_7d"],
                    self.p["kev_total"], self.p["spark"]]):
            return False

        tiny = self.ctx.font("tiny")
        layer = self.body_layer()
        draw = render.draw_on(layer)

        # Quadrant rules, kept dim so the numbers carry the eye.
        render.vrule(draw, TILE_W, 0, BODY_H - 1, theme.RULE)
        render.hrule(draw, TILE_H, 0, WIDTH - 1, theme.RULE)

        self.tiles = [
            (0, 0, "ADVISORIES 24H", self.p["advisories_24h"], "", theme.FG_BRIGHT),
            (TILE_W + 2, 0, "NEW KEV 7D", self.p["kev_7d"], "",
             theme.ACCENT["new_kev"] if self.p["kev_7d"] else theme.FG_BRIGHT),
            (0, TILE_H + 1, "CRIT/HIGH SHARE", self.p["crit_high_pct"], "%",
             theme.risk_color(self.p["crit_high_pct"] / 100.0)),
        ]
        for x, y, label, _v, _u, _c in self.tiles:
            render.text(draw, x + 2, y + 1, label, tiny, theme.DIM)
        render.text(draw, TILE_W + 4, TILE_H + 2, "14-DAY VOLUME", tiny, theme.DIM)

        self.base = layer
        self.spark = [v for v in (self.p["spark"] or [])][-14:]
        return True

    def draw_body(self, frame, draw, t):
        frame.paste(self.base, (0, BODY_Y))
        big = self.ctx.font("medium_bold")
        small = self.ctx.font("small")

        for i, (x, y, _label, value, unit, colour) in enumerate(self.tiles):
            shown = motion.count_up(t, float(value), dur=1.0, delay=0.15 + i * 0.10)
            text = _fmt(round(shown))
            tx = x + 3
            ty = BODY_Y + y + 8
            w = render.text(draw, tx, ty, text, big, colour)
            if unit:
                render.text(draw, tx + w + 1, ty + 6, unit, small, theme.scale(colour, 0.7))

        self._draw_spark(draw, t)

    def _draw_spark(self, draw, t):
        if len(self.spark) < 2:
            return
        x0, y0, w, h = TILE_W + 4, BODY_Y + TILE_H + 9, 58, 12
        reveal = motion.ease_out(max(0.0, (t - 0.35)) / 1.1)
        count = max(2, int(round(len(self.spark) * reveal)))
        render.sparkline(draw, x0, y0, w, h, self.spark[:count],
                         self.accent, baseline=theme.mix(theme.BG, self.accent, 0.14))
        # A soft breathing dot marks the live end of the series.
        if reveal >= 0.99:
            gx = x0 + w - 1
            gy = y0 + h - 1
            draw.point((gx, gy - 1), fill=theme.scale(self.accent, motion.pulse(t, 2.4, 0.45, 1.0)))
