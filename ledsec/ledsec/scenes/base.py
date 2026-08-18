"""Scene framework and the shared chrome every screen wears.

Layout of the 128x64 canvas:

      y 0.. 7   header   - accent tab, screen name, position dots
      y 8       hairline - accent-tinted divider
      y 10..55  body     - the screen's own 128x46 area
      y 56      hairline
      y 57..63  ticker   - continuous strip, owned by the app, not the scene

Screens build their expensive pixels once in build() and only move them in
render(), which is what keeps a Pi comfortably above 60fps.
"""
from __future__ import annotations

from PIL import Image

from .. import motion, render, theme

WIDTH = 128
HEIGHT = 64
HEADER_H = 8
BODY_Y = 10
BODY_H = 46
TICKER_Y = 57
TICKER_H = 7


class SceneContext:
    def __init__(self, fonts, cfg):
        self.fonts = fonts
        self.cfg = cfg
        self.index = 0
        self.total = 1

    def font(self, name):
        return self.fonts.get(name)


class Scene:
    key = "scene"
    title = "SCENE"
    #: Screens that scroll compute their own runtime; this is the fallback.
    fixed_duration = None

    def __init__(self, ctx: SceneContext):
        self.ctx = ctx
        self.accent = theme.ACCENT.get(self.key, theme.ACCENT["appsec_pulse"])
        self.index = 0
        self.total = 1
        self._chrome = None
        self._status = "live"

    # --- lifecycle ----------------------------------------------------------

    def build(self, data: dict) -> bool:
        """Prepare static layers. Return False to be skipped this rotation."""
        raise NotImplementedError

    def duration(self) -> float:
        cfg = self.ctx.cfg
        base = self.fixed_duration or cfg.get("runtime.scene_seconds", 20)
        lo = cfg.get("runtime.min_scene_seconds", 10)
        hi = cfg.get("runtime.max_scene_seconds", 45)
        return max(lo, min(hi, base))

    def render(self, t: float) -> Image.Image:
        frame = self._chrome.copy() if self._chrome else self.chrome()
        draw = render.draw_on(frame)
        self.draw_body(frame, draw, t)
        return frame

    def draw_body(self, frame, draw, t: float) -> None:
        raise NotImplementedError

    # --- chrome -------------------------------------------------------------

    def chrome(self) -> Image.Image:
        img = render.new_image(WIDTH, HEIGHT)
        draw = render.draw_on(img)
        small = self.ctx.font("small")

        # Accent tab on the left of the header, and the screen name.
        draw.rectangle([0, 0, 1, 6], fill=self.accent)
        render.text(draw, 4, 0, self.title, small, theme.FG_BRIGHT)

        # Position dots, right-aligned; dim pip on the far left means stale data.
        render.dot_row(draw, WIDTH - 1, 3, self.total, self.index,
                       self.accent, theme.DIMMER)

        render.hrule(draw, HEADER_H, 0, WIDTH - 1, theme.mix(theme.RULE, self.accent, 0.30))
        render.hrule(draw, TICKER_Y - 1, 0, WIDTH - 1, theme.RULE)
        self._chrome = img
        return img

    def invalidate_chrome(self) -> None:
        self._chrome = None

    # --- helpers ------------------------------------------------------------

    def body_layer(self, height: int = BODY_H, width: int = WIDTH) -> Image.Image:
        return render.new_image(width, height)

    def blit_body(self, frame, layer, x: float = 0.0, y: float = 0.0) -> None:
        """Copy a window of a prepared layer into the body area, sub-pixel exact."""
        window = render.crop_smooth(layer, x, y, WIDTH, BODY_H)
        frame.paste(window, (0, BODY_Y))

    def fade_in(self, t: float, dur: float = 0.35) -> float:
        return motion.smoothstep(0.0, dur, t)


class MessageScene(Scene):
    """Fallback shown when a screen has nothing to say."""

    key = "appsec_pulse"
    title = "LEDSEC"

    def __init__(self, ctx, title: str, lines):
        super().__init__(ctx)
        self.title = title
        self.lines = list(lines)

    def build(self, data):
        return True

    def draw_body(self, frame, draw, t):
        body = self.ctx.font("body")
        y = BODY_Y + (BODY_H - len(self.lines) * (body.ch + 2)) // 2
        for i, line in enumerate(self.lines):
            colour = theme.FG if i == 0 else theme.DIM
            render.text_center(draw, WIDTH // 2, y + i * (body.ch + 2), line, body, colour)
