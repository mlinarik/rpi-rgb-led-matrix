"""Render a contact sheet of every screen at several moments in its cycle.

Fast way to check layout without a Pi: python tools/shots.py out.png
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw

from ledsec import config as config_mod
from ledsec import demo
from ledsec.app import App
from ledsec.display import NullDisplay

TIMES = [1.2, 4.0, 9.0]
SCALE = 4


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "shots.png"
    cfg = config_mod.load(None)
    cfg.set("data.cache_dir", os.path.join(tempfile.gettempdir(), "ledsec-shots"))
    app = App(cfg, NullDisplay(128, 64), demo_data=demo.build(), offline=True)

    rows = []
    labels = []
    for scene in app.scenes + [app.boot]:
        if not scene.build(app.store.snapshot()):
            continue
        shots = []
        for t in TIMES:
            frame = scene.render(t)
            app.ticker.set_items(__import__("ledsec.derive", fromlist=["x"]).ticker(
                app.store.snapshot()))
            if scene is not app.boot:
                app.ticker._phase = t * 26.0
                app.ticker.draw(frame, 0)
                app.ticker._last_t = 0
            shots.append(frame)
        rows.append(shots)
        labels.append(scene.title)

    gap = 6
    cell_w, cell_h = 128 * SCALE, 64 * SCALE
    sheet = Image.new("RGB", (len(TIMES) * (cell_w + gap) + gap,
                              len(rows) * (cell_h + gap + 12) + gap), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)
    for r, shots in enumerate(rows):
        y = gap + r * (cell_h + gap + 12)
        draw.text((gap, y), labels[r], fill=(200, 200, 210))
        for c, frame in enumerate(shots):
            sheet.paste(frame.resize((cell_w, cell_h), Image.NEAREST),
                        (gap + c * (cell_w + gap), y + 12))
    sheet.save(out)
    print("wrote", out, sheet.size)


if __name__ == "__main__":
    main()
