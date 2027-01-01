import os
import sys
import unittest
import time
from types import SimpleNamespace
from unittest.mock import patch

from agentpilot.macos_footprint import FootprintObserver, process_footprint, process_peak_footprint


class FootprintTests(unittest.TestCase):
    def test_invalid_pids_are_unavailable(self):
        for pid in (0, -1, True, '1'):
            self.assertIsNone(process_footprint(pid))

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS only')
    def test_current_process_has_peak_and_identity(self):
        state = process_footprint(os.getpid())
        self.assertIsNotNone(state)
        self.assertGreater(state['start'], 0)
        self.assertGreater(state['current_bytes'], 0)
        self.assertGreater(state['peak_bytes'], 0)
        self.assertGreaterEqual(process_peak_footprint(os.getpid()), state['peak_bytes'])

    def test_observer_reports_largest_single_process_not_sum(self):
        def footprint(pid): return {'start': pid * 10, 'current_bytes': {10: 40, 11: 60, 20: 900}[pid], 'peak_bytes': {10: 100, 11: 200, 20: 900}[pid]}
        with patch('agentpilot.macos_footprint.process_footprint', side_effect=footprint), patch('agentpilot.macos_footprint.subprocess.run', return_value=SimpleNamespace(stdout='10 1\n11 10\n20 1\n')):
            observer = FootprintObserver(10, interval=.01); observer.start()
            deadline = time.monotonic() + 2
            while not observer.samples and time.monotonic() < deadline: time.sleep(.01)
            result = observer.stop()
        self.assertGreater(result['samples'], 0)
        self.assertEqual(result['observed_processes'], 2)
        self.assertEqual(result['largest_single_process_peak_bytes'], 200)
        self.assertEqual(result['sampled_tree_footprint_bytes'], 100)

    def test_root_loss_is_not_reported_as_complete(self):
        with patch('agentpilot.macos_footprint.process_footprint', side_effect=[{'start': 1, 'peak_bytes': 100}, None]):
            observer = FootprintObserver(10, interval=.01); observer.start()
            observer.thread.join(timeout=2); result = observer.stop()
        self.assertIn('incomplete', result['error'])
        self.assertIsNone(result['largest_single_process_peak_bytes'])

    def test_incomplete_run_discards_previously_observed_peak(self):
        observer = FootprintObserver(10)
        observer.records[(10, 1)] = 100
        observer.samples = 1
        observer.error = 'Root process exited; observation is incomplete.'
        observer.thread = SimpleNamespace(join=lambda timeout: None, is_alive=lambda: False)
        result = observer.stop()
        self.assertEqual(result['observed_processes'], 1)
        self.assertIn('incomplete', result['error'])
        self.assertIsNone(result['largest_single_process_peak_bytes'])

    def test_stopping_before_first_sample_is_incomplete(self):
        with patch('agentpilot.macos_footprint.process_footprint', return_value={'start': 1, 'peak_bytes': 100}):
            observer = FootprintObserver(10)
            observer.stop_event.set()
            observer.start()
            result = observer.stop()
        self.assertEqual(result['samples'], 0)
        self.assertIn('incomplete', result['error'])

    def test_unresponsive_observer_does_not_report_a_peak(self):
        observer = FootprintObserver(10)
        observer.records[(10, 1)] = 100
        observer.thread = SimpleNamespace(join=lambda timeout: None, is_alive=lambda: True)
        result = observer.stop()
        self.assertIn('incomplete', result['error'])
        self.assertIsNone(result['largest_single_process_peak_bytes'])

    def test_missing_child_invalidates_the_run(self):
        def footprint(pid): return {'start': 1, 'current_bytes': 50, 'peak_bytes': 100} if pid == 10 else None
        with patch('agentpilot.macos_footprint.process_footprint', side_effect=footprint), patch('agentpilot.macos_footprint.subprocess.run', return_value=SimpleNamespace(stdout='10 1\n11 10\n')):
            observer = FootprintObserver(10, interval=.01); observer.start()
            observer.thread.join(timeout=2); result = observer.stop()
        self.assertIn('incomplete', result['error'])
        self.assertIsNone(result['largest_single_process_peak_bytes'])

    def test_missing_root_in_tree_invalidates_the_run(self):
        with patch('agentpilot.macos_footprint.process_footprint', return_value={'start': 1, 'peak_bytes': 100}), patch('agentpilot.macos_footprint.subprocess.run', return_value=SimpleNamespace(stdout='11 1\n')):
            observer = FootprintObserver(10, interval=.01); observer.start()
            observer.thread.join(timeout=2); result = observer.stop()
        self.assertIn('incomplete', result['error'])
        self.assertIsNone(result['largest_single_process_peak_bytes'])

    def test_reused_child_pid_invalidates_the_run(self):
        def footprint(pid):
            if pid == 10: return {'start': 1, 'current_bytes': 50, 'peak_bytes': 100}
            return {'start': 3, 'current_bytes': 60, 'peak_bytes': 200}
        with patch('agentpilot.macos_footprint.process_footprint', side_effect=footprint), patch('agentpilot.macos_footprint.subprocess.run', return_value=SimpleNamespace(stdout='10 1\n11 10\n')):
            observer = FootprintObserver(10, interval=.01)
            observer.pid_starts[11] = 2
            observer.start(); observer.thread.join(timeout=2); result = observer.stop()
        self.assertIn('reused', result['error'])
        self.assertIsNone(result['largest_single_process_peak_bytes'])
        self.assertIsNone(result['sampled_tree_footprint_bytes'])

    def test_missing_current_footprint_invalidates_sample(self):
        with patch('agentpilot.macos_footprint.process_footprint', return_value={'start': 1, 'peak_bytes': 100}), patch('agentpilot.macos_footprint.subprocess.run', return_value=SimpleNamespace(stdout='10 1\n')):
            observer = FootprintObserver(10, interval=.01); observer.start()
            observer.thread.join(timeout=2); result = observer.stop()
        self.assertIn('incomplete', result['error'])
        self.assertIsNone(result['sampled_tree_footprint_bytes'])

    def test_tree_sample_does_not_add_lifetime_peaks(self):
        frame = [0]
        observer = FootprintObserver(10, interval=.001)
        def listing(*args, **kwargs):
            frame[0] += 1
            return SimpleNamespace(stdout='10 1\n11 10\n')
        def footprint(pid):
            if frame[0] >= 2 and pid == 11: observer.stop_event.set()
            current = 90 if (pid == 10 and frame[0] == 1) or (pid == 11 and frame[0] >= 2) else 10
            return {'start': pid, 'current_bytes': current, 'peak_bytes': 100}
        with patch('agentpilot.macos_footprint.process_footprint', side_effect=footprint), patch('agentpilot.macos_footprint.subprocess.run', side_effect=listing):
            observer.start(); observer.thread.join(timeout=2); result = observer.stop()
        self.assertEqual(result['samples'], 2)
        self.assertEqual(result['sampled_tree_footprint_bytes'], 100)
        self.assertEqual(result['largest_single_process_peak_bytes'], 100)

    def test_wait_for_sample_rejects_observer_failure(self):
        with patch('agentpilot.macos_footprint.process_footprint', return_value=None):
            observer = FootprintObserver(10); observer.start()
            self.assertFalse(observer.wait_for_sample(timeout=1))
            self.assertIn('unavailable', observer.stop()['error'])

    def test_counts_only_samples_fully_inside_inference_window(self):
        observer = FootprintObserver(10)
        observer.sample_intervals = [(0.0, 1.1, 900), (1.1, 1.9, 100), (1.9, 2.1, 800)]
        self.assertEqual(observer.summarize_window(1.0, 2.0), {'samples': 1, 'sampled_tree_footprint_bytes': 100})
