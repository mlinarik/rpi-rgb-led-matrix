"""Output backends: the real panel chain, plus preview backends for a desktop."""
from __future__ import annotations

import logging
import os
import sys

from PIL import Image

log = logging.getLogger(__name__)


class Display:
    width = 0
    height = 0

    def push(self, image: Image.Image) -> None:
        raise NotImplementedError

    def set_brightness(self, value: int) -> None:
        pass

    def close(self) -> None:
        pass


def _gamma_lut(gamma: float):
    if abs(gamma - 1.0) < 0.01:
        return None
    lut = [min(255, int(round(255.0 * pow(i / 255.0, gamma)))) for i in range(256)]
    return lut * 3


class MatrixDisplay(Display):
    """hzeller/rpi-rgb-led-matrix backend.

    Frames go to an offscreen canvas and are swapped on vsync, so the panel is
    never scanned mid-update - that alone removes most visible tearing.
    """

    def __init__(self, cfg):
        from rgbmatrix import RGBMatrix, RGBMatrixOptions

        d = cfg.raw["display"]
        opts = RGBMatrixOptions()
        opts.rows = d["rows"]
        opts.cols = d["cols"]
        opts.chain_length = d["chain_length"]
        opts.parallel = d["parallel"]
        opts.hardware_mapping = d["hardware_mapping"]
        opts.gpio_slowdown = d["gpio_slowdown"]
        opts.pwm_bits = d["pwm_bits"]
        opts.pwm_lsb_nanoseconds = d["pwm_lsb_nanoseconds"]
        opts.brightness = d["brightness"]
        opts.scan_mode = d["scan_mode"]
        opts.row_address_type = d["row_address_type"]
        opts.multiplexing = d["multiplexing"]
        opts.disable_hardware_pulsing = d["disable_hardware_pulsing"]
        opts.drop_privileges = d["drop_privileges"]
        opts.show_refresh_rate = d["show_refresh_rate"]
        if d.get("pixel_mapper"):
            opts.pixel_mapper_config = d["pixel_mapper"]
        if d.get("limit_refresh_hz"):
            opts.limit_refresh_rate_hz = d["limit_refresh_hz"]

        self.matrix = RGBMatrix(options=opts)
        self.canvas = self.matrix.CreateFrameCanvas()
        self.width = d["cols"] * d["chain_length"]
        self.height = d["rows"] * d["parallel"]
        self.rotate = int(d.get("rotate", 0)) % 360
        self.lut = _gamma_lut(float(d.get("gamma", 1.0)))
        log.info("matrix %dx%d mapping=%s", self.width, self.height, d["hardware_mapping"])

    def push(self, image: Image.Image) -> None:
        if self.rotate:
            image = image.rotate(self.rotate, expand=False)
        if self.lut:
            image = image.point(self.lut)
        self.canvas.SetImage(image)
        self.canvas = self.matrix.SwapOnVSync(self.canvas)

    def set_brightness(self, value: int) -> None:
        self.matrix.brightness = max(1, min(100, int(value)))

    def close(self) -> None:
        try:
            self.matrix.Clear()
        except Exception:
            pass


class TerminalDisplay(Display):
    """ANSI half-block preview. Two pixel rows per text row."""

    BLOCK = "▀"

    def __init__(self, width: int, height: int, scale: int = 1):
        self.width = width
        self.height = height
        self.scale = scale
        self._first = True

    def push(self, image: Image.Image) -> None:
        img = image
        if self.scale > 1:
            img = img.resize((self.width * self.scale, self.height * self.scale), Image.NEAREST)
        px = img.load()
        w, h = img.size
        out = ["\x1b[2J\x1b[H" if self._first else "\x1b[H"]
        self._first = False
        for y in range(0, h - 1, 2):
            row = []
            for x in range(w):
                t = px[x, y]
                b = px[x, y + 1]
                row.append("\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm%s"
                           % (t[0], t[1], t[2], b[0], b[1], b[2], self.BLOCK))
            out.append("".join(row) + "\x1b[0m")
        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()

    def close(self) -> None:
        sys.stdout.write("\x1b[0m\n")


class GifDisplay(Display):
    """Collects frames and writes an animated GIF - for reviewing motion off-Pi."""

    def __init__(self, width: int, height: int, path: str, fps: int, scale: int = 4,
                 max_frames: int = 4000):
        self.width = width
        self.height = height
        self.path = path
        self.scale = scale
        self.fps = fps
        self.max_frames = max_frames
        self.frames = []

    def push(self, image: Image.Image) -> None:
        if len(self.frames) >= self.max_frames:
            return
        self.frames.append(
            image.resize((self.width * self.scale, self.height * self.scale), Image.NEAREST)
        )

    def close(self) -> None:
        if not self.frames:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.path)) or ".", exist_ok=True)
        # GIF timing is centisecond-quantised, so decimate to ~25fps rather
        # than emitting 60 frames that browsers will clamp and play slow.
        keep = max(1, int(round(self.fps / 25.0)))
        frames = self.frames[::keep]
        frames[0].save(
            self.path,
            save_all=True,
            append_images=frames[1:],
            duration=int(round(1000.0 * keep / self.fps)),
            loop=0,
            optimize=False,
        )
        print("wrote %s (%d frames)" % (self.path, len(frames)))


class NullDisplay(Display):
    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height

    def push(self, image: Image.Image) -> None:
        pass


def build(cfg, mode: str = "matrix", **kw) -> Display:
    d = cfg.raw["display"]
    w = d["cols"] * d["chain_length"]
    h = d["rows"] * d["parallel"]
    if mode == "matrix":
        return MatrixDisplay(cfg)
    if mode == "terminal":
        return TerminalDisplay(w, h)
    if mode == "gif":
        return GifDisplay(w, h, kw.get("path", "preview.gif"), cfg.get("runtime.fps", 60),
                          scale=kw.get("scale", 4))
    if mode == "null":
        return NullDisplay(w, h)
    raise ValueError("unknown display mode %r" % mode)
