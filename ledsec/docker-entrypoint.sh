#!/bin/sh
# Translates env vars into ledsec CLI flags. Keeps `docker run -e X=Y` as the
# whole interface, so `docker run` and Compose environment: blocks stay the
# only place settings live - no shelling into the container to edit a file.
set -eu

args="--display web --port ${LEDSEC_PORT:-8080} --scale ${LEDSEC_SCALE:-6}"
args="$args --config ${LEDSEC_CONFIG:-/etc/ledsec/config.yaml}"
args="$args --cache-dir ${LEDSEC_CACHE_DIR:-/data/cache}"
args="$args --fps ${LEDSEC_FPS:-30}"
args="$args --log-level ${LEDSEC_LOG_LEVEL:-INFO}"

if [ "${LEDSEC_DEMO:-false}" = "true" ]; then
  args="$args --demo"
fi
if [ "${LEDSEC_OFFLINE:-false}" = "true" ]; then
  args="$args --offline"
fi
if [ -n "${LEDSEC_SCENE:-}" ]; then
  args="$args --scene ${LEDSEC_SCENE}"
fi
if [ -n "${LEDSEC_BRIGHTNESS:-}" ]; then
  args="$args --brightness ${LEDSEC_BRIGHTNESS}"
fi
if [ -n "${LEDSEC_PULSE_WINDOWS:-}" ]; then
  args="$args --pulse-windows ${LEDSEC_PULSE_WINDOWS}"
fi
# A token is what unlocks the 1y pulse window; without one the board shows
# 24h/7d/30d. Passed via env so it never has to be baked into the image.
if [ -n "${LEDSEC_GITHUB_TOKEN:-}" ]; then
  args="$args --github-token ${LEDSEC_GITHUB_TOKEN}"
fi

# shellcheck disable=SC2086
exec python -m ledsec $args "$@"
