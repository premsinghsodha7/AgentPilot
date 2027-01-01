import sys
import threading
import time
import types
import unittest
from unittest.mock import patch

from agentpilot import window_target
from agentpilot.vision import SnapshotSession

TARGET = {'window_id': 12, 'pid': 34, 'owner': 'Synthetic', 'title': 'Test window', 'width': 600, 'height': 400}
PNG = b'\x89PNG\r\n\x1a\nsynthetic'
PERMISSIONS = {'supported': True, 'screen': True, 'dependency': True, 'accessibility': False}


class WindowTargetTests(unittest.TestCase):
    def test_window_enumeration_filters_unsafe_or_unnamed_entries(self):
        def row(**kwargs):
            base = {'kCGWindowNumber': 12, 'kCGWindowOwnerPID': 34, 'kCGWindowOwnerName': 'Synthetic', 'kCGWindowName': 'Test window', 'kCGWindowBounds': {'Width': 600, 'Height': 400}, 'kCGWindowLayer': 0, 'kCGWindowAlpha': 1}
            base.update(kwargs); return base
        fake = types.SimpleNamespace(kCGWindowListOptionOnScreenOnly=1, kCGNullWindowID=0,
            CGWindowListCopyWindowInfo=lambda *_: [row(), row(kCGWindowLayer=1), row(kCGWindowName=''), row(kCGWindowBounds={'Width': 1, 'Height': 1})])
        with patch.object(window_target.sys, 'platform', 'darwin'), patch.dict(sys.modules, {'Quartz': fake}):
            self.assertEqual(window_target.windows(), [TARGET])

    def test_identity_change_fails_before_capture(self):
        altered = {**TARGET, 'title': 'Changed'}
        with patch('agentpilot.window_target.windows', return_value=[altered]):
            with self.assertRaises(ValueError): window_target.capture_window(TARGET)

    def test_identity_change_after_capture_discards_pixels(self):
        fake_quartz = types.SimpleNamespace(CGRectNull=None, kCGWindowListOptionIncludingWindow=1, kCGWindowImageBoundsIgnoreFraming=0,
            CGWindowListCreateImage=lambda *_: object(), CGImageGetWidth=lambda _: 100, CGImageGetHeight=lambda _: 80,
            CFDataCreateMutable=lambda *_: b'fake', CGImageDestinationCreateWithData=lambda *_: object(),
            CGImageDestinationAddImage=lambda *_: None, CGImageDestinationFinalize=lambda *_: True)
        class FakeImage:
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def convert(self, _): return self
            def thumbnail(self, _): pass
            def save(self, stream, **_): stream.write(PNG)
        fake_pil = types.ModuleType('PIL'); fake_pil.Image = types.SimpleNamespace(open=lambda _: FakeImage())
        with patch('agentpilot.window_target.windows', side_effect=[[TARGET], [{**TARGET, 'pid': 35}]]), patch.dict(sys.modules, {'Quartz': fake_quartz, 'PIL': fake_pil}):
            with self.assertRaises(ValueError): window_target.capture_window(TARGET)

    def test_list_and_capture_require_consent_and_one_use(self):
        session = SnapshotSession(True)
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), patch('agentpilot.vision.windows', return_value=[TARGET]):
            with self.assertRaises(ValueError): session.list_native_windows(False)
            listed = session.list_native_windows(True)
        self.assertEqual(len(listed), 1); self.assertNotIn('pid', listed[0]); self.assertNotIn('window_id', listed[0])
        with self.assertRaises(ValueError): session.capture_native_window(listed[0]['id'], 'before', False)
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), patch('agentpilot.vision.capture_window', return_value=PNG):
            session.capture_native_window(listed[0]['id'], 'before', True)
            deadline = time.monotonic() + 2
            while session.snapshot()['status'] == 'window-capturing' and time.monotonic() < deadline: time.sleep(.01)
            self.assertEqual(session.images['before'], PNG)
            with self.assertRaises(ValueError): session.capture_native_window(listed[0]['id'], 'before', True)

    def test_expired_or_cleared_list_rejects_capture(self):
        session = SnapshotSession(True)
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), patch('agentpilot.vision.windows', return_value=[TARGET]), patch('agentpilot.vision.time.monotonic', return_value=100):
            listed = session.list_native_windows(True)
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), patch('agentpilot.vision.time.monotonic', return_value=161):
            with self.assertRaises(ValueError): session.capture_native_window(listed[0]['id'], 'before', True)
        session.clear()
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), self.assertRaises(ValueError): session.capture_native_window(listed[0]['id'], 'before', True)

    def test_revoked_permissions_or_window_list_refuse_capture(self):
        session = SnapshotSession(True)
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), patch('agentpilot.vision.windows', return_value=[TARGET]): listed = session.list_native_windows(True)
        with patch('agentpilot.desktop.permissions', return_value={**PERMISSIONS, 'screen': False}), patch('agentpilot.vision.capture_window') as capture:
            with self.assertRaises(ValueError): session.capture_native_window(listed[0]['id'], 'before', True)
            capture.assert_not_called()
        session.clear_native_windows()
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), self.assertRaises(ValueError): session.capture_native_window(listed[0]['id'], 'before', True)

    def test_clear_discards_inflight_capture(self):
        session = SnapshotSession(True)
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), patch('agentpilot.vision.windows', return_value=[TARGET]): listed = session.list_native_windows(True)
        started, finish, done = threading.Event(), threading.Event(), threading.Event()
        def capture(_): started.set(); finish.wait(2); done.set(); return PNG
        with patch('agentpilot.desktop.permissions', return_value=PERMISSIONS), patch('agentpilot.vision.capture_window', side_effect=capture):
            session.capture_native_window(listed[0]['id'], 'before', True); self.assertTrue(started.wait(1)); session.clear(); finish.set(); self.assertTrue(done.wait(1))
        self.assertEqual(session.snapshot()['images'], {})
