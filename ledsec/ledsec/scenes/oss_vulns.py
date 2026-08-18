"""Screen 2 - OSS / PACKAGE VULNS. Newest reviewed package advisories."""
from __future__ import annotations

from .. import derive, motion, render, theme
from .base import BODY_H, WIDTH, Scene

ROW_H = 23
VISIBLE = 2
MAX_ROWS = 8


class OssVulnsScene(Scene):
    key = "oss_vulns"
    title = "OSS / PACKAGE VULNS"

    def build(self, data):
        self.items = derive.oss_list(data, limit=MAX_ROWS)
        if not self.items:
            return False

        tiny = self.ctx.font("tiny")
        micro = self.ctx.font("micro")
        body = self.ctx.font("body")
        small = self.ctx.font("small")

        # One tall strip, plus a spare row of padding so sub-pixel sampling
        # never reads past the end. Floored at the body height so a short list
        # still fills the viewport.
        layer = self.body_layer(height=max(BODY_H + 2, ROW_H * len(self.items) + 2))
        draw = render.draw_on(layer)

        for i, item in enumerate(self.items):
            y = i * ROW_H
            sev = theme.severity(item["severity"])
            eco = theme.ecosystem(item["ecosystem"])

            # Severity spine on the left edge of every row.
            draw.rectangle([0, y + 1, 1, y + ROW_H - 4], fill=sev)

            bw = render.badge(draw, 5, y + 2, theme.eco_short(item["ecosystem"]), micro,
                              theme.FG_BRIGHT, theme.scale(eco, 0.45))

            score = item.get("score") or 0
            score_text = ("%.1f" % score) if score else item["severity"][:4]
            sw = render.text_right(draw, WIDTH, y + 3, score_text, small, sev)

            name_x = 5 + bw + 3
            name_w = WIDTH - name_x - sw - 4
            render.text(draw, name_x, y + 1, render.ellipsize(item["package"], body, name_w),
                        body, theme.FG_BRIGHT)

            ident = item.get("cve") or item.get("ghsa") or ""
            render.text(draw, 5, y + 13, ident, tiny, theme.mix(theme.DIM, eco, 0.35))
            rng = item.get("range") or ""
            if rng:
                rx = 5 + tiny.width(ident) + 4
                render.text(draw, rx, y + 13, render.ellipsize(rng, tiny, WIDTH - rx - 2),
                            tiny, theme.DIMMER)

            if i < len(self.items) - 1:
                render.hrule(draw, y + ROW_H - 2, 4, WIDTH - 4, theme.RULE)

        self.layer = layer
        self.scroll = motion.StepList(len(self.items), ROW_H, visible=VISIBLE,
                                      dwell=2.4, step_ms=520, hold_end=0.8)
        return True

    def duration(self):
        return max(self.ctx.cfg.get("runtime.min_scene_seconds", 10),
                   min(self.ctx.cfg.get("runtime.max_scene_seconds", 45),
                       self.scroll.cycle_time()))

    def draw_body(self, frame, draw, t):
        self.blit_body(frame, self.layer, 0, self.scroll.offset(t))
