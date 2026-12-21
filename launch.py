"""Interactive commissioning and pre-shift checks. Run on the Pi."""
import os
from pathlib import Path
import json
import socket
import subprocess
import sys
from http.client import HTTPSConnection
from urllib.request import urlopen

import network
import pair
import remote

os.chdir(Path(__file__).resolve().parent)
os.umask(0o077)
config = pair.HOME / 'settings.json'


def call(*args):
    subprocess.run([sys.executable,'shopsight.py',*args],check=True)


def status(ip):
    try:
        c = HTTPSConnection(remote.HOST,timeout=6)
        c.request('GET','/api/status',headers={'Authorization':'Bearer '+pair.credentials()[1]})
        r = c.getresponse()
        code = r.status
        message = {401:'Pairing ID mismatch',503:'Pi not paired or service unavailable'}.get(code)
        if code == 200:
            message = 'Viewer accepted' if 'offline' in json.loads(r.read()) else 'Viewer accepted, data available'
        print('Vercel:',message or code)
        c.close()
    except (OSError, ValueError):
        print('Check internet, device key and system clock.')
    if not config.exists():
        return
    for letter,cam in zip('AB',json.loads(config.read_text())['cameras']):
        try:
            with socket.create_connection((cam['ip'],554),timeout=3):
                print('Camera',letter,'RTSP port reachable. Confirm the picture in Setup.')
        except OSError:
            print('Camera',letter,'unreachable. Check hotspot isolation, power and IP.')
    try:
        from urllib.request import Request
        key=json.loads(config.read_text())['viewer']
        req=Request('http://'+ip+':8080/status',headers={'Authorization':'Bearer '+key})
        with urlopen(req,timeout=3) as r:
            report=json.load(r)
        print('Demo' if report['demo'] else 'Live','| Fresh cameras:',sum(report['cameras']),'/ 2')
        for i,row in enumerate(report['machines']):
            print('Machine',i+1,row['state'])
    except OSError:
        print('Local dashboard is stopped or unavailable.')


def main():
    print('1  Public pairing ID\n2  Cloud demo (simulated)\n3  Set up cameras and start on boot')
    print('4  Check connections\n5  Local admin QR\n6  Private cloud viewer QR\n7  Start on a changed network')
    choice=input('Choose 1-7: ').strip()
    if choice=='1':
        print('Public pairing ID:',pair.fingerprint(pair.credentials(create=True)))
    elif choice=='2':
        pair.credentials(create=True)
        ip=network.current()[1]
        remote.viewer()
        print('Press Ctrl+C to stop this demo.',flush=True)
        call('demo','--bind',ip,'--cloud')
    elif choice in ('3','7'):
        if choice=='3':
            call('setup')
        if not config.exists():
            raise SystemExit('Run option 3 first.')
        ip=network.select()
        cloud=input('Send numbered machine states and timing to your paired Vercel project? [y/N] ').lower()=='y'
        if cloud:
            pair.credentials(create=True)
        subprocess.run(['bash','autostart.sh','cloud' if cloud else 'wifi'],check=True)
        call('links','--bind',ip,'--qr','admin')
        print('Scan privately for local setup. Option 6 shows the remote viewer code.')
    elif choice=='4':
        status(network.current()[1])
    elif choice=='5':
        call('links','--bind',network.selected(),'--qr','admin')
    elif choice=='6':
        remote.viewer()


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError,ValueError,IndexError,subprocess.SubprocessError) as ex:
        raise SystemExit('Check Wi-Fi, pairing and settings. '+str(ex))
