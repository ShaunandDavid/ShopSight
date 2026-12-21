from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import unittest

import numpy as np

import feeds
from lights import classify
from walk import DEMO_RECT, H, W, Walk, WalkHandler, normalized


def sample(color):
    rgb = np.zeros((H, W, 3), dtype=np.uint8)
    x,y,r,b = DEMO_RECT
    if color in ('running','warning'):
        rgb[y+40:b,x:r]=(20,240,60)
    if color in ('warning','red'):
        rgb[y:y+20,x:r]=(255,0,0)
    if color=='done':
        rgb[y+20:y+40,x:r]=(245,165,10)
    return rgb


class WalkTests(unittest.TestCase):
    def setUp(self):
        self.w = Walk('stream1')
        self.w.aim(DEMO_RECT)
        self.rgb = sample('running')
        self.w.accept(self.rgb, 0)
        self.w.accept(self.rgb, .5)
        self.command = dict(op='start', ft=15.5, expected='running')

    def test_page_controls(self):
        for stem in ('walk', 'target'):
            page = Path(__file__).with_name(stem+'.html').read_text()
            js = Path(__file__).with_name(stem+'.js').read_text()
            ids = re.findall(r' id="([^"]+)"', page)
            refs = re.findall(r"(?:\$|getElementById)\('([^']+)'\)", js)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertFalse(set(refs)-set(ids))

    def test_floor(self):
        for rc in [(0,0,2,9), (0,0,3,8), (1,1,W+1,H), (7,8,3,2), (0,.5,10,30)]:
            with self.assertRaises(ValueError):
                normalized(rc)
        box = normalized([0,0,3,9])
        self.rgb[6:9,0:3]=(0,220,50)
        self.assertEqual(classify(self.rgb,box),'running')

    def test_every_color(self):
        for i, state in enumerate(['running','done','red','warning','unknown']):
            rgb=sample(state)
            start=1+i*22
            self.w.accept(rgb,start)
            self.w.accept(rgb,start+.5)
            self.w.action(dict(self.command,expected=state), start+1)
            for n in range(40):
                self.w.accept(rgb,start+1+n*.5)
            result=self.w.status(start+21)['history'][0]
            self.assertEqual((result['result'],result['matches']),('Pass',40))
        self.assertEqual(self.w.export().count(b'Pass'),5)
        self.assertNotIn(b'password',self.w.export())

    def test_stable_false_done_overrides_95_percent(self):
        orange=sample('done')
        self.w.action(self.command,1)
        for n in range(40):
            self.w.accept(orange if n in (11,12) else self.rgb,1+n*.5)
        result=self.w.status(21)['history'][0]
        self.assertEqual(result['result'],'Retest')
        self.assertEqual(result['percent'],95)
        self.assertGreater(result['false_done_reads'],0)

    def test_missing_reads_do_not_pass(self):
        self.w.action(self.command,1)
        for n in range(35):
            self.w.accept(self.rgb,1+n*.5)
        result=self.w.status(21)['history'][0]
        self.assertEqual(result['result'],'Check feed')
        self.assertEqual(result['percent'],100)
        self.assertFalse(self.w.status(22)['online'])

    def test_invalid_distance_and_interlock(self):
        for ft in [0,-1,None,'10',True,float('nan')]:
            with self.assertRaises(ValueError):
                self.w.action(dict(self.command,ft=ft),1)
        with self.assertRaises(ValueError):
            self.w.action(self.command,4)
        self.w.action(self.command,1)
        with self.assertRaises(ValueError):
            self.w.action(dict(op='aim',rect=DEMO_RECT),2)
        self.w.action(dict(op='cancel'),2)
        self.assertEqual(self.w.status(21)['history'],[])

    def test_interruption(self):
        import time
        start=time.monotonic()
        self.w.accept(self.rgb,start-.5)
        self.w.accept(self.rgb,start)
        self.w.action(self.command)
        self.w.lost()
        self.assertEqual(self.w.status()['history'][0]['result'],'Interrupted')
        self.assertIsNone(self.w.picture(True))

    def test_http(self):
        with ThreadingHTTPServer(('127.0.0.1',0), WalkHandler) as s:
            s.walk=self.w
            s.bearer=b'Bearer local-test'
            thread=threading.Thread(target=s.serve_forever,daemon=True)
            thread.start()
            def req(path,body=None,auth=True):
                c=HTTPConnection(*s.server_address,timeout=5)
                headers={'Content-Type':'application/json'}
                if auth:
                    headers['Authorization']='Bearer local-test'
                c.request('POST' if body else 'GET',path,json.dumps(body) if body else None,headers)
                response=c.getresponse()
                content=response.read()
                c.close()
                return response.status, content
            try:
                for route in ['/status','/crop','/still','/results.csv','/action']:
                    self.assertEqual(req(route,auth=False)[0],401)
                self.assertEqual(req('/target',auth=False)[0],200)
                self.assertEqual(req('/frame/0')[0],404)
                self.w.accept(feeds.demo_frame(0,0))
                self.assertTrue(req('/still')[1].startswith(b'\xff\xd8'))
                self.assertEqual(req('/action',dict(op='aim',rect=[350,300,420,510]))[0],204)
                self.w.accept(feeds.demo_frame(0,0))
                self.w.accept(feeds.demo_frame(0,0))
                self.assertTrue(req('/crop')[1].startswith(b'\x89PNG'))
                self.assertEqual(json.loads(req('/status')[1])['stable'],'running')
                self.assertEqual(req('/action',self.command)[0],204)
            finally:
                s.shutdown()
                thread.join()
