import os
import sys
import unittest

from agentpilot.macos_footprint import process_footprint, process_peak_footprint


class FootprintTests(unittest.TestCase):
    def test_invalid_pids_are_unavailable(self):
        for pid in (0, -1, True, '1'):
            self.assertIsNone(process_footprint(pid))

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS only')
    def test_current_process_has_peak_and_identity(self):
        state = process_footprint(os.getpid())
        self.assertIsNotNone(state)
        self.assertGreater(state['start'], 0)
        self.assertGreater(state['peak_bytes'], 0)
        self.assertGreaterEqual(process_peak_footprint(os.getpid()), state['peak_bytes'])
