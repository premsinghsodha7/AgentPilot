import io
import json
import threading
import time
import unittest
from unittest.mock import patch

from agentpilot.downloads import ModelDownload, validate_model


class DownloadTests(unittest.TestCase):
    def wait_done(self, download):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if download.snapshot()['status'] not in {'starting', 'downloading', 'cancelling'}:
                return download.snapshot()
            time.sleep(.01)
        self.fail('Download did not finish')

    def test_streamed_download_requires_success(self):
        lines = [json.dumps({'status': 'pulling', 'completed': 5, 'total': 10}), json.dumps({'status': 'success'})]
        payload = ('\n'.join(lines) + '\n').encode()
        with patch('urllib.request.urlopen', return_value=io.BytesIO(payload)) as call:
            download = ModelDownload()
            download.start('smollm2:135m')
            self.assertEqual(self.wait_done(download)['status'], 'finished')
            req = call.call_args.args[0]
            self.assertEqual(req.full_url, 'http://127.0.0.1:11434/api/pull')
            self.assertEqual(json.loads(req.data)['model'], 'smollm2:135m')

    def test_truncated_and_error_streams_are_not_success(self):
        for data in [b'', b'{"status":"pulling"}\n', b'{"error":"not found"}\n']:
            with patch('urllib.request.urlopen', return_value=io.BytesIO(data)):
                download = ModelDownload(); download.start('smollm2:135m')
                self.assertEqual(self.wait_done(download)['status'], 'error')

    def test_model_names_do_not_allow_urls_or_cloud(self):
        for name in ['https://example.com/model', 'model:cloud', 'bad/../model', '', None, 'a' * 101]:
            with self.assertRaises(ValueError): validate_model(name)

    def test_cancel_stops_stream_and_rejects_a_second_pull_while_busy(self):
        ready, proceed = threading.Event(), threading.Event()
        class Stream:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def __iter__(self):
                ready.set(); proceed.wait(2)
                yield b'{"status":"pulling","completed":5,"total":10}\n'
        with patch('urllib.request.urlopen', return_value=Stream()):
            download = ModelDownload(); download.start('smollm2:135m')
            self.assertTrue(ready.wait(1))
            with self.assertRaises(ValueError): download.start('another:tag')
            download.cancel(); proceed.set()
            self.assertEqual(self.wait_done(download)['status'], 'cancelled')
