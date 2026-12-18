import struct
import threading
import time
import unittest
from unittest.mock import patch

from agentpilot.ocr import parse_tsv, run_ocr
from agentpilot.vision import SnapshotSession

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\x0dIHDR' + struct.pack('!II', 100, 80)
TSV = (b'level\tleft\ttop\twidth\theight\tconf\ttext\n'
       b'1\t0\t0\t100\t80\t-1\t\n'
       b'5\t10\t20\t30\t15\t94.6\tHello\n'
       b'5\t90\t20\t30\t15\t99\tout-of-bounds\n')


class OcrTests(unittest.TestCase):
    def test_tsv_keeps_only_bounded_word_boxes(self):
        result = parse_tsv(TSV)
        self.assertEqual((result['width'], result['height']), (100, 80))
        self.assertEqual(result['words'], [{'text': 'Hello', 'confidence': 94.6, 'left': 10, 'top': 20, 'width': 30, 'height': 15}])
        with self.assertRaises(ValueError): parse_tsv(b'bad')
        blank = TSV.split(b'5\t', 1)[0]
        self.assertEqual(parse_tsv(blank)['words'], [])

    def test_worker_uses_stdin_and_no_shell(self):
        class Process:
            returncode = 0
            def communicate(self, input=None, timeout=None):
                self.input, self.timeout = input, timeout
                return TSV, b''
        process = Process()
        with patch('agentpilot.ocr.find_tesseract', return_value='/example/tesseract'), patch('agentpilot.ocr.subprocess.Popen', return_value=process) as launch:
            result = run_ocr(PNG, lambda p: p is process)
        self.assertEqual(process.input, PNG)
        self.assertEqual(launch.call_args.args[0], ['/example/tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', '11', 'tsv'])
        self.assertNotIn('shell', launch.call_args.kwargs)
        self.assertEqual(result['words'][0]['text'], 'Hello')
        with self.assertRaises(ValueError): run_ocr(b'bad', lambda _: True)
        oversized = PNG[:16] + struct.pack('!II', 20000, 20000)
        with patch('agentpilot.ocr.find_tesseract', return_value='/example/tesseract'), patch('agentpilot.ocr.subprocess.Popen') as launch:
            with self.assertRaises(ValueError): run_ocr(oversized, lambda _: True)
            launch.assert_not_called()

    def test_consent_and_clear_invalidate_inflight_result(self):
        session = SnapshotSession(True); session.images['before'] = PNG
        with self.assertRaises(ValueError): session.recognize('before', False)
        started, finish = threading.Event(), threading.Event()
        class Process:
            terminated = False
            def poll(self): return None
            def terminate(self): self.terminated = True
        process = Process()
        def slow(_image, register):
            self.assertTrue(register(process)); started.set(); finish.wait(2)
            return {'width': 100, 'height': 80, 'words': [], 'truncated': False}
        with patch('agentpilot.vision.run_ocr', side_effect=slow):
            session.recognize('before', True); self.assertTrue(started.wait(1)); session.clear(); finish.set()
            deadline = time.monotonic() + 1
            while session.snapshot()['status'] != 'idle' and time.monotonic() < deadline: time.sleep(.01)
        self.assertTrue(process.terminated)
        self.assertIsNone(session.snapshot()['ocr']); self.assertFalse(session.snapshot()['images'])

    def test_clear_before_worker_registers_rejects_process(self):
        session = SnapshotSession(True); session.images['before'] = PNG
        started, release, finished = threading.Event(), threading.Event(), threading.Event()
        registered = []
        def delayed(_image, register):
            started.set(); release.wait(2); registered.append(register(object())); finished.set()
            return {'width': 100, 'height': 80, 'words': [], 'truncated': False}
        with patch('agentpilot.vision.run_ocr', side_effect=delayed):
            session.recognize('before', True); self.assertTrue(started.wait(1))
            session.clear(); release.set(); self.assertTrue(finished.wait(1))
        self.assertEqual(registered, [False]); self.assertIsNone(session.snapshot()['ocr'])
