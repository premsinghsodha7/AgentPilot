import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentpilot.isolated_ollama import IsolatedOllama


class IsolationTests(unittest.TestCase):
    def test_rejects_paths_and_remote_names(self):
        for name in ('../secret:latest', 'example.com/model:latest', 'model', 'model:../../x', ''):
            with self.assertRaises(ValueError): IsolatedOllama(name)

    def test_missing_manifest_never_starts_or_downloads(self):
        with tempfile.TemporaryDirectory() as root, patch('agentpilot.isolated_ollama.shutil.which', return_value='/test/ollama'), patch('agentpilot.isolated_ollama.subprocess.Popen') as popen:
            with self.assertRaises(ValueError):
                with IsolatedOllama('example:latest', model_store=Path(root)): pass
            popen.assert_not_called()

    def test_missing_executable_fails_cleanly(self):
        with patch('agentpilot.isolated_ollama.shutil.which', return_value=None):
            with self.assertRaises(RuntimeError):
                with IsolatedOllama('example:latest'): pass
