"""Bitmap font loading.

X11 BDF fonts are used rather than TTF: at 6-10px an antialiased outline font
turns to mush on an LED panel, while these render one LED per pixel. Pillow
cannot read BDF directly at draw time, so each face is compiled once to
Pillow's own .pil/.pbm format and cached on disk.
"""
from __future__ import annotations

import logging
import os

from PIL import ImageFont

try:
    from PIL import BdfFontFile
except ImportError:  # pragma: no cover
    BdfFontFile = None

log = logging.getLogger(__name__)

# logical name -> (bdf file, cell width, cell height)
# All of these are fixed-pitch, so width maths is exact and free.
SPECS = {
    "micro": ("tom-thumb.bdf", 4, 6),
    "tiny": ("4x6.bdf", 4, 6),
    "small": ("5x7.bdf", 5, 7),
    "body": ("6x10.bdf", 6, 10),
    "bold": ("6x13B.bdf", 6, 13),
    "medium": ("7x13.bdf", 7, 13),
    "medium_bold": ("7x14B.bdf", 7, 14),
    "large": ("9x18.bdf", 9, 18),
    "huge": ("10x20.bdf", 10, 20),
}

_PKG_FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")


class Font:
    """A fixed-pitch bitmap face plus cheap metrics."""

    __slots__ = ("name", "pil", "cw", "ch", "_fallback")

    def __init__(self, name: str, pil_font, cw: int, ch: int, fallback: bool = False):
        self.name = name
        self.pil = pil_font
        self.cw = cw
        self.ch = ch
        self._fallback = fallback

    def width(self, text: str) -> int:
        if self._fallback:
            try:
                return int(self.pil.getlength(text))
            except Exception:
                return len(text) * self.cw
        return len(text) * self.cw

    def fits(self, text: str, max_w: int) -> bool:
        return self.width(text) <= max_w

    def max_chars(self, max_w: int) -> int:
        return max(0, int(max_w // self.cw))


class FontBook:
    def __init__(self, font_dir: str = "", cache_dir: str = ""):
        self.font_dir = font_dir or _PKG_FONTS
        self.cache_dir = cache_dir or os.path.join(self.font_dir, ".compiled")
        self._cache: dict[str, Font] = {}

    def get(self, name: str) -> Font:
        if name in self._cache:
            return self._cache[name]
        spec = SPECS.get(name)
        if spec is None:
            raise KeyError("unknown font %r" % name)
        filename, cw, ch = spec
        font = self._load(filename, cw, ch)
        self._cache[name] = font
        return font

    def _load(self, filename: str, cw: int, ch: int) -> Font:
        src = os.path.join(self.font_dir, filename)
        stem = os.path.splitext(filename)[0]
        compiled = os.path.join(self.cache_dir, stem + ".pil")
        try:
            if not os.path.exists(compiled):
                self._compile(src, compiled)
            return Font(stem, ImageFont.load(compiled), cw, ch)
        except Exception as exc:
            log.warning("font %s unavailable (%s); falling back to Pillow default", filename, exc)
            return Font(stem, ImageFont.load_default(), cw, ch, fallback=True)

    def _compile(self, src: str, out: str) -> None:
        if BdfFontFile is None:
            raise RuntimeError("Pillow build lacks BdfFontFile")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(src, "rb") as fh:
            BdfFontFile.BdfFontFile(fh).save(out)


_default_book: FontBook | None = None


def book(font_dir: str = "", cache_dir: str = "") -> FontBook:
    global _default_book
    if _default_book is None:
        _default_book = FontBook(font_dir, cache_dir)
    return _default_book
