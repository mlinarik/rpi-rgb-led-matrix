"""Splash shown from the moment the service starts until real data is ready."""
from __future__ import annotations

from .. import motion, render, theme
from .base import BODY_H, BODY_Y, HEIGHT, WIDTH, Scene


class BootScene(Scene):
    key = "boot"
    title = "LEDSEC"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.status = "STARTING"

    def build(self, data):
        return True

    def chrome(self):
        # Full-bleed: the splash owns the whole panel, no header or ticker.
        img = render.new_image(WIDTH, HEIGHT)
        self._chrome = img
        return img

    def set_status(self, text: str) -> None:
        self.status = text

    def render(self, t):
        frame = render.new_image(WIDTH, HEIGHT)
        draw = render.draw_on(frame)
        big = self.ctx.font("large")
        small = self.ctx.font("small")
        tiny = self.ctx.font("tiny")

        appear = motion.ease_out(min(1.0, t / 0.6))
        word_y = int(round(16 + (1 - appear) * 6))
        render.text_center(draw, WIDTH // 2, word_y, "LEDSEC", big,
                           theme.scale(self.accent, 0.35 + 0.65 * appear))
        render.text_center(draw, WIDTH // 2, 37, "SECURITY WIRE", small,
                           theme.scale(theme.DIM, appear))

        dots = "." * (int(t * 2) % 4)
        render.text_center(draw, WIDTH // 2, 50, self.status + dots, tiny, theme.DIMMER)

        # Sweep line under the wordmark: a moving highlight rather than a
        # spinner, so it reads as loading without flickering.
        y = 33
        head = (t * 46.0) % (WIDTH + 40) - 20
        for dx in range(-18, 1):
            x = int(head + dx)
            if 0 <= x < WIDTH:
                fade = (dx + 18) / 18.0
                draw.point((x, y), fill=theme.scale(self.accent, 0.10 + 0.55 * fade))
        return frame

    def draw_body(self, frame, draw, t):
        pass
