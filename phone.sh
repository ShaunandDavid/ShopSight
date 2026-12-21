#!/usr/bin/env bash
# Local console only. Retain the Pi hotspot profile for offline fallback.
set -eu
cd "$(dirname "$0")"
if [[ -n "${SSH_CONNECTION:-}" ]]; then
  echo 'Use the Pi keyboard. Changing Wi-Fi would disconnect SSH.'
  exit 1
fi
if [[ "${1:-}" == "restore" ]]; then
  sudo nmcli connection modify ShopSight connection.autoconnect yes connection.autoconnect-priority 50
  sudo nmcli connection up ShopSight
  echo 'Pi access point restored. Reconnect the phone and re-pair cameras if necessary.'
  exit 0
fi
echo 'Enable your Samsung hotspot on 2.4 GHz with a fresh name and password.'
read -rp 'Phone hotspot name (case sensitive): ' ssid
[[ -n "$ssid" && "$ssid" != ShopSight && "$ssid" != -* ]] || { echo 'Choose a distinct phone hotspot name.'; exit 1; }
sudo -v
ap=$(nmcli -g GENERAL.CONNECTION device show wlan0)
if [[ "$ap" == ShopSight ]]; then
  sudo nmcli connection down ShopSight
fi
if ! sudo nmcli --ask device wifi connect "$ssid" ifname wlan0; then
  echo 'Could not join. Check spelling, security and hotspot band.'
  if [[ "$ap" == ShopSight ]]; then sudo nmcli connection up ShopSight; fi
  exit 1
fi
uuid=$(python3 -c 'import network; print(network.current()[0])')
sudo nmcli connection modify uuid "$uuid" connection.autoconnect yes connection.autoconnect-priority 40
if nmcli -g NAME connection show | grep -Fxq ShopSight; then
  sudo nmcli connection modify ShopSight connection.autoconnect no
fi
echo 'Pi address on the phone network'
nmcli -g IP4.ADDRESS device show wlan0
echo 'To restore the original Pi hotspot, run bash phone.sh restore from this folder.'
