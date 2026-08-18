#!/usr/bin/env bash
# ledsec installer for Raspberry Pi OS (Bookworm or later).
#
#   sudo ./install.sh              full install + boot tuning
#   sudo ./install.sh --no-tune    skip the /boot changes
#   sudo ./install.sh --skip-lib   reuse an existing rpi-rgb-led-matrix build
set -euo pipefail

APP_DIR=/opt/ledsec
LIB_DIR=/opt/rpi-rgb-led-matrix
CFG_DIR=/etc/ledsec
CACHE_DIR=/var/lib/ledsec/cache
VENV="$APP_DIR/venv"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DO_TUNE=1
SKIP_LIB=0
for arg in "$@"; do
  case "$arg" in
    --no-tune)  DO_TUNE=0 ;;
    --skip-lib) SKIP_LIB=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 1; }

say() { printf '\n\033[36m==> %s\033[0m\n' "$*"; }

say "Installing build and runtime packages"
apt-get update -qq
apt-get install -y --no-install-recommends \
  git build-essential python3-dev python3-venv python3-pip \
  libjpeg-dev zlib1g-dev libfreetype6-dev pkg-config

# ledsec ships inside a checkout of the matrix library, so if the parent
# directory already is one, build that rather than cloning a second copy.
PARENT_DIR="$(cd "$SRC_DIR/.." && pwd)"
if [ -f "$PARENT_DIR/lib/Makefile" ] && [ -d "$PARENT_DIR/bindings/python" ]; then
  LIB_DIR="$PARENT_DIR"
  echo "    using the matrix library already at $LIB_DIR"
fi

if [ "$SKIP_LIB" -eq 0 ]; then
  if [ ! -f "$LIB_DIR/lib/Makefile" ]; then
    say "Fetching hzeller/rpi-rgb-led-matrix"
    if [ -d "$LIB_DIR/.git" ]; then
      git -C "$LIB_DIR" pull --ff-only
    else
      git clone --depth 1 https://github.com/hzeller/rpi-rgb-led-matrix "$LIB_DIR"
    fi
  fi
  say "Building the matrix library"
  make -C "$LIB_DIR/lib" -j"$(nproc)"
fi

say "Creating the virtualenv at $VENV"
mkdir -p "$APP_DIR"
python3 -m venv "$VENV"
"$VENV/bin/pip" install --upgrade pip wheel >/dev/null
"$VENV/bin/pip" install cython >/dev/null
"$VENV/bin/pip" install -r "$SRC_DIR/requirements.txt"

say "Building the Python bindings against that venv"
make -C "$LIB_DIR/bindings/python" build-python PYTHON="$VENV/bin/python"
make -C "$LIB_DIR/bindings/python" install-python PYTHON="$VENV/bin/python"

say "Installing the application"
rm -rf "$APP_DIR/ledsec" "$APP_DIR/fonts" "$APP_DIR/tools"
cp -r "$SRC_DIR/ledsec" "$SRC_DIR/fonts" "$SRC_DIR/tools" "$APP_DIR/"
cp "$SRC_DIR/requirements.txt" "$APP_DIR/"
mkdir -p "$CACHE_DIR" "$CFG_DIR"

if [ -f "$CFG_DIR/config.yaml" ]; then
  echo "    keeping existing $CFG_DIR/config.yaml"
  cp "$SRC_DIR/deploy/config.yaml" "$CFG_DIR/config.yaml.new"
else
  cp "$SRC_DIR/deploy/config.yaml" "$CFG_DIR/config.yaml"
fi

# Secrets go in their own root-only file so config.yaml stays safe to share.
if [ ! -f "$CFG_DIR/ledsec.env" ]; then
  cp "$SRC_DIR/deploy/ledsec.env.example" "$CFG_DIR/ledsec.env"
fi
chown root:root "$CFG_DIR/ledsec.env"
chmod 600 "$CFG_DIR/ledsec.env"
chmod 640 "$CFG_DIR/config.yaml"

say "Warming the data cache so the first boot has something to show"
"$VENV/bin/python" -m ledsec --config "$CFG_DIR/config.yaml" --fetch-once || \
  echo "    (no network yet - the service will fetch on its own)"

if [ "$DO_TUNE" -eq 1 ]; then
  say "Applying LED timing tuning"

  # The Pi's onboard sound shares the PWM hardware the panel driver wants.
  # Leaving it enabled is the single most common cause of visible flicker.
  cat > /etc/modprobe.d/blacklist-rgb-matrix.conf <<'EOF'
blacklist snd_bcm2835
EOF
  update-initramfs -u >/dev/null 2>&1 || true

  BOOT_CFG=/boot/firmware/config.txt
  [ -f "$BOOT_CFG" ] || BOOT_CFG=/boot/config.txt
  if [ -f "$BOOT_CFG" ] && ! grep -q '^dtparam=audio=off' "$BOOT_CFG"; then
    sed -i 's/^dtparam=audio=on/dtparam=audio=off/' "$BOOT_CFG"
    grep -q '^dtparam=audio=off' "$BOOT_CFG" || echo 'dtparam=audio=off' >> "$BOOT_CFG"
    echo "    disabled onboard audio in $BOOT_CFG"
  fi

  # Hand one core to the refresh thread. Everything else on the Pi stays off
  # it, which removes the periodic tearing you otherwise get under load.
  BOOT_CMD=/boot/firmware/cmdline.txt
  [ -f "$BOOT_CMD" ] || BOOT_CMD=/boot/cmdline.txt
  if [ -f "$BOOT_CMD" ] && ! grep -q 'isolcpus=' "$BOOT_CMD"; then
    sed -i '1 s/$/ isolcpus=3/' "$BOOT_CMD"
    echo "    isolated CPU 3 in $BOOT_CMD"
  fi
fi

say "Installing the service"
cp "$SRC_DIR/deploy/ledsec.service" /etc/systemd/system/ledsec.service
systemctl daemon-reload
systemctl enable ledsec.service
systemctl restart ledsec.service

say "Done"
cat <<EOF

  Config    $CFG_DIR/config.yaml
  Secrets   $CFG_DIR/ledsec.env   (GitHub token goes here, then restart)
  Logs      journalctl -u ledsec -f
  Restart   sudo systemctl restart ledsec

  If the panels are wired through an Adafruit HAT or Bonnet, set
  display.hardware_mapping to adafruit-hat in the config and restart.

  Reboot once to pick up the audio and CPU isolation changes.
EOF
