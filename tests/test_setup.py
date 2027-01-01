import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agentpilot import setup


class SetupTests(unittest.TestCase):
    @patch('agentpilot.setup.chromium_ready', return_value=False)
    @patch('agentpilot.setup.ollama_ready', return_value=True)
    @patch('agentpilot.setup.shutil.which', return_value='/test/ollama')
    def test_check_is_read_only(self, *_):
        with patch('agentpilot.setup.subprocess.run') as run, patch('agentpilot.setup.subprocess.Popen') as spawn, patch('builtins.input') as prompt:
            self.assertEqual(setup.main(['--check']), 0)
            run.assert_not_called(); spawn.assert_not_called(); prompt.assert_not_called()

    @patch('agentpilot.setup.chromium_ready', return_value=False)
    @patch('agentpilot.setup.ollama_ready', return_value=True)
    @patch('agentpilot.setup.shutil.which', return_value='/test/ollama')
    def test_declining_browser_download_still_starts_chat(self, *_):
        with patch('agentpilot.setup.confirm', return_value=False), patch('agentpilot.setup.subprocess.run', return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(setup.main([]), 0)
            self.assertEqual(run.call_count, 1)
            self.assertIn('agentpilot.workbench', run.call_args.args[0])

    @patch('agentpilot.setup.chromium_ready', side_effect=[False, True])
    @patch('agentpilot.setup.ollama_ready', return_value=True)
    @patch('agentpilot.setup.shutil.which', return_value='/test/ollama')
    def test_browser_download_requires_confirmation(self, *_):
        with patch('agentpilot.setup.confirm', return_value=True), patch('agentpilot.setup.subprocess.run', return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(setup.main([]), 0)
            self.assertEqual(run.call_count, 2)
            self.assertEqual(run.call_args_list[0].args[0][1:], ['-m', 'playwright', 'install', '--no-shell', 'chromium'])

    @patch('agentpilot.setup.chromium_ready', return_value=True)
    @patch('agentpilot.setup.ollama_ready', return_value=False)
    @patch('agentpilot.setup.shutil.which', return_value='/test/ollama')
    def test_ollama_start_requires_confirmation(self, *_):
        with patch('agentpilot.setup.confirm', return_value=False), patch('agentpilot.setup.subprocess.Popen') as spawn, patch('agentpilot.setup.subprocess.run') as run:
            self.assertEqual(setup.main([]), 1)
            spawn.assert_not_called(); run.assert_not_called()

    def test_confirm_defaults_to_no(self):
        with patch('builtins.input', return_value=''): self.assertFalse(setup.confirm('Continue?'))
        with patch('builtins.input', return_value='yes'): self.assertTrue(setup.confirm('Continue?'))

    @patch('agentpilot.setup.chromium_ready', return_value=True)
    @patch('agentpilot.setup.ollama_ready', side_effect=[False, True])
    @patch('agentpilot.setup.shutil.which', return_value='/test/ollama')
    def test_started_service_is_loopback_and_stopped_on_exit(self, *_):
        from unittest.mock import MagicMock
        process = MagicMock(); process.poll.return_value = None
        with patch('agentpilot.setup.confirm', return_value=True), patch('agentpilot.setup.subprocess.Popen', return_value=process) as spawn, patch('agentpilot.setup.subprocess.run', return_value=SimpleNamespace(returncode=0)):
            self.assertEqual(setup.main([]), 0)
        self.assertEqual(spawn.call_args.kwargs['env']['OLLAMA_HOST'], '127.0.0.1:11434')
        process.terminate.assert_called_once(); process.wait.assert_called_once()

    @patch('agentpilot.setup.chromium_ready', return_value=True)
    @patch('agentpilot.setup.ollama_ready', return_value=True)
    def test_desktop_mode_is_explicit(self, *_):
        with patch('agentpilot.setup.subprocess.run', return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(setup.main(['--desktop', '--no-open', '--port', '0']), 0)
        command = run.call_args.args[0]
        self.assertIn('--desktop', command); self.assertIn('--no-open', command); self.assertEqual(command[-2:], ['--port', '0'])

    @patch('agentpilot.setup.chromium_ready', return_value=True)
    @patch('agentpilot.setup.ollama_ready', return_value=True)
    @patch('agentpilot.setup.shutil.which', return_value='/test/ollama')
    def test_isolated_port_and_no_open_are_forwarded(self, *_):
        with patch('agentpilot.setup.subprocess.run', return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(setup.main(['--no-open', '--port', '0']), 0)
            self.assertEqual(run.call_args.args[0][1:], ['-m', 'agentpilot.workbench', '--website', '--no-open', '--port', '0'])
        with self.assertRaises(SystemExit): setup.main(['--port', '65536'])
