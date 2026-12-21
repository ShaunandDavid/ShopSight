import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import feeds
import network
import pair
import remote
from shopsight import Monitor


class RemoteTests(unittest.TestCase):
    def test_pairing(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'device.key'
            with patch.object(pair,'DEVICE',path), patch.object(pair,'HOME',Path(folder)):
                keys=pair.credentials(True)
                self.assertEqual(keys,pair.credentials(True))
                self.assertNotEqual(*keys)
                self.assertEqual(len(pair.fingerprint(keys)),64)
                self.assertEqual(path.stat().st_mode & 0o777,0o600)

    def test_allowlist(self):
        report=Monitor({'layout':feeds.demo_layout()},True).report(True)
        body=remote.payload(report)
        self.assertTrue(body['demo'])
        self.assertEqual(len(body['machines']),5)
        self.assertNotRegex(json.dumps(body),'box|admin|name|password|url|seconds')

    def test_no_redirect(self):
        with patch.object(remote,'HTTPSConnection') as connection:
            response=connection.return_value.getresponse.return_value
            response.status=307
            self.assertEqual(remote.send({},'example'),307)
            connection.return_value.request.assert_called_once()
            connection.return_value.close.assert_called_once()

    def test_wifi(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'selected'
            wifi=str(uuid.uuid4())
            path.write_text(wifi)
            with patch.object(network,'PROFILE',path),patch.object(network,'nm') as nm:
                for ip in ['192.168.49.32','192.168.49.56']:
                    nm.side_effect=[wifi,ip+'/24']
                    self.assertEqual(network.selected(),ip)
                nm.side_effect=[str(uuid.uuid4()),'192.168.49.56/24']
                with self.assertRaises(ValueError):
                    network.selected()
