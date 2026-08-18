"""Screen 5 - CWE / VULN TRENDS. Which weakness classes are dominating."""
from __future__ import annotations

from .. import derive, motion, render, theme
from .base import BODY_Y, WIDTH, Scene

ROWS = 5
ROW_H = 9


class CweTrendsScene(Scene):
    key = "cwe_trends"
    title = "CWE / VULN TRENDS"
    fixed_duration = 16

    def build(self, data):
        self.rows = derive.cwe_trends(data, limit=ROWS)
        if not self.rows:
            return False
        self.reveal = motion.Reveal(dur=0.9, stagger=0.10, delay=0.2)
        return True

    def draw_body(self, frame, draw, t):
        small = self.ctx.font("small")
        tiny = self.ctx.font("tiny")

        for i, row in enumerate(self.rows):
            y = BODY_Y + 1 + i * ROW_H
            shade = theme.mix(self.accent, theme.FG, i / max(1, len(self.rows) - 1) * 0.55)

            idw = render.text(draw, 0, y, row["id"], small, shade)
            cw = render.text_right(draw, WIDTH, y + 1, str(row["count"]), tiny, theme.DIM)

            nx = idw + 4
            render.text(draw, nx, y + 1, render.ellipsize(row["name"], tiny, WIDTH - nx - cw - 4),
                        tiny, theme.mix(theme.DIM, theme.FG, 0.35))

            # Dim full-width track so a shorter bar reads as a proportion
            # rather than just a shorter underline.
            p = self.reveal.value(t, i)
            draw.line([(0, y + 7), (WIDTH - 1, y + 7)], fill=theme.RULE)
            width = int(round((WIDTH - 1) * row["frac"] * p))
            if width > 0:
                draw.line([(0, y + 7), (width, y + 7)], fill=theme.scale(shade, 0.85))
