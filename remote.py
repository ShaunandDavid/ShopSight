"""Optional outbound relay. The credentials, full frames and camera links stay local."""
import json
import shutil
import subprocess
import threading
import time
from http.client import HTTPSConnection, HTTPException

import pair

HOST = 'shopsight-xenteck.vercel.app'
FIELDS = ('camera', 'state', 'age', 'elapsed', 'target', 'finishes')


def payload(report):
    return dict(demo=report['demo'], cameras=report['cameras'],
                machines=[{k: m[k] for k in FIELDS} for m in report['machines']])


def send(body, key):
    # HTTPSConnection checks the certificate and never follows redirects.
    conn = HTTPSConnection(HOST, timeout=5)
    try:
        conn.request('POST', '/api/status', json.dumps(body).encode(),
                     {'Authorization': 'Bearer '+key, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            return response.status
        return 200 if json.loads(response.read(512)) == {'ok': True} else 502
    finally:
        conn.close()


def publish(monitor, key):
    previous = result = None
    due = 0
    retry = 1
    while True:
        body = payload(monitor.report(False))
        signature = (body['cameras'], [(m['state'], m['finishes'], m['target'])
                                       for m in body['machines']])
        if time.monotonic() >= due or previous != signature:
            try:
                status = send(body, key)
            except (OSError, ValueError, HTTPException):
                status = 0
            if status != result:
                print('Cloud connected' if status == 200 else
                      'Cloud unavailable (%s). Retrying. Local monitor still running.' %
                      (status or 'network'), flush=True)
                result = status
            if status != 200:
                time.sleep(retry)
                retry = min(15, retry*2)
                due = 0
                continue
            previous, due, retry = signature, time.monotonic()+8, 1
        time.sleep(.5)


def start(monitor):
    key, _ = pair.credentials()
    threading.Thread(target=publish, args=(monitor, key), daemon=True).start()


def viewer():
    _, key = pair.credentials()
    url = 'https://'+HOST+'/#'+key
    print('Private viewer link. Give only to approved viewers.\n'+url, flush=True)
    if shutil.which('qrencode'):
        subprocess.run(['qrencode', '-t', 'ANSIUTF8'], input=url.encode(), check=True)


if __name__ == '__main__':
    viewer()
