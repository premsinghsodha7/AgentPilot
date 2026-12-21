import json
import unittest
from unittest.mock import MagicMock, patch

from agentpilot.isolated_memory_probe import run_probe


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
        response.__enter__.return_value.read.return_value = json.dumps({'model': 'qwen2.5:0.5b', 'done': True, 'message': {'content': 'READY'}}).encode()
        with patch('agentpilot.isolated_memory_probe.IsolatedOllama') as isolated, patch('agentpilot.isolated_memory_probe.FootprintObserver') as observer, patch('agentpilot.isolated_memory_probe.urllib.request.build_opener') as opener:
            instance = isolated.return_value.__enter__.return_value
            instance.process.pid = 99; instance.url = 'http://127.0.0.1:1234'
            observer.return_value.wait_for_sample.return_value = True
            observer.return_value.stop.return_value = {'samples': 2, 'sampled_tree_footprint_bytes': 123, 'error': None}
            observer.return_value.summarize_window.return_value = {'samples': 1, 'sampled_tree_footprint_bytes': 110}
            opener.return_value.open.return_value = response
            result = run_probe('qwen2.5:0.5b', True)
        self.assertIsNone(result['peak_ram_bytes'])
        self.assertEqual(result['observation']['sampled_tree_footprint_bytes'], 123)
        self.assertEqual(result['observation']['inference_sampled_tree_footprint_bytes'], 110)
        self.assertEqual(result['reply'], 'READY')
        self.assertTrue(result['matched_expected'])
        self.assertIn('not a guaranteed', result['method'])

    @patch('agentpilot.isolated_memory_probe.sys.platform', 'darwin')
    def test_no_inference_sample_suppresses_measurements(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({'model': 'qwen2.5:0.5b', 'done': True, 'message': {'content': 'READY'}}).encode()
        with patch('agentpilot.isolated_memory_probe.IsolatedOllama') as isolated, patch('agentpilot.isolated_memory_probe.FootprintObserver') as observer, patch('agentpilot.isolated_memory_probe.urllib.request.build_opener') as opener:
            instance = isolated.return_value.__enter__.return_value
            instance.process.pid = 99; instance.url = 'http://127.0.0.1:1234'
            observer.return_value.wait_for_sample.return_value = True
            observer.return_value.stop.return_value = {'samples': 1, 'sampled_tree_footprint_bytes': 123, 'largest_single_process_peak_bytes': 100, 'error': None}
            observer.return_value.summarize_window.return_value = {'samples': 0, 'sampled_tree_footprint_bytes': None}
            opener.return_value.open.return_value = response
            result = run_probe('qwen2.5:0.5b', True)
        self.assertIsNone(result['observation']['sampled_tree_footprint_bytes'])
        self.assertIsNone(result['observation']['largest_single_process_peak_bytes'])
        self.assertIn('during inference', result['observation']['error'])


if __name__ == '__main__': unittest.main()
