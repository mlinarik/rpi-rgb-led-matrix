"""Screen 3 - NEW KEV. Cards for the newest CISA Known Exploited entries."""
from __future__ import annotations

from .. import derive, motion, render, theme
from .base import BODY_H, WIDTH, Scene

MAX_CARDS = 6


def _short_date(iso: str) -> str:
    parts = (iso or "").split("-")
    if len(parts) == 3:
        return "%s-%s" % (parts[1], parts[2])
    return iso or "?"


class NewKevScene(Scene):
    key = "new_kev"
    title = "NEW KEV"

    def build(self, data):
        self.cards = derive.kev_list(data, limit=MAX_CARDS)
        if not self.cards:
            return False

        micro = self.ctx.font("micro")
        tiny = self.ctx.font("tiny")
        body = self.ctx.font("body")
        head = self.ctx.font("medium_bold")

        layer = self.body_layer(width=WIDTH * len(self.cards) + 2)
        draw = render.draw_on(layer)

        for i, card in enumerate(self.cards):
            x = i * WIDTH
            render.text(draw, x + 2, 0, card.get("cve", ""), head, self.accent)

            who = " ".join(p for p in (card.get("vendor", ""), card.get("product", "")) if p)
            render.text(draw, x + 2, 15, render.ellipsize(who, body, WIDTH - 6),
                        body, theme.FG_BRIGHT)

            name = card.get("name") or card.get("desc") or ""
            for j, line in enumerate(render.wrap(name, tiny, WIDTH - 6, max_lines=2)):
                render.text(draw, x + 2, 26 + j * 7, line, tiny, theme.DIM)

            bx = x + 2
            due = card.get("due")
            if due:
                bx += render.outline_badge(draw, bx, 39, "DUE " + _short_date(due),
                                           micro, theme.mix(theme.DIM, self.accent, 0.5)) + 3
            # Brand-new KEV entries often have no EPSS score yet; an "EPSS 0%"
            # badge would read as "safe", so show nothing instead.
            epss = card.get("epss") or 0
            if epss >= 0.005:
                bx += render.badge(draw, bx, 39, "EPSS %d%%" % round(epss * 100), micro,
                                   theme.FG_BRIGHT,
                                   theme.scale(theme.risk_color(epss), 0.45)) + 3
            if card.get("ransomware"):
                render.badge(draw, bx, 39, "RANSOMWARE", micro, theme.FG_BRIGHT,
                             theme.scale(theme.SEVERITY["CRITICAL"], 0.55))

            render.text_right(draw, x + WIDTH - 2, 1, "%d/%d" % (i + 1, len(self.cards)),
                              micro, theme.DIMMER)

        self.layer = layer
        self.scroll = motion.StepList(len(self.cards), WIDTH, visible=1,
                                      dwell=3.2, step_ms=640, hold_end=0.6)
        return True

    def duration(self):
        return max(self.ctx.cfg.get("runtime.min_scene_seconds", 10),
                   min(self.ctx.cfg.get("runtime.max_scene_seconds", 45),
                       self.scroll.cycle_time()))

    def draw_body(self, frame, draw, t):
        self.blit_body(frame, self.layer, self.scroll.offset(t), 0)
