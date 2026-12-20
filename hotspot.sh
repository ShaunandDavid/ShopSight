#!/usr/bin/env bash
# Optional. Run on the Pi with a local keyboard or via a separate Ethernet link.
set -euo pipefail
if [[ -n "${SSH_CONNECTION:-}" ]]; then
  peer=${SSH_CONNECTION%% *}
  if ip route get "$peer" | grep -q 'dev wlan0'; then
    echo 'Your SSH connection uses wlan0. Use Ethernet SSH or the Pi console first.'
    exit 1
  fi
fi
if nmcli -g NAME connection show | grep -Fxq ShopSight; then
  echo 'ShopSight already exists. Use sudo nmcli con up ShopSight to reactivate it.'
  exit 1
fi
echo 'Switch wlan0 to a private 2.4 GHz network at 10.42.0.1.'
echo 'Any active internet uplink will be shared. Disconnect uplinks for offline use.'
read -rp 'Switch now? [y/N] ' answer
[[ "$answer" == y || "$answer" == Y ]] || exit 0
# Let NetworkManager generate and persist the Wi-Fi password.
sudo nmcli device wifi hotspot ifname wlan0 con-name ShopSight ssid ShopSight band bg
sudo nmcli connection modify ShopSight ipv4.addresses 10.42.0.1/24 \
  ipv6.method disabled wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn \
  connection.autoconnect yes connection.autoconnect-priority 50
sudo nmcli connection up ShopSight
echo 'Scan the Wi-Fi code privately with your phone.'
sudo nmcli device wifi show-password ifname wlan0
echo 'To stop later, run sudo nmcli connection down ShopSight from the local console.'
