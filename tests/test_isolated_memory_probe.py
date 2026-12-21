import json
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from agentpilot.isolated_memory_probe import MemoryProbe, run_probe


class MemoryProbeTests(unittest.TestCase):
    def test_requires_consent_before_starting_any_runtime(self):
        with patch('agentpilot.isolated_memory_probe.IsolatedOllama') as isolated:
            with self.assertRaises(ValueError): run_probe('qwen2.5:0.5b', False)
            isolated.assert_not_called()

    @patch('agentpilot.isolated_memory_probe.sys.platform', 'darwin')
    def test_refuses_inference_when_monitor_has_no_baseline(self):
        with patch('agentpilot.isolated_memory_probe.IsolatedOllama') as isolated, patch('agentpilot.isolated_memory_probe.FootprintObserver') as observer, patch('agentpilot.isolated_memory_probe.urllib.request.build_opener') as opener:
            isolated.return_value.__enter__.return_value.process.pid = 99
            observer.return_value.wait_for_sample.return_value = False
            with self.assertRaises(RuntimeError): run_probe('qwen2.5:0.5b', True)
            observer.return_value.stop.assert_called_once()
            opener.assert_not_called()

    @patch('agentpilot.isolated_memory_probe.sys.platform', 'darwin')
    def test_reports_sample_as_estimate_not_model_peak(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({'model': 'qwen2.5:0.5b', 'done': True, 'message': {'content': ' '.join(['READY'] * 32)}}).encode()
        with patch('agentpilot.isolated_memory_probe.IsolatedOllama') as isolated, patch('agentpilot.isolated_memory_probe.FootprintObserver') as observer, patch('agentpilot.isolated_memory_probe.urllib.request.build_opener') as opener:
            instance = isolated.return_value.__enter__.return_value
            instance.process.pid = 99; instance.url = 'http://127.0.0.1:1234'
            observer.return_value.wait_for_sample.return_value = True
            observer.return_value.stop.return_value = {'samples': 2, 'sampled_tree_footprint_bytes': 123, 'error': None}
            observer.return_value.summarize_window.side_effect = [
                {'samples': 1, 'sampled_tree_footprint_bytes': value} for value in (110, 105, 120)]
            opener.return_value.open.return_value = response
            result = run_probe('qwen2.5:0.5b', True)
        self.assertIsNone(result['peak_ram_bytes'])
        self.assertEqual(result['observation']['sampled_tree_footprint_bytes'], 123)
        self.assertEqual(result['observation']['inference_sampled_tree_footprint_bytes'], 120)
        self.assertEqual(result['observation']['inference_samples'], 3)
        self.assertEqual(result['inference_runs'], 3)
        self.assertEqual(opener.return_value.open.call_count, 3)
        self.assertTrue(result['reply'].startswith('READY READY'))
        self.assertTrue(result['matched_expected'])
        self.assertIn('not a guaranteed', result['method'])

    @patch('agentpilot.isolated_memory_probe.sys.platform', 'darwin')
    def test_no_inference_sample_suppresses_measurements(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({'model': 'qwen2.5:0.5b', 'done': True, 'message': {'content': ' '.join(['READY'] * 32)}}).encode()
        with patch('agentpilot.isolated_memory_probe.IsolatedOllama') as isolated, patch('agentpilot.isolated_memory_probe.FootprintObserver') as observer, patch('agentpilot.isolated_memory_probe.urllib.request.build_opener') as opener:
            instance = isolated.return_value.__enter__.return_value
            instance.process.pid = 99; instance.url = 'http://127.0.0.1:1234'
            observer.return_value.wait_for_sample.return_value = True
            observer.return_value.stop.return_value = {'samples': 1, 'sampled_tree_footprint_bytes': 123, 'largest_single_process_peak_bytes': 100, 'error': None}
            observer.return_value.summarize_window.side_effect = [
                {'samples': 1, 'sampled_tree_footprint_bytes': 100},
                {'samples': 0, 'sampled_tree_footprint_bytes': None},
                {'samples': 1, 'sampled_tree_footprint_bytes': 110}]
            opener.return_value.open.return_value = response
            result = run_probe('qwen2.5:0.5b', True)
        self.assertIsNone(result['observation']['sampled_tree_footprint_bytes'])
        self.assertIsNone(result['observation']['largest_single_process_peak_bytes'])
        self.assertIsNone(result['observation']['inference_sampled_tree_footprint_bytes'])
        self.assertEqual(result['observation']['inference_runs_without_samples'], 1)
        self.assertIn('incomplete', result['observation']['error'])

    @patch('agentpilot.isolated_memory_probe.sys.platform', 'darwin')
    def test_clear_discards_inflight_result_and_prevents_overlap(self):
        entered, release = threading.Event(), threading.Event()
        def slow_probe(model, consent):
            entered.set(); release.wait(timeout=2)
            return {'observation': {'error': None}, 'model': model}
        probe = MemoryProbe()
        with patch('agentpilot.isolated_memory_probe.run_probe', side_effect=slow_probe):
            try:
                probe.start('qwen2.5:0.5b', True)
                self.assertTrue(entered.wait(timeout=1))
                probe.clear()
                self.assertEqual(probe.snapshot()['status'], 'discarding')
                with self.assertRaises(ValueError): probe.start('qwen2.5:0.5b', True)
                release.set()
                deadline = time.monotonic() + 2
                while probe.snapshot()['status'] == 'discarding' and time.monotonic() < deadline: time.sleep(.01)
                self.assertEqual(probe.snapshot()['status'], 'idle')
                self.assertIsNone(probe.snapshot()['result'])
            finally:
                release.set()


if __name__ == '__main__': unittest.main()
