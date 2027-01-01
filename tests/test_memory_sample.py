import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agentpilot.memory_sample import ollama_rss_bytes


class MemorySampleTests(unittest.TestCase):
    @patch('agentpilot.memory_sample.sys.platform', 'darwin')
    @patch('agentpilot.memory_sample.subprocess.run')
    def test_includes_ollama_descendants_once_and_ignores_unrelated(self, run):
        run.return_value = SimpleNamespace(stdout='10 1 100 /opt/bin/ollama\n11 10 200 /opt/bin/runner\n12 11 300 helper\n20 1 900 other\n')
        self.assertEqual(ollama_rss_bytes(), 600 * 1024)

    @patch('agentpilot.memory_sample.sys.platform', 'darwin')
    @patch('agentpilot.memory_sample.subprocess.run')
    def test_missing_process_and_failed_ps_are_unavailable(self, run):
        run.return_value = SimpleNamespace(stdout='20 1 900 other\n')
        self.assertIsNone(ollama_rss_bytes())

    @patch('agentpilot.memory_sample.sys.platform', 'darwin')
    @patch('agentpilot.memory_sample.subprocess.run')
    def test_explicit_root_excludes_other_ollama_instances(self, run):
        run.return_value = SimpleNamespace(stdout='10 1 100 ollama\n11 10 200 runner\n20 1 900 ollama\n21 20 800 runner\n')
        self.assertEqual(ollama_rss_bytes(10), 300 * 1024)
        self.assertIsNone(ollama_rss_bytes(99))
        self.assertIsNone(ollama_rss_bytes(True))
        run.side_effect = OSError('unavailable')
        self.assertIsNone(ollama_rss_bytes())
