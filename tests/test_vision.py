import io
import json
import base64
import unittest
import threading
import time
import struct
from unittest.mock import patch

from agentpilot.vision import ask_snapshots, SnapshotSession

PNG = b'\x89PNG\r\n\x1a\nsynthetic'


class SnapshotTests(unittest.TestCase):
    def test_window_import_consent_one_use_and_clear_race(self):
        session = SnapshotSession(True)
        image = b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\x0dIHDR' + struct.pack('!II', 100, 80)
        encoded = base64.b64encode(image).decode()
        with self.assertRaises(ValueError): session.prepare_window('before', False)
        plan = session.prepare_window('before', True)
        session.clear()
        with self.assertRaises(ValueError): session.import_window(plan['id'], encoded)
        self.assertEqual(session.images, {})
        plan = session.prepare_window('before', True)
        with self.assertRaises(ValueError): session.import_window(plan['id'], 'not base64')
        session.import_window(plan['id'], encoded)
        self.assertEqual(session.images['before'], image)
        with self.assertRaises(ValueError): session.import_window(plan['id'], encoded)
        with self.assertRaises(ValueError): SnapshotSession(False).prepare_window('before', True)
    def test_consent_preview_pair_and_clear(self):
        session = SnapshotSession(True)
        allowed = {'supported': True, 'screen': True, 'dependency': True, 'accessibility': False}
        with patch('agentpilot.desktop.permissions', return_value=allowed), patch('agentpilot.desktop.NativeDesktop') as desktop:
            desktop.return_value.capture.side_effect = [(PNG, (1, 1)), (PNG + b'after', (1, 1))]
            with self.assertRaises(ValueError): session.capture('before', False)
            desktop.assert_not_called()
            session.capture('before', True); session.capture('after', True)
            self.assertEqual(set(session.snapshot()['images']), {'before', 'after'})
            with patch('agentpilot.vision.ask_snapshots', return_value='Different') as ask:
                with self.assertRaises(ValueError): session.ask('local', 'Compare', 'compare', False)
                session.ask('local', 'Compare', 'compare', True)
                deadline = time.monotonic() + 3
                while session.snapshot()['status'] == 'thinking' and time.monotonic() < deadline: time.sleep(.01)
                self.assertEqual(session.snapshot()['answer'], 'Different')
                self.assertEqual(ask.call_args.args[2], [PNG, PNG + b'after'])
            session.clear(); self.assertEqual(session.snapshot()['images'], {})

    def test_clear_discards_inflight_result(self):
        session = SnapshotSession(True); session.images['before'] = PNG
        started, release, finished = threading.Event(), threading.Event(), threading.Event()
        def slow(*_): started.set(); release.wait(2); finished.set(); return 'stale answer'
        with patch('agentpilot.vision.ask_snapshots', side_effect=slow):
            session.ask('local', 'Question', 'before', True); self.assertTrue(started.wait(1))
            session.clear(); release.set()
            self.assertTrue(finished.wait(1))
        self.assertEqual(session.snapshot()['answer'], '')
        self.assertEqual(session.snapshot()['images'], {})

    def test_disabled_or_missing_permissions_refuses_capture(self):
        with self.assertRaises(ValueError): SnapshotSession().capture('before', True)
        with patch('agentpilot.desktop.permissions', return_value={'supported': True, 'screen': False, 'dependency': True}):
            with self.assertRaises(ValueError): SnapshotSession(True).capture('before', True)

    def test_use_evidence_requires_consent_and_preserves_order(self):
        session = SnapshotSession(True)
        evidence = {'before': base64.b64encode(PNG).decode(), 'after': base64.b64encode(PNG + b'after').decode()}
        with self.assertRaises(ValueError): session.use_evidence(evidence, False)
        session.use_evidence(evidence, True)
        self.assertEqual(session.images, {'before': PNG, 'after': PNG + b'after'})
        with self.assertRaises(ValueError): session.use_evidence({'before': 'invalid', 'after': ''}, True)
        self.assertEqual(session.images['before'], PNG)

    def test_validation_precedes_model_access(self):
        with patch('agentpilot.vision.require_downloaded_model') as check:
            for images in ([], [b'not an image'], [PNG] * 3, [PNG, b'bad']):
                with self.assertRaises(ValueError): ask_snapshots('local', 'Describe', images)
            check.assert_not_called()

    def test_pair_is_ordered_and_sends_only_to_loopback(self):
        seen = []
        def respond(request, timeout):
            seen.append(request)
            return io.BytesIO(json.dumps({'message': {'content': 'Visible difference'}}).encode())
        with patch('agentpilot.vision.require_downloaded_model') as check, patch('urllib.request.build_opener') as build:
            build.return_value.open.side_effect = respond
            self.assertEqual(ask_snapshots('local', 'What changed?', [PNG, PNG + b'after']), 'Visible difference')
        self.assertEqual(build.call_args.args[0].proxies, {})
        check.assert_called_once_with('local')
        self.assertEqual(seen[0].full_url, 'http://127.0.0.1:11434/api/chat')
        message = json.loads(seen[0].data)['messages'][-1]
        self.assertEqual(len(message['images']), 2)
        self.assertIn('before, then after', message['content'])
        self.assertIn('does not prove', message['content'])
        self.assertIn('Do not infer that an action or transaction caused a difference', message['content'])
