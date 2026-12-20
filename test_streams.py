"""Exercise the real FFmpeg path against two local synthetic RTSP feeds."""
from concurrent.futures import ThreadPoolExecutor
import re
import shutil
import socketserver
import struct
import subprocess
import threading
import time
import unittest

import feeds
from lights import classify


def encode(camera):
    cmd = ['ffmpeg', '-loglevel', 'error', '-f', 'rawvideo', '-s', '1536x864',
           '-pix_fmt', 'rgb24', '-i', 'pipe:0', '-frames:v', '1', '-pix_fmt', 'yuv420p',
           '-c:v', 'libx264', '-preset', 'ultrafast', '-tune', 'zerolatency',
           '-x264-params', 'slice-max-size=1200', '-f', 'h264', 'pipe:1']
    raw = subprocess.check_output(cmd, input=feeds.demo_frame(camera, 0).tobytes())
    return [nal for nal in re.split(b'\x00\x00\x00?\x01', raw) if nal]


class Camera(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.serve()
        except (ConnectionError, TimeoutError):
            pass

    def serve(self):
        self.connection.settimeout(5)
        while True:
            line = self.rfile.readline()
            if not line:
                return
            verb = line.split()[0]
            headers = {}
            while (field := self.rfile.readline().strip()):
                k, v = field.decode().split(':', 1)
                headers[k.lower()] = v.strip()
            extra, body = '', ''
            if verb == b'OPTIONS':
                extra = 'Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n'
            if verb == b'DESCRIBE':
                extra = 'Content-Type: application/sdp\r\n'
                body = ('v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=Demo\r\n'
                        'c=IN IP4 127.0.0.1\r\nt=0 0\r\nm=video 0 RTP/AVP 96\r\n'
                        'a=rtpmap:96 H264/90000\r\na=control:trackID=0\r\n')
            if verb == b'SETUP':
                extra = 'Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\n'
            response = ('RTSP/1.0 200 OK\r\nCSeq: ' + headers['cseq'] + '\r\n' +
                        extra + 'Session: 12345678\r\nContent-Length: ' +
                        str(len(body)) + '\r\n\r\n' + body)
            self.wfile.write(response.encode())
            if verb == b'PLAY':
                break
        seq = 0
        for n in range(90):
            for i, payload in enumerate(self.server.units):
                seq += 1
                marker = 128 if i == len(self.server.units) - 1 else 0
                packet = struct.pack('!BBHII', 128, marker | 96, seq, 6000*n, 1) + payload
                self.wfile.write(struct.pack('!BBH', 36, 0, len(packet)) + packet)
            time.sleep(1/15)


def read_camera(i):
    with socketserver.TCPServer(('127.0.0.1', 0), Camera) as server:
        server.units = encode(i)
        server.timeout = 5
        worker = threading.Thread(target=server.handle_request, daemon=True)
        worker.start()
        script = feeds.source(dict(ip='127.0.0.1', user='demo', password='sample'))
        script = script.replace(b':554/', f':{server.server_address[1]}/'.encode())
        frames = feeds.decode(script)
        try:
            next(frames)
            rgb = next(frames)
            return [classify(rgb, m['box']) for m in feeds.demo_layout() if m['camera'] == i]
        finally:
            frames.close()
            worker.join(timeout=1)


@unittest.skipUnless(shutil.which('ffmpeg'), 'requires FFmpeg with libx264')
class StreamTest(unittest.TestCase):
    def test_two_feeds(self):
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(read_camera, [0, 1])),
                             [['running', 'running', 'done'], ['red', 'warning']])
