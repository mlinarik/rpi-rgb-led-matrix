"""Entry point.

    sudo python -m ledsec --config /etc/ledsec/config.yaml      # the panels
    python -m ledsec --demo --display terminal                  # desktop preview
    python -m ledsec --demo --display gif --out board.gif --seconds 90
    python -m ledsec --demo --display web --port 8080            # browse to localhost:8080
"""
from __future__ import annotations

import argparse
import logging
import sys

from . import config as config_mod
from . import demo as demo_mod
from . import display as display_mod
from .app import App


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="ledsec", description="Security data board for LED matrices")
    p.add_argument("--config", "-c", default="/etc/ledsec/config.yaml",
                   help="YAML config path (defaults are used if missing)")
    p.add_argument("--display", "-d", default="matrix",
                   choices=["matrix", "terminal", "gif", "web", "null"],
                   help="output backend")
    p.add_argument("--out", default="preview.gif", help="output file for --display gif")
    p.add_argument("--scale", type=int, default=None,
                   help="pixel scale for --display gif/web (default 4 for gif, 6 for web)")
    p.add_argument("--port", type=int, default=8080, help="port for --display web")
    p.add_argument("--seconds", type=float, default=None, help="stop after N seconds")
    p.add_argument("--scene", default=None, help="lock the board to one screen")
    p.add_argument("--demo", action="store_true", help="use bundled sample data, no network")
    p.add_argument("--offline", action="store_true", help="skip the background fetch thread")
    p.add_argument("--fetch-once", action="store_true",
                   help="fetch every source once, print a summary and exit")
    p.add_argument("--brightness", type=int, default=None, help="override panel brightness")
    p.add_argument("--fps", type=int, default=None, help="override target frame rate")
    p.add_argument("--cache-dir", default=None, help="override the data cache directory")
    p.add_argument("--pulse-windows", default=None,
                   help="comma-separated pulse windows, e.g. 24h,7d,30d,1y")
    p.add_argument("--github-token", default=None,
                   help="GitHub token; raises the advisory rate limit and enables the 1y window")
    p.add_argument("--log-level", default=None)
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = config_mod.load(args.config)

    level = args.log_level or cfg.get("log_level", "INFO")
    logging.basicConfig(level=getattr(logging, str(level).upper(), logging.INFO),
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    if args.brightness is not None:
        cfg.set("display.brightness", args.brightness)
    if args.fps is not None:
        cfg.set("runtime.fps", args.fps)
    if args.cache_dir is not None:
        cfg.set("data.cache_dir", args.cache_dir)
    if args.pulse_windows:
        cfg.set("runtime.pulse_windows",
                [w.strip() for w in args.pulse_windows.split(",") if w.strip()])
    if args.github_token:
        cfg.set("data.github_token", args.github_token)
    if args.display != "matrix":
        # Previews should show the palette as designed, not a dimmed panel.
        cfg.set("display.brightness", 100)

    if args.fetch_once:
        return _fetch_once(cfg)

    scale = args.scale
    if scale is None:
        scale = 6 if args.display == "web" else 4

    demo_data = demo_mod.build() if args.demo else None
    display = display_mod.build(cfg, args.display, path=args.out, scale=scale, port=args.port)

    app = App(cfg, display, demo_data=demo_data, only_scene=args.scene,
              offline=args.offline or args.demo)
    app.start_data()
    app.run(max_seconds=args.seconds)
    return 0


def _fetch_once(cfg) -> int:
    from .cache import Cache
    from .store import DataStore

    store = DataStore(cfg, Cache(cfg.get("data.cache_dir", "cache")))
    ok = store.refresh_once()
    data = store.snapshot()
    for name, payload in sorted(data.items()):
        size = len(payload.get("items") or payload.get("recent") or payload.get("top") or [])
        print("%-12s keys=%-3d rows=%d" % (name, len(payload), size))
    if data:
        from . import derive
        pulse = derive.pulse(data)
        print("\npulse:", {k: v for k, v in pulse.items() if k != "spark"})
        threat = derive.threat_of_day(data)
        print("threat:", (threat or {}).get("cve"), "-", (threat or {}).get("title", "")[:70])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
