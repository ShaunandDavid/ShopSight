"""Bind only on the previously selected NetworkManager profile, even after DHCP changes."""
import ipaddress
import subprocess
import uuid
import time
import os
from pair import HOME

PROFILE = HOME / 'wifi-profile'


def nm(field):
    if field == 'GENERAL.CON-UUID':
        rows = subprocess.check_output(['nmcli', '-t', '-f', 'UUID,DEVICE',
                                       'connection', 'show', '--active'], text=True, timeout=5)
        return next((row.split(':')[0] for row in rows.splitlines() if row.endswith(':wlan0')), '')
    return subprocess.check_output(['nmcli', '-g', field, 'device', 'show', 'wlan0'],
                                   text=True, timeout=5).strip()


def current():
    value = str(uuid.UUID(nm('GENERAL.CON-UUID')))
    address = ipaddress.IPv4Interface(nm('IP4.ADDRESS').splitlines()[0]).ip
    if not address.is_private or address.is_loopback or address.is_link_local:
        raise ValueError('Expected a private wireless network')
    return value, str(address)


def selected():
    profile, ip = current()
    if profile != PROFILE.read_text().strip():
        raise ValueError('Waiting for selected Wi-Fi network')
    return ip


def select():
    profile, ip = current()
    HOME.mkdir(parents=True, mode=0o700, exist_ok=True)
    print('Wi-Fi profile:', nm('GENERAL.CONNECTION'), 'Pi address:', ip)
    if input('Use this trusted network for ShopSight? [y/N] ').strip().lower()!='y':
        raise SystemExit('Network unchanged.')
    PROFILE.write_text(profile)
    return ip


def check(ip):
    # systemd restarts the process if the DHCP lease or selected profile changes.
    while True:
        time.sleep(4)
        try:
            if selected()==ip:
                continue
        except (ValueError, IndexError, OSError, subprocess.SubprocessError):
            pass
        os._exit(1)


if __name__ == '__main__':
    print(selected())
