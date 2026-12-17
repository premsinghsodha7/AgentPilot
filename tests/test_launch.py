import sys
import errno
import io
from contextlib import redirect_stderr
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path
from zipfile import ZipFile

from agentpilot import workbench


class LaunchTests(unittest.TestCase):
    def test_website_mode_opens_public_workspace_without_token(self):
        server = MagicMock()
        server.server_port = 8765
        server.token = 'private-token'
        with patch.object(sys, 'argv', ['agentpilot-workbench', '--website']), \
             patch.object(workbench, 'WorkbenchServer', return_value=server), \
             patch.object(workbench.webbrowser, 'open') as browser, \
             patch('builtins.print'):
            workbench.main()
        browser.assert_called_once_with('https://agentpilot-prem.premsinghsodha7.chatgpt.site/workspace.html')
        self.assertNotIn(server.token, browser.call_args.args[0])

    def test_website_port_collision_uses_free_port_without_exposing_token(self):
        server = MagicMock()
        server.server_port = 43210
        server.token = 'private-token'
        with patch.object(sys, 'argv', ['agentpilot-workbench', '--website']), \
             patch.object(workbench, 'WorkbenchServer', side_effect=[OSError(errno.EADDRINUSE, 'busy'), server]) as factory, \
             patch.object(workbench.webbrowser, 'open') as browser, \
             patch('builtins.print'):
            workbench.main()
        self.assertEqual([call.args[0] for call in factory.call_args_list], [('127.0.0.1', 8765), ('127.0.0.1', 0)])
        browser.assert_called_once_with('https://agentpilot-prem.premsinghsodha7.chatgpt.site/workspace.html?port=43210')
        self.assertNotIn(server.token, browser.call_args.args[0])

    def test_explicit_occupied_port_gives_actionable_error(self):
        stderr = io.StringIO()
        with patch.object(sys, 'argv', ['agentpilot-workbench', '--website', '--port', '8765']), \
             patch.object(workbench, 'WorkbenchServer', side_effect=OSError(errno.EADDRINUSE, 'busy')), \
             redirect_stderr(stderr), self.assertRaises(SystemExit) as result:
            workbench.main()
        self.assertEqual(result.exception.code, 2)
        self.assertIn('Port 8765 is already in use', stderr.getvalue())
        self.assertNotIn('Traceback', stderr.getvalue())

    def test_macos_archive_contains_executable_launcher_source(self):
        root = Path(__file__).resolve().parents[1] / 'docs' / 'downloads'
        with ZipFile(root / 'AgentPilot-macOS.zip') as archive:
            info = archive.getinfo('AgentPilot.command')
            self.assertEqual(archive.read(info), (root / 'AgentPilot.command').read_bytes())
            self.assertTrue((info.external_attr >> 16) & 0o111)
