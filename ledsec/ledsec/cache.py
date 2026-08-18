"""Tiny JSON disk cache.

It survives reboots, which is the point: the board can show real data within a
second of power-on instead of waiting for the first fetch of the day.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import time

log = logging.getLogger(__name__)


class Cache:
    def __init__(self, directory: str):
        self.dir = directory
        try:
            os.makedirs(self.dir, exist_ok=True)
            probe = os.path.join(self.dir, ".probe")
            with open(probe, "w") as fh:
                fh.write("1")
            os.remove(probe)
        except OSError as exc:
            log.warning("cache dir %s unusable (%s), using temp dir", self.dir, exc)
            self.dir = os.path.join(tempfile.gettempdir(), "ledsec-cache")
            os.makedirs(self.dir, exist_ok=True)

    def _path(self, name: str) -> str:
        return os.path.join(self.dir, name + ".json")

    def read(self, name: str):
        try:
            with open(self._path(name), "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def write(self, name: str, payload) -> None:
        path = self._path(name)
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
            os.replace(tmp, path)
        except OSError as exc:
            log.warning("cache write failed for %s: %s", name, exc)

    def age(self, name: str) -> float:
        try:
            return time.time() - os.path.getmtime(self._path(name))
        except OSError:
            return float("inf")
