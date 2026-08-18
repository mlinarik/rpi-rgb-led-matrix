"""The render loop: scene rotation, transitions, ticker and brightness."""
from __future__ import annotations

import datetime as dt
import logging
import os
import signal
import time

from . import derive, render
from .cache import Cache
from .fonts import FontBook
from .scenes import REGISTRY, MessageScene, SceneContext
from .scenes.base import WIDTH
from .scenes.boot import BootScene
from .store import LIVE, OFFLINE, STALE, DataStore
from .ticker import Ticker

log = logging.getLogger(__name__)

STATUS_PIP = {LIVE: None, STALE: (196, 150, 50), OFFLINE: (196, 70, 70)}


def _parse_hhmm(value, default):
    try:
        hh, mm = str(value).split(":")
        return dt.time(int(hh), int(mm))
    except (ValueError, AttributeError):
        return default


class App:
    def __init__(self, cfg, display, demo_data=None, only_scene=None, offline=False):
        self.cfg = cfg
        self.display = display
        self.running = True

        self.cache = Cache(cfg.get("data.cache_dir", "cache"))
        self.fonts = FontBook(cfg.get("fonts.dir", ""), os.path.join(self.cache.dir, "fonts"))
        self.ctx = SceneContext(self.fonts, cfg)

        self.store = DataStore(cfg, self.cache)
        self.offline = offline
        if demo_data is not None:
            self.store.load(demo_data)
        else:
            self.store.prime_from_cache()

        keys = [only_scene] if only_scene else list(cfg.get("scenes") or REGISTRY.keys())
        self.scenes = []
        for key in keys:
            cls = REGISTRY.get(key)
            if cls is None:
                log.warning("unknown scene %r, skipping", key)
                continue
            scene = cls(self.ctx)
            scene.index = len(self.scenes)
            self.scenes.append(scene)
        for scene in self.scenes:
            scene.total = len(self.scenes)

        self.boot = BootScene(self.ctx)
        self.ticker_enabled = bool(cfg.get("runtime.ticker", True))
        self.ticker = Ticker(self.fonts, float(cfg.get("runtime.ticker_speed", 26.0)))

        self.fps = int(cfg.get("runtime.fps", 60))
        self.transition_s = float(cfg.get("runtime.transition_ms", 700)) / 1000.0
        self.transition_fn = render.TRANSITIONS.get(
            cfg.get("runtime.transition", "crossfade"), render.crossfade)

        self.current = None
        self.current_index = -1
        self.scene_started = 0.0
        self.scene_duration = 0.0
        self.built_revision = -1
        self.prev_frame = None
        self.transition_until = 0.0
        self.ticker_revision = -1

        self._day_brightness = int(cfg.get("display.brightness", 55))
        self._brightness_applied = None
        self._last_brightness_check = 0.0

        signal.signal(signal.SIGINT, self._signal)
        signal.signal(signal.SIGTERM, self._signal)

    def _signal(self, *_args):
        log.info("shutdown requested")
        self.running = False

    def start_data(self):
        if not self.offline:
            self.store.start()

    def _boot_status(self):
        if self.store.status == OFFLINE:
            return "WAITING FOR NETWORK"
        if self.store.has_data():
            return "LOADING FEEDS"
        return "FETCHING INTEL"

    # --- scene rotation -----------------------------------------------------

    def _advance(self, now):
        """Move to the next screen that has something to display."""
        data = self.store.snapshot()
        revision = self.store.revision
        count = len(self.scenes)

        picked = None
        for step in range(1, count + 1):
            candidate = self.scenes[(self.current_index + step) % count]
            try:
                if candidate.build(data):
                    picked = candidate
                    break
            except Exception:
                log.exception("scene %s failed to build", candidate.key)

        if picked is None:
            picked = MessageScene(self.ctx, "LEDSEC", ["NO DATA", "CHECK CONNECTION"])
            picked.build(data)
        else:
            self.current_index = self.scenes.index(picked)

        self.current = picked
        self.built_revision = revision
        self.scene_started = now
        self.scene_duration = picked.duration()

    def _maybe_update_ticker(self):
        if not self.ticker_enabled:
            return
        revision = self.store.revision
        if revision == self.ticker_revision:
            return
        self.ticker_revision = revision
        items = derive.ticker(self.store.snapshot()) or ["LEDSEC", "WAITING FOR DATA"]
        self.ticker.set_items(items)

    # --- brightness ---------------------------------------------------------

    def _apply_brightness(self, now):
        if now - self._last_brightness_check < 20:
            return
        self._last_brightness_check = now
        night = self.cfg.get("runtime.night_mode") or {}
        value = self._day_brightness
        if night.get("enabled"):
            start = _parse_hhmm(night.get("start", "22:30"), dt.time(22, 30))
            end = _parse_hhmm(night.get("end", "07:00"), dt.time(7, 0))
            current = dt.datetime.now().time()
            if start > end:
                in_night = current >= start or current < end
            else:
                in_night = start <= current < end
            if in_night:
                value = int(night.get("brightness", 22))
        if value != self._brightness_applied:
            self.display.set_brightness(value)
            self._brightness_applied = value
            log.info("brightness -> %d", value)

    # --- loop ---------------------------------------------------------------

    def run(self, max_seconds=None):
        period = 1.0 / max(1, self.fps)
        start = time.perf_counter()
        next_frame = start
        splash_min = float(self.cfg.get("runtime.splash_seconds", 2.5))
        booted = False

        while self.running:
            now = time.perf_counter()
            elapsed = now - start
            if max_seconds is not None and elapsed >= max_seconds:
                break

            self._apply_brightness(now)
            self._maybe_update_ticker()

            if not booted:
                if self.store.has_data() and elapsed >= splash_min:
                    booted = True
                    self._advance(now)
                    self.prev_frame = None
                else:
                    self.boot.set_status(self._boot_status())
                    self.display.push(self.boot.render(elapsed))
                    next_frame = self._pace(next_frame, period)
                    continue

            self.display.push(self._compose(now))
            next_frame = self._pace(next_frame, period)

        self.shutdown()

    def _compose(self, now):
        scene_t = now - self.scene_started

        # Rotate when the screen has had its time, never mid-transition.
        if scene_t >= self.scene_duration and now >= self.transition_until:
            self.prev_frame = self._safe_render(self.current, scene_t)
            self._advance(now)
            self.transition_until = now + self.transition_s
            scene_t = 0.0

        frame = self._safe_render(self.current, scene_t)

        if now < self.transition_until and self.prev_frame is not None:
            progress = 1.0 - (self.transition_until - now) / self.transition_s
            frame = self.transition_fn(self.prev_frame, frame, progress)

        if self.ticker_enabled:
            self.ticker.draw(frame, now)

        pip = STATUS_PIP.get(self.store.status)
        if pip:
            render.draw_on(frame).point((WIDTH - 1, 0), fill=pip)
        return frame

    def _safe_render(self, scene, t):
        try:
            return scene.render(t)
        except Exception:
            log.exception("scene %s failed to render", getattr(scene, "key", "?"))
            fallback = MessageScene(self.ctx, "LEDSEC", ["RENDER ERROR", str(scene.key)])
            fallback.build({})
            return fallback.render(t)

    @staticmethod
    def _pace(next_frame, period):
        next_frame += period
        delay = next_frame - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        elif delay < -period * 4:
            # Fell a long way behind (cold start, GC pause): resync rather than
            # sprinting through a backlog of frames.
            next_frame = time.perf_counter()
        return next_frame

    def shutdown(self):
        self.store.stop()
        self.display.close()
        log.info("stopped")
