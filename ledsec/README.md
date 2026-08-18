# ledsec

A security-industry data board for two chained 64x64 RGB LED matrices driven by
a Raspberry Pi. It starts on power-on, cycles six screens of live vulnerability
data, and runs unattended.

![all six screens](docs/screens.png)

*Every screen at three moments in its cycle. `docs/motion.gif` shows the transitions and scroll timing in motion.*

```
+--------------------------------+--------------------------------+
|  APPSEC PULSE            oooooo|  panel 1        panel 2        |
|  ADVISORIES 7D  | NEW KEV 7D   |  64x64          64x64          |
|  93             | 4            |  = one 128x64 canvas           |
|  CRIT/HIGH 51%  | 7-DAY VOLUME |  window steps 24h>7d>30d>1y    |
+--------------------------------+--------------------------------+
|  KEV CVE-2026-8037 Progress LoadMaster * EPSS 99.3% * ...       |
+-----------------------------------------------------------------+
```

## The six screens

| # | Screen | Shows | Source |
|---|--------|-------|--------|
| 1 | **APPSEC PULSE** | Advisory count, new KEV, critical/high share and a volume sparkline — stepping through **24h → 7d → 30d → 1y** | GitHub Advisory DB + CISA |
| 2 | **OSS / PACKAGE VULNS** | Newest reviewed package advisories: ecosystem, package, CVSS, affected range | GitHub Advisory DB |
| 3 | **NEW KEV** | Cards for the newest CISA Known Exploited entries, with remediation due date and ransomware flag | CISA KEV catalog |
| 4 | **EXPLOIT RISK** | EPSS probability of exploitation for the CVEs landing right now, ranked | FIRST.org EPSS |
| 5 | **CWE / VULN TRENDS** | Which weakness classes dominate the current window | GitHub Advisory DB (or NVD) |
| 6 | **THREAT OF THE DAY** | One spotlight item, chosen daily by exploitation probability and confirmed exploitation | all of the above |

A ticker runs continuously along the bottom across every screen and through
every transition.

## Data sources

All are public and need no account. Refresh is every 15 minutes by default.

- **CISA KEV** — `cisa.gov/.../known_exploited_vulnerabilities.json`
- **GitHub Advisory Database** — `api.github.com/advisories` (60 req/hr
  unauthenticated, enough for the 24h/7d/30d windows; a token raises it to
  5000/hr and unlocks the 1y window — see *Pulse time windows*)
- **FIRST EPSS** — `api.first.org/data/v1/epss`
- **NVD** — optional, off by default, for a broader CWE histogram
- **RSS** — CISA advisories, The Hacker News, BleepingComputer, PortSwigger
  Research, for the ticker and headline

Every response is cached to disk. On boot the board draws the last known data
immediately and replaces it when the first fetch lands, so a slow or missing
network never leaves a blank panel.

## Hardware

- Raspberry Pi 4 or 3B+ (a Pi Zero 2 W works if you drop `fps` to 40).
  **Pi 5 works too** — upstream added RP1 support; set `display.rp1_pio` to
  `0` (RIO, faster) or `1` (PIO, very low CPU). Note that on a Pi 5 in RIO
  mode `gpio_slowdown` can behave in reverse, so start at 2 and adjust.
- 2 × 64x64 HUB75E panels (5 address lines, A–E), chained: **panel 1 OUT → panel
  2 IN**, with the Pi on panel 1's IN.
- An [Adafruit RGB Matrix Bonnet or HAT](https://www.adafruit.com/product/3211)
  is strongly recommended over hand-wiring. If you hand-wire, follow
  `wiring.md` in the matrix library.
- **The `E` address line.** 64x64 panels need a fifth address line (`E`) that
  32x32 panels do not, and the Adafruit HAT/Bonnet does **not** connect it out
  of the box. You have to solder the jumper on the board — the pad marked
  `E`, bridged to GPIO 8 (or GPIO 4 on some revisions; match whichever pad
  your board labels). Skip this and the panels light up but the bottom half of
  each is garbled or mirrored. This is the single most common 64x64 failure.
- **Power:** each 64x64 panel can pull ~4 A at 5 V, so budget a 5 V 10 A supply.
  Power both panels directly from that supply — never through the Pi's header —
  and tie the grounds together. This board's palette is deliberately dim, so
  real draw sits well under peak, but size the supply for peak anyway.

## Install

On the Pi, as root:

```bash
git clone <this repo> ledsec && cd ledsec
sudo ./install.sh
sudo reboot
```

The installer builds the matrix library, creates a venv at `/opt/ledsec/venv`
with the Python bindings compiled into it, installs the config to
`/etc/ledsec/config.yaml`, warms the data cache, and enables the systemd
service. It also disables the Pi's onboard sound and isolates CPU 3 — both are
required for flicker-free output. Pass `--no-tune` to skip the `/boot` edits.

After the reboot the board comes up on its own. First light is the splash
screen within a couple of seconds of the service starting; real data replaces
it as soon as the cache or the first fetch is ready.

```bash
journalctl -u ledsec -f      # logs
sudo systemctl restart ledsec
```

## Configuration

`/etc/ledsec/config.yaml`. The keys you are most likely to touch:

```yaml
display:
  hardware_mapping: regular   # adafruit-hat if you use the Bonnet/HAT
  gpio_slowdown: 4            # Pi 3: 2, Pi 4: 4, Pi 5: 5 - raise if glitchy
  brightness: 55              # 40-60 is comfortable indoors
  rotate: 0                   # 180 if mounted upside down

runtime:
  scene_seconds: 20           # hold time for non-scrolling screens
  pulse_windows: ["24h", "7d", "30d", "1y"]   # pulse screen steps these
  transition_ms: 700          # crossfade | push | fade_black
  ticker_speed: 26.0          # pixels per second
  night_mode:
    enabled: true
    start: "22:30"
    end: "07:00"
    brightness: 22

scenes:                       # reorder or delete freely
  - appsec_pulse
  - oss_vulns
  - new_kev
  - exploit_risk
  - cwe_trends
  - threat_of_day
```

Restart the service after editing.

## How the motion works

The brief was smooth and easy on the eyes, which drove four decisions:

- **Nothing scrolls continuously except the ticker.** Lists and cards use
  dwell-then-glide: each item sits still for 2.4–3.2 s so it can actually be
  read, then eases one row or one card across with a cubic ease-in-out. Reading
  a moving target is what makes these boards tiring.
- **Sub-pixel sampling.** Motion is computed in fractional pixels and sampled by
  blending the two neighbouring pixel positions (`render.crop_smooth`). A
  half-pixel offset renders as a 50/50 blend instead of snapping to the next
  LED, so a 26 px/s scroll glides rather than stepping. Text is crisp when
  still and smooth when moving.
- **Everything expensive is drawn once.** Each screen renders its text and
  layout into a layer in `build()`; `render()` only moves a window over it.
  Measured cost is 0.01–0.16 ms per frame on a desktop, which leaves a Pi
  enormous headroom at 60 fps.
- **A pre-attenuated palette.** No pure white, no fully saturated primaries,
  near-black background, and 11-bit PWM for smooth low-end gradation. Blue and
  green read hotter than red at the same value, so they are scaled down in
  `theme.py` rather than corrected with panel brightness.

Frames go to an offscreen canvas and are swapped on vsync, and the refresh rate
is pinned with `limit_refresh_hz` so it does not drift with scene complexity.

## Previewing without a Pi

The renderer runs anywhere Pillow does — no matrix library needed.

```bash
pip install -r requirements.txt

python -m ledsec --demo --display terminal          # live ANSI preview
python -m ledsec --demo --display gif --out board.gif --seconds 90
python tools/shots.py sheet.png                     # contact sheet of all screens

python -m ledsec --demo --display terminal --scene new_kev   # one screen
python -m ledsec --fetch-once                       # hit the real feeds, print a summary
```

`--demo` uses bundled sample payloads shaped exactly like the live ones, so
anything that renders in preview renders the same on the panels.

## Running in Docker

There's a fourth display backend, `web`, for exactly this: it serves the
board as an MJPEG stream instead of driving GPIO, so it works in a container
with no attached hardware. It renders a thin bezel gutter between the two
64px halves so the preview still reads as two chained panels.

```bash
docker compose up          # build + run, then open http://localhost:8080
```

or without Compose:

```bash
docker build -t ledsec .
docker run --rm -p 8080:8080 -e LEDSEC_DEMO=true ledsec
```

Everything is controlled through environment variables (see
`docker-entrypoint.sh`):

| Variable | Default | Meaning |
|---|---|---|
| `LEDSEC_DEMO` | `false` | `true` uses bundled sample data, no outbound network |
| `LEDSEC_OFFLINE` | `false` | `true` skips the background fetch thread entirely |
| `LEDSEC_PORT` | `8080` | port the MJPEG server listens on |
| `LEDSEC_SCALE` | `6` | pixel scale of the preview image |
| `LEDSEC_FPS` | `30` | render rate — lower than the panel default since a browser tab doesn't need 60fps |
| `LEDSEC_SCENE` | *(unset)* | lock the board to one screen, e.g. `new_kev` |
| `LEDSEC_PULSE_WINDOWS` | `24h,7d,30d,1y` | time windows the pulse screen steps through |
| `LEDSEC_GITHUB_TOKEN` | *(unset)* | raises the advisory rate limit; required for the `1y` window |
| `LEDSEC_GITHUB_TOKEN_FILE` | *(unset)* | path to a file holding the token — for Docker secrets; keeps it out of `docker inspect` |
| `LEDSEC_NVD_API_KEY` | *(unset)* | only used when `data.enable_nvd` is on |
| `LEDSEC_BRIGHTNESS` | *(unset)* | override brightness (cosmetic only in `web` mode) |
| `LEDSEC_CACHE_DIR` | `/data/cache` | where fetched feed JSON is cached; mount a volume here to persist it |
| `LEDSEC_CONFIG` | `/etc/ledsec/config.yaml` | mount your own file over this path to override scene order, feeds, etc. |

The image never builds or imports the `rgbmatrix` hardware bindings — the
`matrix` backend imports that module lazily inside its own constructor, so a
container that only ever selects `--display web` has no dependency on it.
Health is exposed at `/healthz` and wired into `HEALTHCHECK`; a single
current frame is available at `/frame.jpg` for scripts or monitoring.

Published to `harbor.mlinarik.com/mlinarik/ledsec` as `:latest` and pinned
version tags (e.g. `:1.0.0`, matching `ledsec/__init__.py`).

## Adding a GitHub token

Only needed for the **1y** pulse window (see below). Create one at
<https://github.com/settings/tokens> — a *classic* token with **no scopes
ticked** is enough, since the advisory API is public and the token only lifts
the rate limit from 60 to 5000 requests/hour.

Pick whichever spot matches how you run it:

**On the Pi** — `/etc/ledsec/ledsec.env`, created by the installer as
root-only `0600`. This is why secrets live there instead of in `config.yaml`:
the config stays safe to copy around, diff, and paste into a bug report.

```bash
sudo nano /etc/ledsec/ledsec.env      # LEDSEC_GITHUB_TOKEN=ghp_...
sudo systemctl restart ledsec
```

**In Docker** — a `.env` file next to `docker-compose.yml`, which Compose
reads automatically and which is gitignored:

```bash
cp .env.example .env                  # then fill in LEDSEC_GITHUB_TOKEN
docker compose up -d
```

**As a real secret** — anywhere a token is delivered as a file, point
`LEDSEC_GITHUB_TOKEN_FILE` at it and the value never lands in an env var at
all. `docker-compose.yml` carries a commented Docker-secrets example.

```bash
docker run -e LEDSEC_GITHUB_TOKEN_FILE=/run/secrets/github_token ...
```

**In the config file** — `data.github_token` in `config.yaml` still works and
is fine for a private box. The installer chmods it `0640`.

Precedence is `--github-token` → `LEDSEC_GITHUB_TOKEN_FILE` →
`LEDSEC_GITHUB_TOKEN` → `config.yaml`. The `--github-token` flag exists for
quick one-off runs but is the *least* private option — an argv token is
visible to anyone who can run `ps`.

Whichever you choose, the board says so on startup, so a token that quietly
failed to load is obvious rather than showing up as a mysteriously missing
window:

```
GitHub token: loaded from LEDSEC_GITHUB_TOKEN_FILE - advisory limit 5000/hr, 1y pulse window enabled
GitHub token: not set - advisory limit 60/hr, 1y pulse window disabled. Set ...
```

## Pulse time windows

The AppSec Pulse screen holds each time window for ~4 s, then glides one panel
across to the next: **24h → 7d → 30d → 1y**. Every tile relabels with the
window, so the numbers are never ambiguous about what they cover.

All counts are exact rather than sampled — both advisory walks stop when they
read past their window instead of at a fixed page budget. KEV is exact for
free at every window, since the catalog carries every `dateAdded` back to 2021
in the single JSON the board already downloads.

Advisory volume is the constraint. GitHub publishes ~30 reviewed advisories a
day, so:

| Window | Cost | Available without a token? |
|---|---|---|
| 24h / 7d | shares the base walk | yes |
| 30d | ~10 requests per refresh | yes |
| 1y | ~120 requests, every 12 h | **no — needs `github_token`** |

A year is ~11,700 records. That cannot fit in GitHub's 60 requests/hour
anonymous ceiling, and attempting it would starve the base walk and take the
other three windows down with it — so `data.advisory_year: auto` walks it only
when a token is configured. With a token (5000/hour) it is free. Force it with
`always`, disable it with `never`.

If a walk is cut short for any reason, the affected window is **dropped rather
than shown short** — an under-count on a wall board is worse than three
windows instead of four. The same applies at boot: windows appear as their
data lands.

> **Note:** GitHub's `/advisories` endpoint ignores the `page` parameter —
> requesting page 1 and page 2 returns the identical 100 records. All walks
> here follow the `Link` header cursor instead. Paginating this endpoint with
> `page=` silently double-counts.

## Layout

```
y  0.. 7   header   accent tab, screen name, position dots, stale-data pip
y  8       hairline accent-tinted divider
y 10..55   body     the screen's own 128x46 area
y 56       hairline
y 57..63   ticker   continuous, owned by the app rather than the screen
```

## Adding a screen

1. Subclass `Scene` in `ledsec/scenes/`, implement `build(data)` (return `False`
   to be skipped when there is no data) and `draw_body(frame, draw, t)`.
2. Register it in `ledsec/scenes/__init__.py` and add an accent in
   `ledsec/theme.py`.
3. Add its key to `scenes:` in the config.

Read data through `ledsec/derive.py` rather than the raw source payloads, so a
screen never has to know which API a number came from.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Flicker or shimmer | Confirm onboard audio is off and `isolcpus=3` is in `cmdline.txt`, then reboot. Try `pwm_bits: 10`. |
| Bottom half of each panel wrong / garbled | The `E` address line is not connected. 64x64 panels need it; the Adafruit HAT does not wire it by default — see *Hardware*. |
| Panel shows only 32 rows, or doubled rows | Wrong addressing for your panel. Try `row_address_type: 1` (AB-addressed 64x64 panels). |
| Stray or ghost pixels | Raise `gpio_slowdown` one step at a time. |
| Only the left panel lights | `chain_length` must be 2, and panel 1's **OUT** must feed panel 2's **IN**. |
| Second panel shows the left half | The chain order is reversed — swap the ribbon cables. |
| Colours washed out or too bright | Lower `brightness`; the palette assumes 40–60. |
| Panels blank, service running | `journalctl -u ledsec -n 50`. A wrong `hardware_mapping` fails silently-ish. |
| Amber pip in the top-right corner | Data is stale (a fetch failed); red means no data has ever arrived. |
| Board stuck on the splash | No cached data and no network. Check DNS, then `python -m ledsec --fetch-once`. |

## Licence

The bundled BDF fonts in `fonts/` come from the X11 distribution via
hzeller/rpi-rgb-led-matrix; see `fonts/AUTHORS` upstream for their terms.
