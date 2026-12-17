import importlib.util
import io
import time
import unittest
from unittest.mock import patch

from agentpilot.desktop import DesktopSession, target_unchanged, validate_desktop_action

ALLOWED = {'supported': True, 'screen': True, 'accessibility': True, 'dependency': True}


class FakeDesktop:
    def __init__(self): self.executed = []
    def capture(self): return b'synthetic screenshot', (1440, 900)
    def execute(self, action, size): self.executed.append((action, size))


class DesktopTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'Pillow is an optional desktop dependency')
    def test_target_crop_detects_a_changed_target(self):
        from PIL import Image
        def image(changed=False):
            frame = Image.new('RGB', (1280, 800), 'white')
            if changed: frame.putpixel((100, 100), (0, 0, 0))
            data = io.BytesIO(); frame.save(data, format='PNG'); return data.getvalue()
        before, after = image(), image(True)
        self.assertFalse(target_unchanged(before, after, {'x': 100, 'y': 100}))
        self.assertTrue(target_unchanged(before, after, {'x': 500, 'y': 500}))

    def wait_for(self, predicate):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if predicate(): return
            time.sleep(.01)
        self.fail('Desktop session did not reach expected state')

    def test_controls_are_bounded_and_key_actions_require_focus_point(self):
        for action in [{'action': 'navigate', 'url': 'https://example.com'},
                       {'action': 'press', 'key': 'Enter'},
                       {'action': 'hotkey', 'x': 10, 'y': 20, 'keys': 'command+q'},
                       {'action': 'type', 'x': 10, 'y': 20, 'text': 'line\nsubmit'},
                       {'action': 'click', 'x': -1, 'y': 20}]:
            with self.assertRaises(ValueError): validate_desktop_action(action)
        self.assertEqual(validate_desktop_action({'action': 'hotkey', 'x': 10, 'y': 20, 'keys': 'command+space'})['keys'], 'command+space')

    def test_cannot_start_without_opt_in_and_os_permissions(self):
        body = {'task': 'Test', 'model': 'local', 'consent': True}
        with self.assertRaises(ValueError): DesktopSession().start(body)
        with patch('agentpilot.desktop.permissions', return_value={**ALLOWED, 'screen': False}):
            with self.assertRaises(ValueError): DesktopSession(True).start(body)
        with patch('agentpilot.desktop.permissions', return_value=ALLOWED):
            with self.assertRaises(ValueError): DesktopSession(True).start({**body, 'consent': False})

    def test_approval_executes_once_and_completion_is_reviewed(self):
        backend = FakeDesktop()
        actions = [{'action': 'click', 'x': 10, 'y': 20}, {'action': 'finish', 'summary': 'Done'}]
        session = DesktopSession(True)
        with patch('agentpilot.desktop.permissions', return_value=ALLOWED), patch('agentpilot.desktop.NativeDesktop', return_value=backend), patch('agentpilot.desktop.propose_desktop', side_effect=actions), patch('agentpilot.desktop.target_unchanged', return_value=True):
            session.start({'task': 'Test', 'model': 'local', 'consent': True})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            self.assertEqual(backend.executed, [])
            with self.assertRaises(ValueError): session.decide(True, session.run_id + 1, 1)
            session.decide(True, session.run_id, 1)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            self.assertEqual(len(backend.executed), 1)
            session.decide(True, session.run_id, 2)
            self.wait_for(lambda: session.snapshot()['status'] == 'finished')
            self.assertEqual(session.snapshot()['message'], 'Done')

    def test_changed_target_cancels_without_execution(self):
        backend = FakeDesktop()
        actions = [{'action': 'click', 'x': 10, 'y': 20}, {'action': 'finish', 'summary': 'Stopped'}]
        session = DesktopSession(True)
        with patch('agentpilot.desktop.permissions', return_value=ALLOWED), patch('agentpilot.desktop.NativeDesktop', return_value=backend), patch('agentpilot.desktop.propose_desktop', side_effect=actions), patch('agentpilot.desktop.target_unchanged', return_value=False):
            session.start({'task': 'Test', 'model': 'local', 'consent': True})
            self.wait_for(lambda: session.snapshot()['status'] == 'approval')
            session.decide(True, session.run_id, 1)
            self.wait_for(lambda: session.snapshot()['status'] == 'approval' and session.snapshot()['step'] == 2)
            self.assertEqual(backend.executed, [])
            self.assertIn('target changed', session.snapshot()['events'][0])
            session.stop()
            self.wait_for(lambda: session.snapshot()['status'] == 'stopped')
