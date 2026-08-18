"""Background data acquisition.

The render loop reads a snapshot dict and never touches the network. A refresh
that fails leaves the previous (or cached) payload in place, so a dropped
uplink degrades to slightly stale numbers rather than a blank panel.
"""
from __future__ import annotations

import copy
import logging
import threading
import time

from . import net
from .sources import ALL, FetchContext

log = logging.getLogger(__name__)

BOOT = "boot"
LIVE = "live"
STALE = "stale"
OFFLINE = "offline"


class DataStore:
    def __init__(self, cfg, cache):
        self.cfg = cfg
        self.cache = cache
        self._lock = threading.RLock()
        self._data: dict = {}
        self._revision = 0
        self._status = BOOT
        self._last_ok = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sources = [cls() for cls in ALL if cls().applies(cfg)]

    # --- readers ------------------------------------------------------------

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def age(self) -> float:
        with self._lock:
            return time.time() - self._last_ok if self._last_ok else float("inf")

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data)

    def has_data(self) -> bool:
        with self._lock:
            return bool(self._data)

    # --- writers ------------------------------------------------------------

    def prime_from_cache(self) -> bool:
        """Load the last good payloads so the board draws real data at boot."""
        loaded = {}
        for source in self._sources:
            payload = self.cache.read(source.name)
            if payload:
                loaded[source.name] = payload
        if not loaded:
            return False
        with self._lock:
            self._data.update(loaded)
            self._revision += 1
            self._status = STALE
        log.info("primed %d source(s) from cache", len(loaded))
        return True

    def load(self, data: dict) -> None:
        """Inject a payload directly (demo mode, tests)."""
        with self._lock:
            self._data = copy.deepcopy(data)
            self._revision += 1
            self._status = LIVE
            self._last_ok = time.time()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="ledsec-fetch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def refresh_once(self) -> bool:
        sess = net.session(self.cfg.get("data.user_agent", "ledsec"))
        try:
            return self._refresh(sess)
        finally:
            sess.close()

    # --- internals ----------------------------------------------------------

    def _refresh(self, sess) -> bool:
        results = self.snapshot()
        ok_any = False
        for source in self._sources:
            if self._stop.is_set():
                break
            ctx = FetchContext(sess, self.cfg, results)
            try:
                started = time.monotonic()
                payload = source.fetch(ctx)
                if payload:
                    results[source.name] = payload
                    self.cache.write(source.name, payload)
                    ok_any = True
                    log.info("%s refreshed in %.1fs", source.name, time.monotonic() - started)
            except Exception as exc:
                log.warning("%s fetch failed: %s", source.name, exc)

        if ok_any:
            with self._lock:
                self._data = results
                self._revision += 1
                self._last_ok = time.time()
                self._status = LIVE
        return ok_any

    def _loop(self) -> None:
        sess = net.session(self.cfg.get("data.user_agent", "ledsec"))
        interval = float(self.cfg.get("data.refresh_seconds", 900))
        retry = float(self.cfg.get("data.retry_seconds", 60))
        backoff = retry
        while not self._stop.is_set():
            ok = self._refresh(sess)
            if ok:
                backoff = retry
                wait = interval
            else:
                # Nothing came back. Mark the board stale if we ever had data,
                # offline if we never did, and back off politely.
                with self._lock:
                    self._status = STALE if self._data else OFFLINE
                wait = backoff
                backoff = min(backoff * 2, interval)
            self._stop.wait(wait)
        sess.close()
