"""Output backends: the real panel chain, plus preview backends for a desktop."""
from __future__ import annotations

import io
import logging
import os
import sys
import threading
import time
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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

        # Pi 5 only: 0 = RP1 RIO backend (faster, more CPU), 1 = RP1 PIO
        # (very low CPU). Ignored on Pi 4 and older, and absent on library
        # builds predating Pi 5 support - hence the guard rather than a
        # straight assignment.
        if hasattr(opts, "rp1_pio"):
            opts.rp1_pio = int(d.get("rp1_pio", 0))
        elif int(d.get("rp1_pio", 0)):
            log.warning("rp1_pio requested but this build of rpi-rgb-led-matrix "
                        "predates Pi 5 support; update /opt/rpi-rgb-led-matrix")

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


class _StreamHandler(BaseHTTPRequestHandler):
    """Minimal MJPEG server. One handler instance per connection."""

    protocol_version = "HTTP/1.1"

    def __init__(self, *args, display=None, **kw):
        self.display = display
        super().__init__(*args, **kw)

    def log_message(self, fmt, *args):  # silence per-request access log spam
        pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._page()
        elif self.path == "/stream":
            self._stream()
        elif self.path == "/frame.jpg":
            self._one_frame()
        elif self.path == "/healthz":
            self._health()
        else:
            self.send_error(404)

    def _health(self):
        ok = self.display.has_frame()
        body = b"ok" if ok else b"starting"
        self.send_response(200 if ok else 503)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _one_frame(self):
        jpg = self.display.latest_jpeg()
        if jpg is None:
            self.send_error(503, "no frame yet")
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(jpg)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(jpg)

    def _stream(self):
        boundary = "ledsecframe"
        self.send_response(200)
        self.send_header("Age", "0")
        self.send_header("Cache-Control", "no-store, must-revalidate")
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=%s" % boundary)
        self.end_headers()
        try:
            last_id = -1
            while True:
                jpg, frame_id = self.display.wait_frame(last_id, timeout=2.0)
                if jpg is None:
                    continue  # timed out waiting - loop so the socket is still probed
                last_id = frame_id
                self.wfile.write(b"--%s\r\n" % boundary.encode())
                self.wfile.write(b"Content-Type: image/jpeg\r\n")
                self.wfile.write(b"Content-Length: %d\r\n\r\n" % len(jpg))
                self.wfile.write(jpg)
                self.wfile.write(b"\r\n")
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _page(self):
        body = PAGE_HTML.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


PAGE_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>ledsec preview</title>
<style>
  html,body{height:100%;margin:0;background:#0a0b0d;color:#c4d0de;
    font:13px/1.4 -apple-system,Segoe UI,sans-serif;
    display:flex;flex-direction:column;align-items:center;justify-content:center}
  h1{font-size:13px;letter-spacing:.08em;color:#5c7080;font-weight:600;
    text-transform:uppercase;margin:0 0 14px}
  .bezel{background:#050506;padding:14px;border-radius:6px;
    box-shadow:0 0 0 1px #1a222e, 0 20px 60px -20px #000}
  img{display:block;image-rendering:pixelated;image-rendering:crisp-edges}
  p{color:#3a4656;margin-top:14px;font-size:11px}
  a{color:#3ebe8e}
</style></head>
<body>
  <h1>ledsec &middot; live preview</h1>
  <div class="bezel"><img src="/stream" alt="board output"></div>
  <p>refreshing continuously &middot; <a href="/frame.jpg">single frame</a></p>
</body></html>"""


class WebDisplay(Display):
    """Serves the board as an MJPEG stream, for watching it in a browser
    when there is no physical panel attached (e.g. inside a container).

    A thin bezel gutter is drawn between the two 64px halves so the preview
    still reads as two chained panels rather than one continuous strip.
    """

    def __init__(self, width: int, height: int, port: int = 8080, scale: int = 6,
                 stream_fps: float = 20.0, panel_width: int = 64, quality: int = 85):
        self.width = width
        self.height = height
        self.scale = max(1, scale)
        self.panel_x = panel_width * self.scale
        self.quality = quality
        self.min_interval = 1.0 / max(1.0, stream_fps)

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._jpeg: bytes | None = None
        self._frame_id = 0
        self._last_push = 0.0

        self._server = ThreadingHTTPServer(("0.0.0.0", port), partial(_StreamHandler, display=self))
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, name="ledsec-web",
                                        daemon=True)
        self._thread.start()
        log.info("web preview on http://0.0.0.0:%d/ (%dx%d @ %dx)", port, width, height, self.scale)

    def push(self, image: Image.Image) -> None:
        now = time.monotonic()
        if now - self._last_push < self.min_interval:
            return
        self._last_push = now

        frame = image
        if self.scale > 1:
            frame = frame.resize((self.width * self.scale, self.height * self.scale), Image.NEAREST)
        if 0 < self.panel_x < frame.width:
            gutter = frame.copy()
            gutter.paste((5, 6, 9), [self.panel_x - 1, 0, self.panel_x + 1, frame.height])
            frame = gutter

        buf = io.BytesIO()
        frame.save(buf, format="JPEG", quality=self.quality)
        jpg = buf.getvalue()

        with self._cond:
            self._jpeg = jpg
            self._frame_id += 1
            self._cond.notify_all()

    def has_frame(self) -> bool:
        with self._lock:
            return self._jpeg is not None

    def latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._jpeg

    def wait_frame(self, last_id: int, timeout: float = 2.0):
        with self._cond:
            if self._frame_id == last_id:
                self._cond.wait(timeout=timeout)
            if self._frame_id == last_id or self._jpeg is None:
                return None, last_id
            return self._jpeg, self._frame_id

    def close(self) -> None:
        self._server.shutdown()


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
    if mode == "web":
        return WebDisplay(w, h, port=kw.get("port", 8080), scale=kw.get("scale", 6),
                          panel_width=d["cols"])
    if mode == "null":
        return NullDisplay(w, h)
    raise ValueError("unknown display mode %r" % mode)
