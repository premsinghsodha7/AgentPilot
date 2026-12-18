import base64
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agentpilot.speech import SpeechSession, SystemVoice


class SpeechTests(unittest.TestCase):
    def test_consent_offline_worker_and_result(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); python = root / 'python'; python.touch(); model = root / 'model'; model.mkdir(); (model / 'model.bin').touch()
            session = SpeechSession(str(python), str(model)); audio = base64.b64encode(b'synthetic audio').decode()
            with self.assertRaises(ValueError): session.start(audio, False)
            with self.assertRaises(ValueError): session.start('%%%invalid', True)
            class Process:
                returncode = 0
                def communicate(self, input=None, timeout=None):
                    self.input = input
                    return json.dumps({'text': 'Synthetic transcript', 'language': 'en'}).encode(), b''
                def poll(self): return 0
            process = Process()
            with patch('agentpilot.speech.subprocess.Popen', return_value=process) as popen:
                session.start(audio, True)
                deadline = time.monotonic() + 3
                while session.snapshot()['status'] == 'thinking' and time.monotonic() < deadline: time.sleep(.01)
                self.assertEqual(session.snapshot()['text'], 'Synthetic transcript')
                self.assertEqual(process.input, b'synthetic audio')
                self.assertEqual(popen.call_args.kwargs['env']['HF_HUB_OFFLINE'], '1')
                self.assertIn('-I', popen.call_args.args[0])
            session.cancel(); self.assertEqual(session.snapshot()['text'], '')

    def test_unconfigured_worker_refuses_recording(self):
        session = SpeechSession()
        self.assertFalse(session.snapshot()['configured'])
        with self.assertRaises(ValueError): session.start('YQ==', True)

    def test_cancel_stops_worker_and_discards_result(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); python = root / 'python'; python.touch(); model = root / 'model'; model.mkdir(); (model / 'model.bin').touch()
            session = SpeechSession(str(python), str(model)); started = threading.Event(); released = threading.Event()
            class Process:
                returncode = None
                def communicate(self, input=None, timeout=None):
                    started.set(); released.wait(2); self.returncode = -15
                    return b'{"text":"stale"}', b''
                def poll(self): return self.returncode
                def terminate(self): released.set()
            with patch('agentpilot.speech.subprocess.Popen', return_value=Process()):
                session.start(base64.b64encode(b'audio').decode(), True)
                self.assertTrue(started.wait(1)); session.cancel()
                self.assertEqual(session.snapshot()['status'], 'idle')
                self.assertEqual(session.snapshot()['text'], '')

    def test_system_voice_requires_consent_and_can_be_interrupted(self):
        voice = SystemVoice(); started, released = threading.Event(), threading.Event()
        class Process:
            returncode = None
            def communicate(self, input=None, timeout=None): started.set(); released.wait(2); self.returncode = -15; return b'', b''
            def poll(self): return self.returncode
            def terminate(self): released.set()
        with patch('agentpilot.speech.sys.platform', 'darwin'), patch('pathlib.Path.is_file', return_value=True), patch('agentpilot.speech.subprocess.Popen', return_value=Process()) as popen:
            with self.assertRaises(ValueError): voice.start('Hello', False)
            voice.start('Hello', True); self.assertTrue(started.wait(1))
            with self.assertRaises(ValueError): voice.start('Another', True)
            voice.stop(); self.assertEqual(voice.snapshot()['status'], 'idle')
            self.assertEqual(popen.call_args.args[0], ['/usr/bin/say'])
