"""Drawing primitives for a 128x64 canvas."""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from . import theme


# X11 bitmap fonts carry ASCII only, and feed titles are full of smart quotes
# and dashes. Every substitution below is length-preserving so that width maths
# stays exact whether or not a string has been cleaned yet.
_SUBS = {
    "‘": "'", "’": "'", "‚": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "–": "-", "—": "-", "‐": "-", "‑": "-", "−": "-",
    "…": ".", "•": "*", "·": "*", " ": " ", " ": " ",
    "→": ">", "←": "<", "×": "x", "°": "*", "™": "~",
    "®": "~", "©": "~", "€": "E", "£": "L",
}
_SUB_ORD = {ord(k): v for k, v in _SUBS.items()}


@lru_cache(maxsize=4096)
def clean(s: str) -> str:
    """Fold arbitrary text down to renderable ASCII, one char in, one char out."""
    if not s:
        return ""
    out = []
    for ch in s:
        o = ord(ch)
        if 32 <= o <= 126:
            out.append(ch)
        else:
            out.append(_SUB_ORD.get(o, "?"))
    return "".join(out)


def new_image(w: int, h: int, color=theme.BG) -> Image.Image:
    return Image.new("RGB", (w, h), color)


def draw_on(img: Image.Image) -> ImageDraw.ImageDraw:
    return ImageDraw.Draw(img)


def text(draw, x: int, y: int, s: str, font, color) -> int:
    """Draw at top-left of the font cell. Returns the advance width."""
    if not s:
        return 0
    s = clean(s)
    draw.text((x, y), s, font=font.pil, fill=color)
    return font.width(s)


def text_right(draw, right_x: int, y: int, s: str, font, color) -> int:
    w = font.width(s)
    text(draw, right_x - w, y, s, font, color)
    return w


def text_center(draw, cx: int, y: int, s: str, font, color) -> int:
    w = font.width(s)
    text(draw, int(cx - w / 2), y, s, font, color)
    return w


def ellipsize(s: str, font, max_w: int) -> str:
    s = clean(s or "")
    if font.width(s) <= max_w:
        return s
    n = font.max_chars(max_w)
    if n <= 2:
        return s[:max(0, n)]
    return s[: n - 2] + ".." 


def wrap(s: str, font, max_w: int, max_lines: int = 99) -> list[str]:
    words = clean(s or "").split()
    lines: list[str] = []
    cur = ""
    for word in words:
        cand = word if not cur else cur + " " + word
        if font.width(cand) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = word
            while font.width(cur) > max_w and len(cur) > 1:
                lines.append(cur[: font.max_chars(max_w)])
                cur = cur[font.max_chars(max_w):]
        if len(lines) >= max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]


def hrule(draw, y: int, x0: int, x1: int, color=theme.RULE) -> None:
    draw.line([(x0, y), (x1, y)], fill=color)


def vrule(draw, x: int, y0: int, y1: int, color=theme.RULE) -> None:
    draw.line([(x, y0), (x, y1)], fill=color)


def badge(draw, x: int, y: int, label: str, font, fg, bg, pad: int = 2) -> int:
    """Small filled pill. Returns total width consumed."""
    w = font.width(label) + pad * 2
    h = font.ch + 1
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=bg)
    text(draw, x + pad, y + 1, label, font, fg)
    return w


def outline_badge(draw, x: int, y: int, label: str, font, color, pad: int = 2) -> int:
    w = font.width(label) + pad * 2
    h = font.ch + 1
    draw.rectangle([x, y, x + w - 1, y + h - 1], outline=theme.scale(color, 0.55))
    text(draw, x + pad, y + 1, label, font, color)
    return w


def bar(draw, x: int, y: int, w: int, h: int, frac: float, color,
        track=theme.scale(theme.RULE, 1.0)) -> None:
    frac = max(0.0, min(1.0, frac))
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=track)
    fill_w = int(round(w * frac))
    if fill_w >= 1:
        draw.rectangle([x, y, x + fill_w - 1, y + h - 1], fill=color)
    elif frac > 0:
        draw.point((x, y + h // 2), fill=theme.scale(color, 0.7))


def sparkline(draw, x: int, y: int, w: int, h: int, values, color, baseline=None) -> None:
    vals = [float(v) for v in (values or [])]
    if len(vals) < 2:
        return
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    step = (w - 1) / (len(vals) - 1)
    pts = [(x + i * step, y + h - 1 - (v - lo) / span * (h - 1)) for i, v in enumerate(vals)]
    if baseline is not None:
        draw.polygon([(pts[0][0], y + h - 1)] + pts + [(pts[-1][0], y + h - 1)], fill=baseline)
    draw.line(pts, fill=color)
    draw.ellipse([pts[-1][0] - 1, pts[-1][1] - 1, pts[-1][0] + 1, pts[-1][1] + 1], fill=color)


def dot_row(draw, right_x: int, y: int, count: int, active: int, on, off=theme.DIMMER,
            gap: int = 3) -> None:
    """Scene position indicator - a row of 1px dots in the header."""
    total = (count - 1) * gap + 1
    x = right_x - total
    for i in range(count):
        draw.point((x + i * gap, y), fill=on if i == active else off)


# --- sub-pixel sampling -----------------------------------------------------

def crop_smooth(src: Image.Image, x: float, y: float, w: int, h: int) -> Image.Image:
    """Crop at fractional coordinates, blending neighbouring pixel rows/cols.

    This is what removes the stair-stepping from slow scrolls: instead of
    snapping to whole LEDs, a half-pixel offset renders as a 50/50 blend of the
    two positions, which the eye integrates into continuous motion.
    """
    xi = int(math.floor(x))
    yi = int(math.floor(y))
    xf = x - xi
    yf = y - yi
    base = src.crop((xi, yi, xi + w, yi + h))
    if xf > 0.004:
        base = Image.blend(base, src.crop((xi + 1, yi, xi + 1 + w, yi + h)), xf)
    if yf > 0.004:
        lower = src.crop((xi, yi + 1, xi + w, yi + 1 + h))
        if xf > 0.004:
            lower = Image.blend(lower, src.crop((xi + 1, yi + 1, xi + 1 + w, yi + 1 + h)), xf)
        base = Image.blend(base, lower, yf)
    return base


def paste_smooth(dst: Image.Image, src: Image.Image, x: float, y: float) -> None:
    """Paste `src` at fractional position by sampling a padded copy."""
    pad = Image.new("RGB", (src.width + 2, src.height + 2), theme.BG)
    pad.paste(src, (1, 1))
    xi = int(math.floor(x))
    yi = int(math.floor(y))
    frag = crop_smooth(pad, 1 - (x - xi), 1 - (y - yi), src.width + 1, src.height + 1)
    dst.paste(frag, (xi, yi))


# --- transitions ------------------------------------------------------------

def crossfade(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    return Image.blend(a, b, max(0.0, min(1.0, t)))


def push_left(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    w, h = a.size
    off = t * w
    out = new_image(w, h)
    strip = Image.new("RGB", (w * 2, h), theme.BG)
    strip.paste(a, (0, 0))
    strip.paste(b, (w, 0))
    out.paste(crop_smooth(strip, off, 0, w, h), (0, 0))
    return out


def fade_black(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    black = Image.new("RGB", a.size, (0, 0, 0))
    if t < 0.5:
        return Image.blend(a, black, t * 2)
    return Image.blend(black, b, (t - 0.5) * 2)


TRANSITIONS = {"crossfade": crossfade, "push": push_left, "fade_black": fade_black}
