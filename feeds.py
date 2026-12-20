"""In-memory camera inputs. FFmpeg gets the camera login only via stdin."""
from io import BytesIO
import os
import select
import subprocess
import time
from urllib.parse import quote
from ipaddress import IPv4Address

import numpy as np
from PIL import Image, ImageDraw

WIDTH, HEIGHT = 1536, 864
SIZE = WIDTH * HEIGHT * 3


def source(camera):
    host = IPv4Address(camera['ip'])
    user = quote(camera['user'], safe='')
    secret = quote(camera['password'], safe='')
    stream = 'stream2' if camera.get('low') else 'stream1'
    url = f'rtsp://{user}:{secret}@{host}:554/{stream}'
    return (f"ffconcat version 1.0\nfile '{url}'\n"
            "option rtsp_transport tcp\noption allowed_media_types video\n"
            "option timeout 5000000\noption analyzeduration 500000\n"
            "option probesize 262144\n").encode()


def decode(script):
    # Sample before scaling and avoid synthetic duplicates when timestamps jump.
    cmd = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-protocol_whitelist',
           'pipe,rtsp,rtp,tcp,udp', '-f', 'concat', '-safe', '0',
           '-analyzeduration', '500000', '-probesize', '262144',
           '-threads', '2', '-i', 'pipe:0', '-an', '-sn', '-dn',
           '-filter_threads', '1', '-vf',
           f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,0.49)',scale={WIDTH}:{HEIGHT}:flags=fast_bilinear",
           '-fps_mode', 'passthrough', '-pix_fmt', 'rgb24', '-threads', '1',
           '-f', 'rawvideo', 'pipe:1']
    # FFmpeg errors may contain the complete URL. Never forward those to logs.
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            proc.stdin.write(script)
            proc.stdin.close()
            while True:
                buf = bytearray()
                end = time.monotonic() + 12
                while len(buf) < SIZE:
                    wait = max(0, end - time.monotonic())
                    if not select.select([proc.stdout], [], [], wait)[0]:
                        raise TimeoutError
                    chunk = os.read(proc.stdout.fileno(), SIZE - len(buf))
                    if not chunk:
                        raise EOFError
                    buf.extend(chunk)
                yield np.frombuffer(buf, np.uint8).reshape(HEIGHT, WIDTH, 3)
        finally:
            proc.kill()


def watch(camera, on_frame, lost):
    script = source(camera)
    while True:
        try:
            for frame in decode(script):
                on_frame(frame)
        except (OSError, EOFError, subprocess.SubprocessError):
            lost()
            time.sleep(2)


def jpeg(frame):
    buf = BytesIO()
    Image.fromarray(frame).save(buf, 'JPEG', quality=92)
    return buf.getvalue()


def demo_layout():
    return [dict(name=f'Machine {i+1}', camera=i // 3, seconds=45 if i < 3 else 30,
                 box=[x / WIDTH, 300 / HEIGHT, (x + 70) / WIDTH, 510 / HEIGHT])
            for i, x in enumerate([350, 735, 1120, 495, 970])]


def demo_frame(cam, t):
    image = Image.new('RGB', (WIDTH, HEIGHT), '#243341')
    paint = ImageDraw.Draw(image)
    for i, item in enumerate(demo_layout()):
        if item['camera'] != cam:
            continue
        x = round(item['box'][0] * WIDTH)
        phase = (t + [10, 39, 46, 42, 22][i]) % (item['seconds'] + 18)
        left = item['seconds'] - phase
        lights = (left <= -10 or (i == 4 and left > 0), -10 < left <= 0, left > 0)
        paint.rectangle((x+28, 510, x+42, 612), '#8e9baa')
        paint.rectangle((x-142, 612, x+212, 864), '#435667')
        for j, color in enumerate(['#ff2441', '#ff9f12', '#19ee81']):
            y = 300 + 70*j
            paint.rounded_rectangle((x, y, x+69, y+68), 7,
                                    fill=color if lights[j] else '#526370')
    return np.array(image)
