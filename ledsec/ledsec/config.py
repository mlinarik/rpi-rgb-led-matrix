"""Configuration loading: layered defaults + YAML override."""
from __future__ import annotations

import copy
import logging
import os

try:
    import yaml
except ImportError:  # pragma: no cover - yaml is a hard dep in production
    yaml = None

log = logging.getLogger(__name__)

DEFAULTS = {
    "display": {
        # Two 64x64 panels chained left-to-right => 128x64 logical canvas.
        "rows": 64,
        "cols": 64,
        "chain_length": 2,
        "parallel": 1,
        # 'regular' for direct GPIO wiring, 'adafruit-hat' for the Adafruit
        # HAT/Bonnet, 'adafruit-hat-pwm' if you did the PWM quality mod.
        "hardware_mapping": "regular",
        "gpio_slowdown": 4,
        "pwm_bits": 11,
        "pwm_lsb_nanoseconds": 130,
        "brightness": 55,
        "limit_refresh_hz": 150,
        "scan_mode": 0,
        "row_address_type": 0,
        "multiplexing": 0,
        "pixel_mapper": "",
        "disable_hardware_pulsing": False,
        "drop_privileges": False,
        "show_refresh_rate": False,
        # Extra software gamma. The library already applies a CIE1931
        # luminance curve, so 1.0 (off) is the right default.
        "gamma": 1.0,
        "rotate": 0,
        # Pi 5 only: 0 = RP1 RIO (default, faster), 1 = RP1 PIO (low CPU).
        "rp1_pio": 0,
    },
    "runtime": {
        "fps": 60,
        "scene_seconds": 20,
        "min_scene_seconds": 10,
        "max_scene_seconds": 45,
        "transition_ms": 700,
        "transition": "crossfade",  # crossfade | push | fade_black
        # Time windows the AppSec Pulse screen steps through, in order.
        "pulse_windows": ["24h", "7d", "30d", "1y"],
        "ticker": True,
        "ticker_speed": 26.0,  # pixels/second
        "splash_seconds": 2.5,
        "night_mode": {
            "enabled": True,
            "start": "22:30",
            "end": "07:00",
            "brightness": 22,
        },
    },
    "scenes": [
        "appsec_pulse",
        "oss_vulns",
        "new_kev",
        "exploit_risk",
        "cwe_trends",
        "threat_of_day",
    ],
    "data": {
        "cache_dir": "/var/lib/ledsec/cache",
        "refresh_seconds": 900,
        "retry_seconds": 60,
        "http_timeout": 20,
        "user_agent": "ledsec/1.0 (+https://github.com/) LED status board",
        # Optional. Raises GitHub's 60/hr unauthenticated limit to 5000/hr.
        "github_token": "",
        # Optional. Raises NVD's rate limit; NVD is only used for CWE trends
        # when enable_nvd is true.
        "nvd_api_key": "",
        "enable_nvd": False,
        # The 1y pulse window needs ~120 requests, so it only runs when a
        # github_token is set ("auto"). Force with "always", disable with
        # "never". Walked on a slow cadence and carried forward in between.
        "advisory_year": "auto",
        "advisory_year_refresh_seconds": 43200,
        "advisory_year_pages": 140,
        "feeds": [
            "https://www.cisa.gov/cybersecurity-advisories/all.xml",
            "https://feeds.feedburner.com/TheHackersNews",
            "https://www.bleepingcomputer.com/feed/",
            "https://portswigger.net/research/rss",
        ],
    },
    "fonts": {"dir": ""},
    "log_level": "INFO",
}


#: Secrets that can come from the environment instead of the config file.
#: Each also accepts a <VAR>_FILE variant pointing at a file holding the value,
#: which is how Docker secrets and systemd LoadCredential= deliver them.
SECRET_ENV = {
    "data.github_token": "LEDSEC_GITHUB_TOKEN",
    "data.nvd_api_key": "LEDSEC_NVD_API_KEY",
}


def _read_secret_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read().strip()


def apply_env(cfg) -> dict:
    """Overlay secrets from the environment onto a loaded config.

    Precedence is <VAR>_FILE, then <VAR>, then whatever the YAML held. The
    file form is preferred because a value passed that way never appears in
    `docker inspect`, `ps`, or the unit file.

    Returns {config path: source} for logging, so an operator can see which
    spot a token was actually picked up from.
    """
    sources = {}
    for path, var in SECRET_ENV.items():
        value = None
        file_path = (os.environ.get(var + "_FILE") or "").strip()
        if file_path:
            try:
                value = _read_secret_file(file_path)
                sources[path] = var + "_FILE"
            except OSError as exc:
                log.warning("%s points at %s which could not be read: %s",
                            var + "_FILE", file_path, exc)
                value = None
        if not value:
            env_value = (os.environ.get(var) or "").strip()
            if env_value:
                value = env_value
                sources[path] = var
        if value:
            cfg.set(path, value)
    return sources


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Config:
    def __init__(self, data: dict):
        self._d = data

    def get(self, path: str, default=None):
        node = self._d
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, path: str, value) -> None:
        parts = path.split(".")
        node = self._d
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value

    @property
    def raw(self) -> dict:
        return self._d


def load(path: str | None = None) -> Config:
    data = DEFAULTS
    if path and os.path.exists(path):
        if yaml is None:
            raise RuntimeError("PyYAML is required to read %s" % path)
        with open(path, "r", encoding="utf-8") as fh:
            data = deep_merge(DEFAULTS, yaml.safe_load(fh) or {})
    else:
        data = copy.deepcopy(DEFAULTS)
    return Config(data)
