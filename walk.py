"""One-camera, LAN-only ShopSight range check. No saved settings or uploads."""
import argparse
from collections import Counter, deque
import csv
from getpass import getpass
from http.server import ThreadingHTTPServer
from io import BytesIO, StringIO
import ipaddress
import json
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import threading
import time

import numpy as np
from PIL import Image

import feeds
from lights import classify, Cycle, STALE
from shopsight import Handler as BaseHandler

ROOT = Path(__file__).resolve().parent
W, H = feeds.WIDTH, feeds.HEIGHT
STATES = ('running', 'done', 'red', 'warning', 'unknown')
SECONDS = 20
GAP = 2
MIN_READS = 30
DEMO_RECT = (W // 2 - 9, H // 2 - 30, W // 2 + 9, H // 2 + 30)


def normalized(rect):
    if not isinstance(rect, (tuple, list)) or len(rect) != 4 or not all(type(x) is int for x in rect):
        raise ValueError('Tap two corners.')
    x, y, r, b = rect
    if not (0 <= x < r <= W and 0 <= y < b <= H):
        raise ValueError('Stay inside the picture.')
    if r-x < 3 or b-y < 9:
        raise ValueError('Too small. Need at least 3 × 9 pixels. Move closer if the full stack is smaller.')
    return [x/W, y/H, r/W, b/H]


class Trial:
    def __init__(self, now, distance, expected, rect):
        self.start = self.last = now
        self.expected = expected
        self.distance = distance
        self.size = f'{rect[2]-rect[0]}x{rect[3]-rect[1]}'
        self.raw = Counter()
        self.stable = Counter()
        self.max_gap = 0

    def count(self, now, raw, stable):
        self.max_gap = max(self.max_gap, now-self.last)
        self.last = now
        self.raw[raw] += 1
        self.stable[stable] += 1

    def summary(self, now, interrupted=False):
        duration = min(SECONDS, now-self.start)
        gap = max(self.max_gap, self.start+duration-self.last)
        n = sum(self.raw.values())
        matches = self.raw[self.expected]
        wrong = sum(v for k, v in self.stable.items() if k != self.expected)
        false_done = self.stable['done'] if self.expected != 'done' else 0
        if interrupted:
            result = 'Interrupted'
        elif duration < SECONDS:
            result = 'Testing'
        elif gap >= GAP or n < MIN_READS:
            result = 'Check feed'
        elif wrong or matches*100 < 95*n:
            result = 'Retest'
        else:
            result = 'Pass'
        return dict(ft=self.distance, expected=self.expected, pixels=self.size,
                    seconds=round(duration, 1), reads=n, matches=matches,
                    percent=round(100*matches/n, 1) if n else None,
                    stable_wrong=wrong, false_done_reads=false_done,
                    max_gap_s=round(gap, 2), result=result,
                    **{'raw_'+k:self.raw[k] for k in STATES})


class Walk:
    def __init__(self, mode):
        self.mode = mode
        self.lock = threading.Lock()
        self.frame = self.seen = self.rect = self.box = self.raw = self.trial = None
        self.cycle = Cycle(0)
        self.history = deque(maxlen=200)
        self.demo_color = 'running'
        self.demo = mode == 'demo'
        if self.demo:
            self.aim(DEMO_RECT)

    def finish(self, now, interrupted=False):
        if self.trial and (interrupted or now >= self.trial.start + SECONDS):
            self.history.appendleft(self.trial.summary(now, interrupted))
            self.trial = None

    def accept(self, rgb, now=None):
        with self.lock:
            now = time.monotonic() if now is None else now
            self.finish(now)
            self.frame, self.seen = rgb, now
            if self.box:
                self.raw = classify(rgb, self.box)
                self.cycle.update(self.raw, now)
                if self.trial:
                    self.trial.count(now, self.raw, self.cycle.report(now)['state'])

    def lost(self):
        with self.lock:
            now = time.monotonic()
            self.finish(now)
            self.finish(now, True)
            self.frame = self.seen = self.raw = None
            self.cycle.disconnect()

    def fresh(self, now):
        return self.seen is not None and now-self.seen < STALE

    def aim(self, rect):
        self.box = normalized(rect)
        self.rect = tuple(rect)
        self.cycle = Cycle(0)
        self.raw = None

    def action(self, data, now=None):
        with self.lock:
            now = time.monotonic() if now is None else now
            self.finish(now)
            if not isinstance(data, dict):
                raise ValueError('Invalid command.')
            op = data.get('op')
            if op == 'cancel':
                self.trial = None
                return
            if self.trial:
                raise ValueError('Finish or cancel this run first.')
            if op == 'demo' and self.demo and data.get('color') in STATES:
                self.demo_color = data['color']
                return
            if not self.fresh(now):
                raise ValueError('No fresh camera picture.')
            if op == 'aim':
                self.aim(data.get('rect'))
            elif op == 'start':
                ft, expected = data.get('ft'), data.get('expected')
                if type(ft) not in (int, float) or not 0 < ft <= 999 or expected not in STATES:
                    raise ValueError('Enter the measured distance in feet and a light state.')
                if not self.box or self.cycle.report(now)['state'] == 'offline':
                    raise ValueError('Select all three lenses and wait for a stable reading.')
                self.trial = Trial(now, ft, expected, self.rect)
            else:
                raise ValueError('Invalid command.')

    def status(self, now=None):
        with self.lock:
            now = time.monotonic() if now is None else now
            self.finish(now)
            fresh = self.fresh(now)
            return dict(mode=self.mode, online=fresh, rect=self.rect,
                        raw=self.raw if fresh else None, stable=self.cycle.report(now)['state'],
                        sample_age=round(now-self.seen, 1) if fresh else None,
                        trial=self.trial.summary(now) if self.trial else None,
                        history=list(self.history)[:20], demo_color=self.demo_color)

    def picture(self, crop):
        with self.lock:
            if not self.fresh(time.monotonic()) or (crop and not self.rect):
                return None
            rgb = self.frame
            if crop:
                x, y, r, b = self.rect
                rgb = rgb[y:b, x:r]
        if not crop:
            return feeds.jpeg(rgb)
        image = BytesIO()
        Image.fromarray(rgb).save(image, format='PNG')
        return image.getvalue()

    def export(self):
        with self.lock:
            history = list(self.history)
        buf = StringIO()
        if history:
            out = csv.DictWriter(buf, fieldnames=['source', *history[0]])
            out.writeheader()
            for row in reversed(history):
                out.writerow(dict(source=self.mode, **row))
        return buf.getvalue().encode()

    def simulate(self):
        while True:
            rgb = np.full((H, W, 3), (26, 36, 52), dtype=np.uint8)
            x, y, r, b = DEMO_RECT
            state = self.demo_color
            rgb[y:b, x:r] = (67, 75, 85)
            if state in ('red', 'warning'):
                rgb[y:y+20, x:r] = (245, 40, 66)
            if state == 'done':
                rgb[y+20:y+40, x:r] = (255, 155, 12)
            if state in ('running', 'warning'):
                rgb[y+40:b, x:r] = (23, 235, 127)
            self.accept(rgb)
            time.sleep(.49)


class WalkHandler(BaseHandler):
    # Reuse ShopSight headers and disabled logging. Never expose its admin routes.
    files = {'/': ('walk.html', 'text/html'), '/target': ('target.html', 'text/html'),
             '/style.css': ('style.css', 'text/css'), '/walk.js': ('walk.js', 'text/javascript'),
             '/target.js': ('target.js', 'text/javascript')}

    def do_GET(self):
        if self.command == 'GET' and self.path in self.files:
            filename, mime = self.files[self.path]
            return self.reply(200, (ROOT/filename).read_bytes(), mime+'; charset=utf-8')
        auth = self.headers.get('Authorization', '').encode()
        if not secrets.compare_digest(auth, self.server.bearer):
            return self.reply(401)
        walk = self.server.walk
        if self.command == 'POST' and self.path == '/action':
            try:
                n = int(self.headers.get('Content-Length', '0'))
                if not 0 < n <= 512 or self.headers.get_content_type() != 'application/json':
                    return self.reply(400)
                walk.action(json.loads(self.rfile.read(n)))
            except (ValueError, RecursionError) as e:
                return self.reply(400, json.dumps({'error': str(e)}).encode())
            return self.reply(204)
        if self.command != 'GET':
            return self.reply(404)
        if self.path == '/status':
            return self.reply(200, json.dumps(walk.status()).encode())
        if self.path == '/results.csv':
            return self.reply(200, walk.export(), 'text/csv')
        if self.path in ('/still', '/crop'):
            crop = self.path == '/crop'
            image = walk.picture(crop)
            if image is None:
                return self.reply(503)
            return self.reply(200, image, 'image/png' if crop else 'image/jpeg')
        return self.reply(404)

    do_POST = do_GET


def private_ip(value):
    address = ipaddress.IPv4Address(value)
    if not any(address in ipaddress.ip_network(net) for net in
               ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8')):
        raise ValueError('Use a local IPv4 address.')
    return str(address)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo', action='store_true', help='Practice with a simulated light')
    parser.add_argument('--low', action='store_true', help='Test the lower resolution stream')
    parser.add_argument('--bind', help='Pi LAN address (automatic for a real camera)')
    parser.add_argument('--port', type=int, default=8090)
    args = parser.parse_args()
    if args.demo:
        if not args.bind:
            try:
                import network
                args.bind = network.current()[1]
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                args.bind = '127.0.0.1'
        walk = Walk('demo')
        worker = threading.Thread(target=walk.simulate, daemon=True)
    else:
        if not shutil.which('ffmpeg'):
            parser.error('Install ffmpeg first.')
        ip = private_ip(input('Camera IPv4 address from Tapo: ').strip())
        if not args.bind:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect((ip, 554))
                args.bind = sock.getsockname()[0]
        user = input('Local Camera Account username: ').strip()
        secret = getpass('Local camera password (hidden): ')
        if not user or not secret:
            parser.error('Both camera account fields are needed.')
        camera = dict(ip=ip, user=user, password=secret, low=args.low)
        walk = Walk('stream2' if args.low else 'stream1')
        worker = threading.Thread(target=feeds.watch, args=(camera, walk.accept, walk.lost), daemon=True)
    host = private_ip(args.bind)
    with ThreadingHTTPServer((host, args.port), WalkHandler) as server:
        key = secrets.token_urlsafe(24)
        server.bearer = ('Bearer '+key).encode()
        server.walk = walk
        worker.start()
        base = f'http://{host}:{server.server_port}'
        url = base+'/#'+key
        print('ShopSight walk test ·', walk.mode, '· Ctrl+C to stop')
        print('Laptop test light (optional):', base+'/target')
        print('Private phone link. Do not share this screen or QR.\n'+url, flush=True)
        if shutil.which('qrencode'):
            subprocess.run(['qrencode', '-t', 'ANSIUTF8'], input=url.encode())
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, EOFError) as exc:
        raise SystemExit('Check your LAN address, camera and port. '+str(exc))
