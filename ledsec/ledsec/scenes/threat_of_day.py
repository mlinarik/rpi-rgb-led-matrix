"""Screen 6 - THREAT OF THE DAY. One item, held long enough to actually read."""
from __future__ import annotations

from .. import derive, motion, render, theme
from .base import BODY_H, BODY_Y, WIDTH, Scene

DESC_Y = 32
DESC_LINE_H = 7
DESC_VISIBLE = 2


class ThreatOfDayScene(Scene):
    key = "threat_of_day"
    title = "THREAT OF THE DAY"

    def build(self, data):
        self.threat = derive.threat_of_day(data)
        if not self.threat:
            return False

        tiny = self.ctx.font("tiny")
        micro = self.ctx.font("micro")
        small = self.ctx.font("small")
        head = self.ctx.font("medium_bold")
        t = self.threat

        layer = self.body_layer()
        draw = render.draw_on(layer)

        render.text(draw, 6, 0, t.get("cve", ""), head, self.accent)

        who = " ".join(p for p in (t.get("vendor", ""), t.get("product", "")) if p)
        render.text(draw, 6, 15, render.ellipsize(who.upper(), small, WIDTH - 8),
                    small, theme.FG_BRIGHT)

        bx = 6
        sev = t.get("severity", "UNKNOWN")
        bx += render.badge(draw, bx, 23, sev[:8], micro, theme.FG_BRIGHT,
                           theme.scale(theme.severity(sev), 0.5)) + 3
        epss = t.get("epss") or 0
        if epss:
            bx += render.badge(draw, bx, 23, "EPSS %d%%" % round(epss * 100), micro,
                               theme.FG_BRIGHT, theme.scale(theme.risk_color(epss), 0.5)) + 3
        if t.get("ransomware"):
            bx += render.badge(draw, bx, 23, "RANSOM", micro, theme.FG_BRIGHT,
                               theme.scale(theme.SEVERITY["CRITICAL"], 0.55)) + 3
        elif t.get("kev"):
            bx += render.outline_badge(draw, bx, 23, "KEV", micro,
                                       theme.ACCENT["new_kev"]) + 3

        desc = (t.get("desc") or t.get("title") or "").strip()
        self.lines = render.wrap(desc, tiny, WIDTH - 9, max_lines=8) or ["No description."]
        self.desc_layer = render.new_image(
            WIDTH, max(DESC_LINE_H * DESC_VISIBLE + 2, DESC_LINE_H * len(self.lines) + 2))
        ddraw = render.draw_on(self.desc_layer)
        for i, line in enumerate(self.lines):
            render.text(ddraw, 6, i * DESC_LINE_H, line, tiny, theme.DIM)

        self.base = layer
        self.desc_scroll = motion.StepList(len(self.lines), DESC_LINE_H, visible=DESC_VISIBLE,
                                           dwell=2.6, step_ms=420, hold_end=1.0)
        return True

    def duration(self):
        want = max(14.0, self.desc_scroll.cycle_time() + 1.0)
        return max(self.ctx.cfg.get("runtime.min_scene_seconds", 10),
                   min(self.ctx.cfg.get("runtime.max_scene_seconds", 45), want))

    def draw_body(self, frame, draw, t):
        frame.paste(self.base, (0, BODY_Y))

        # Breathing accent spine - the only element on the board that moves
        # while everything else is still, so the screen never reads as frozen.
        glow = motion.pulse(t, period=3.2, low=0.35, high=1.0)
        draw.rectangle([0, BODY_Y, 2, BODY_Y + BODY_H - 1], fill=theme.scale(self.accent, glow))

        window = render.crop_smooth(self.desc_layer, 0, self.desc_scroll.offset(t),
                                    WIDTH, DESC_LINE_H * DESC_VISIBLE)
        frame.paste(window, (0, BODY_Y + DESC_Y))
