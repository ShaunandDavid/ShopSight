from http.client import HTTPConnection
import json
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np

import feeds
from lights import classify, Cycle
import shopsight as app


class Logic(unittest.TestCase):
    def test_dim_ambiguous_and_white(self):
        box = [0, 0, 1, 1]
        frame = np.full((30, 10, 3), 240, np.uint8)
        self.assertEqual(classify(frame, box), 'unknown')
        frame[:10] = (110, 0, 0)
        self.assertEqual(classify(frame, box), 'unknown')
        frame[12:17, 2:7] = (255, 220, 60)
        self.assertEqual(classify(frame, box), 'done')
        frame[22:27, 2:7] = (20, 255, 130)
        self.assertEqual(classify(frame, box), 'unknown')
        self.assertEqual(classify(frame, [0, 0, .1, .1]), 'unknown')

    def setUp(self):
        self.c = Cycle(10)
        self.t = 0

    def light(self, color, samples=2):
        for _ in range(samples):
            self.c.update(color, self.t)
            self.t += .5

    def test_red_green_and_overrun(self):
        self.light('red')
        self.light('running', 20)
        self.light('warning', 6)
        row = self.c.report(self.t)
        self.assertEqual((row['state'], row['elapsed'], row['finishes']), ('warning', 13, 0))
        self.light('done', 6)
        self.assertEqual(self.c.finishes, 1)
        self.assertEqual(list(self.c.samples), [13])

    def test_glare(self):
        self.light('running')
        self.light('done', 1)
        self.light('running')
        self.assertEqual(self.c.state, 'running')
        self.assertEqual(self.c.finishes, 0)
        self.assertIsNone(self.c.started)

    def test_median_rejects_one_long_cycle(self):
        for length in [9, 10, 11, 200, 10]:
            self.light('red')
            self.light('running', 2*length)
            self.light('done')
        row = self.c.report(self.t)
        self.assertEqual(row['target'], 10)
        self.assertTrue(row['learned'])

    def test_stale_and_restart(self):
        self.light('red')
        self.light('running')
        self.t += 3
        self.assertEqual(self.c.report(self.t)['state'], 'offline')
        self.light('running')
        self.assertIsNone(self.c.started)
        self.light('unknown')
        self.light('done')
        self.assertEqual(self.c.finishes, 0)

    def test_validate(self):
        for field, value in [('name',''), ('seconds', -3), ('camera',2),
                             ('box',[0,0,0,0]), ('box',[0,0,float('nan'),1])]:
            bad = dict(feeds.demo_layout()[0])
            bad[field] = value
            with self.assertRaises(ValueError):
                app.validate(bad)

    def test_url_encoding(self):
        s = feeds.source(dict(ip='192.168.1.99', user='a@user', password="x:/'\ny", low=True))
        self.assertIn(b'a%40user:x%3A%2F%27%0Ay@192.168.1.99:554/stream2', s)


class HTTP(unittest.TestCase):
    def setUp(self):
        config = dict(layout=feeds.demo_layout(), viewer='team', admin='owner',
                      cameras=[dict(password='secret-camera-data')])
        self.m = app.Monitor(config)
        for _ in range(2):
            self.m.accept(0, feeds.demo_frame(0, 0))
        self.server = app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        self.server.monitor = self.m
        self.thread = threading.Thread(target=self.server.serve_forever, args=(.02,))
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def fetch(self, path, key='', body=None):
        conn = HTTPConnection(*self.server.server_address, timeout=2)
        try:
            conn.request('GET' if body is None else 'POST', path,
                         body=json.dumps(body) if body is not None else None,
                         headers={'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_public_bundle(self):
        for path in ['/', '/app.js', '/style.css']:
            self.assertEqual(self.fetch(path)[0], 200)
        self.assertNotEqual(self.fetch('/../settings.json','owner')[0], 200)

    def test_access(self):
        self.assertEqual(self.fetch('/status')[0], 401)
        status, body = self.fetch('/status','team')
        self.assertEqual(status, 200)
        self.assertNotIn(b'secret-camera-data', body)
        self.assertNotIn(b'box', body)
        self.assertEqual(json.loads(body)['cameras'], [True, False])
        self.assertEqual(self.fetch('/frame/0','team')[0], 403)
        self.assertEqual(self.fetch('/calibrate','team',{})[0], 403)
        self.assertEqual(self.fetch('/frame/0','owner')[1][:2], b'\xff\xd8')
        self.assertEqual(self.fetch('/frame/1','owner')[0], 503)
        self.m.lost(0)
        self.assertEqual(self.fetch('/frame/0','owner')[0], 503)

    def test_save(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'settings.json'
            with patch.object(app, 'HOME', path.parent), patch.object(app, 'SETTINGS', path):
                item = dict(feeds.demo_layout()[0], name='Station X', index=0)
                self.assertEqual(self.fetch('/calibrate','owner',dict(item,index=-1))[0],400)
                self.assertEqual(self.fetch('/calibrate','owner',item)[0],204)
                self.assertEqual(json.loads(path.read_text())['layout'][0]['name'],'Station X')
                self.assertEqual(path.stat().st_mode & 0o777,0o600)
