import sys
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

    def test_macos_archive_contains_executable_launcher_source(self):
        root = Path(__file__).resolve().parents[1] / 'docs' / 'downloads'
        with ZipFile(root / 'AgentPilot-macOS.zip') as archive:
            info = archive.getinfo('AgentPilot.command')
            self.assertEqual(archive.read(info), (root / 'AgentPilot.command').read_bytes())
            self.assertTrue((info.external_attr >> 16) & 0o111)
