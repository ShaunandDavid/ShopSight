"""ShopSight • local five-station stack-light monitor."""
import argparse
import getpass
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import feeds
from lights import classify, Cycle, STALE

ROOT = Path(__file__).resolve().parent
HOME = Path.home() / '.config' / 'shopsight'
SETTINGS = HOME / 'settings.json'


def save(data):
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = SETTINGS.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2))
    temp.chmod(0o600)
    temp.replace(SETTINGS)


def configure():
    config = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    cams = []
    print('Use the local camera account for each RTSP stream.')
    for c in 'AB':
        ip = str(ipaddress.IPv4Address(input(f'Camera {c} IPv4 address: ').strip()))
        user = input('Camera username: ').strip()
        password = getpass.getpass('Camera password: ')
        if not user or not password:
            raise SystemExit('Both camera fields are required. No changes saved.')
        low = input('Use lower resolution stream2? [y/N] ').lower() == 'y'
        cams.append(dict(ip=ip, user=user, password=password, low=low))
    if cams[0]['ip'] == cams[1]['ip']:
        raise SystemExit('Use two different camera addresses.')
    config['cameras'] = cams
    config.setdefault('layout', [dict(name=f'Machine {i+1}', seconds=0, camera=i//3, box=None)
                                 for i in range(5)])
    for role in ('admin', 'viewer'):
        config[role] = secrets.token_urlsafe(16)
    save(config)
    print('Saved locally. Previous access keys have been replaced.')


def validate(item):
    if not isinstance(item, dict):
        raise ValueError
    name, seconds, cam, box = (item[k] for k in ('name', 'seconds', 'camera', 'box'))
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
        raise ValueError
    if type(cam) is not int or cam not in (0, 1):
        raise ValueError
    if type(seconds) is not int or not 0 <= seconds <= 86400:
        raise ValueError
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError
    if not all(type(v) in (int, float) and 0 <= v <= 1 for v in box):
        raise ValueError
    x, y, r, b = box
    if (r-x)*feeds.WIDTH < 3 or (b-y)*feeds.HEIGHT < 9:
        raise ValueError
    return dict(name=name.strip(), camera=cam, seconds=seconds, box=box)


class Monitor:
    def __init__(self, config, demo=False):
        self.config, self.demo = config, demo
        self.lock = threading.Lock()
        self.frames = [None, None]
        self.seen = [None, None]
        self.cycles = [Cycle(m['seconds']) for m in config['layout']]

    def start(self):
        if self.demo:
            threading.Thread(target=self.simulate, daemon=True).start()
        else:
            for i, camera in enumerate(self.config['cameras']):
                threading.Thread(target=feeds.watch, daemon=True,
                                 args=(camera, lambda rgb, i=i: self.accept(i, rgb),
                                       lambda i=i: self.lost(i))).start()

    def simulate(self):
        start = time.monotonic()
        # Replay previous transitions to give the demo real ongoing timers.
        for tick in range(-128, 1):
            for c in (0, 1):
                self.accept(c, feeds.demo_frame(c, tick/2), start + tick/2)
        while True:
            time.sleep(.5)
            for c in (0, 1):
                self.accept(c, feeds.demo_frame(c, time.monotonic()-start))

    def accept(self, c, frame, now=None):
        with self.lock:
            now = time.monotonic() if now is None else now
            self.frames[c], self.seen[c] = frame, now
            for machine, cycle in zip(self.config['layout'], self.cycles):
                if machine['camera'] == c and machine['box']:
                    cycle.update(classify(frame, machine['box']), now)

    def lost(self, c):
        with self.lock:
            self.frames[c] = self.seen[c] = None
            for machine, cycle in zip(self.config['layout'], self.cycles):
                if machine['camera'] == c:
                    cycle.disconnect()

    def change(self, index, data):
        item = validate(data)
        if type(index) is not int or not 0 <= index < len(self.cycles):
            raise ValueError
        with self.lock:
            layout = list(self.config['layout'])
            layout[index] = item
            updated = dict(self.config, layout=layout)
            if not self.demo:
                save(updated)
            self.config = updated
            self.cycles[index] = Cycle(item['seconds'])

    def fresh(self, c, now):
        return self.seen[c] is not None and now - self.seen[c] < STALE

    def snapshot(self, c):
        with self.lock:
            return self.frames[c] if self.fresh(c, time.monotonic()) else None

    def report(self, admin):
        with self.lock:
            now = time.monotonic()
            rows = []
            for machine, cycle in zip(self.config['layout'], self.cycles):
                row = cycle.report(now)
                if not machine['box']:
                    row['state'] = 'setup'
                row.update(name=machine['name'], camera=machine['camera'])
                if admin:
                    row.update(box=machine['box'], seconds=machine['seconds'])
                rows.append(row)
            return dict(machines=rows, demo=self.demo, admin=admin,
                        cameras=[self.fresh(c, now) for c in (0, 1)])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(6)

    def reply(self, code, body=b'', mime='application/json'):
        self.send_response(code)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        files = {'/': ('index.html', 'text/html; charset=utf-8'),
                 '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                 '/style.css': ('style.css', 'text/css')}
        if self.command == 'GET' and self.path in files:
            name, mime = files[self.path]
            return self.reply(200, (ROOT / name).read_bytes(), mime)
        m = self.server.monitor
        header = self.headers.get('Authorization', '').encode()
        admin = m.demo or secrets.compare_digest(header, ('Bearer ' + m.config['admin']).encode())
        if not admin and not secrets.compare_digest(header, ('Bearer ' + m.config['viewer']).encode()):
            return self.reply(401)
        if self.path == '/status' and self.command == 'GET':
            return self.reply(200, json.dumps(m.report(admin)).encode())
        if not admin:
            return self.reply(403)
        if self.path in ('/frame/0', '/frame/1') and self.command == 'GET':
            frame = m.snapshot(int(self.path[-1]))
            if frame is None:
                return self.reply(503)
            return self.reply(200, feeds.jpeg(frame), 'image/jpeg')
        if self.command == 'POST' and self.path == '/calibrate':
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 2048 or self.headers.get('Content-Type') != 'application/json':
                    raise ValueError
                data = json.loads(self.rfile.read(size))
                m.change(data['index'], data)
            except (KeyError, TypeError, ValueError, RecursionError):
                return self.reply(400)
            except OSError:
                return self.reply(500)
            return self.reply(204)
        return self.reply(404)

    do_POST = do_GET


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['demo', 'setup', 'links', 'run'])
    parser.add_argument('--bind', default='127.0.0.1', type=ipaddress.IPv4Address)
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--qr', choices=['viewer', 'admin'], help='show a terminal QR with links')
    parser.add_argument('--cloud', action='store_true', help='Publish minimal status to the paired relay')
    parser.add_argument('--wifi', action='store_true', help='Use only the selected WLAN profile')
    a = parser.parse_args()
    if a.wifi:
        import network
        try:
            a.bind = network.selected()
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            parser.error('Selected Wi-Fi unavailable. Waiting for its address.')
    if a.cloud:
        import remote
        if not remote.pair.DEVICE.exists():
            parser.error('Run python3 pair.py first.')
    if a.command == 'setup':
        return configure()
    demo = a.command == 'demo'
    if demo:
        config = dict(layout=feeds.demo_layout())
    else:
        if not SETTINGS.exists():
            parser.error('Run python3 shopsight.py setup first.')
        config = json.loads(SETTINGS.read_text())
        if a.command == 'links':
            for role in ('viewer', 'admin'):
                if a.qr and a.qr != role:
                    continue
                url = f"http://{a.bind}:{a.port}/#{config[role]}"
                print(f"{role}: {url}", flush=True)
                if a.qr and shutil.which('qrencode'):
                    subprocess.run(['qrencode', '-t', 'ANSIUTF8'], input=url.encode(), check=True)
            return
        if not shutil.which('ffmpeg'):
            parser.error('Install ffmpeg for live mode.')
    service = ThreadingHTTPServer((str(a.bind), a.port), Handler)
    service.monitor = Monitor(config, demo)
    service.monitor.start()
    if a.wifi:
        threading.Thread(target=network.check, args=(a.bind,), daemon=True).start()
    if a.cloud:
        remote.start(service.monitor)
    print(f"ShopSight {'demo' if demo else 'live'} at http://{a.bind}:{a.port}", flush=True)
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.server_close()


if __name__ == '__main__':
    main()
