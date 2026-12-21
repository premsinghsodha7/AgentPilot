import sys
import errno
import io
from contextlib import redirect_stderr
import unittest
import os
import subprocess
import tempfile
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

    def test_launcher_pins_and_installer_sequence_without_downloading(self):
        root = Path(__file__).resolve().parents[1]
        release = '09524365444f38882659dc1790249a0105679426'
        for path in ('docs/script.js', 'docs/workspace.js', 'docs/downloads/AgentPilot.command', 'docs/downloads/AgentPilot-Windows.cmd'):
            self.assertIn(release, (root / path).read_text())
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); bin_dir = tmp / 'bin'; bin_dir.mkdir(); log = tmp / 'calls'; home = tmp / 'agentpilot'
            python = bin_dir / 'python3'
            python.write_text('''#!/bin/bash
if [ "$1" = "-c" ]; then exit 0; fi
if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then
 mkdir -p "$3/bin"
 cat > "$3/bin/python" <<'END'
#!/bin/bash
printf '%s\\n' "$*" >> "$TEST_CALLS"
exit 0
END
 cat > "$3/bin/agentpilot-workbench" <<'END'
#!/bin/bash
printf 'workbench %s\\n' "$*" >> "$TEST_CALLS"
END
 chmod +x "$3/bin/python" "$3/bin/agentpilot-workbench"
fi
''')
            python.chmod(0o755)
            env = os.environ.copy(); env.update(PATH=f'{bin_dir}:/usr/bin:/bin', AGENTPILOT_HOME=str(home), AGENTPILOT_NO_OPEN='1', TEST_CALLS=str(log))
            result = subprocess.run(['/bin/bash', str(root / 'docs/downloads/AgentPilot.command')], env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = log.read_text(); self.assertIn(f'https://github.com/premsinghsodha7/AgentPilot/archive/{release}.zip', calls)
            self.assertIn('playwright install --no-shell chromium', calls)
            self.assertIn('workbench --website --no-open', calls)
            self.assertEqual((home / 'companion-version').read_text().strip(), release)
