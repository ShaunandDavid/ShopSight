#!/usr/bin/env bash
# Optional per-user service. Camera setup and the hotspot must be ready first.
set -euo pipefail
cd "$(dirname "$0")"
[[ -f "$HOME/.config/shopsight/settings.json" ]] || { echo 'Run setup first.'; exit 1; }
[[ "$PWD" =~ ^/[A-Za-z0-9/_.-]+$ ]] || { echo 'Use a project path without spaces or special characters.'; exit 1; }
args="--bind 10.42.0.1"
case "${1:-local}" in
  local) ;;
  wifi) args="--wifi" ;;
  cloud) args="--wifi --cloud" ;;
  *) echo 'Choose local, wifi, or cloud.'; exit 1 ;;
esac
dir="$HOME/.config/systemd/user"
mkdir -p "$dir"
cat > "$dir/shopsight.service" <<EOF
[Unit]
Description=ShopSight local stack lights
StartLimitIntervalSec=0

[Service]
ExecStart=/usr/bin/python3 $PWD/shopsight.py run $args
Restart=on-failure
RestartSec=8
NoNewPrivileges=yes
UMask=0077

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable shopsight.service
systemctl --user restart shopsight.service
sudo loginctl enable-linger "$(id -un)"
echo 'Enabled. Check with systemctl --user status shopsight'
