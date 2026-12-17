#!/bin/bash
# AgentPilot launcher: review at https://github.com/premsinghsodha7/AgentPilot
set -e
printf '\nAgentPilot companion setup\n\nThis installs AgentPilot, Playwright and Chromium into your user account.\nPython 3.10+ and Ollama are required. Network access and disk space are needed.\nEach run fetches and reinstalls the current public AgentPilot main branch and Python packages.\n\nPress Return to continue, or close this window to cancel. '
read -r answer
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(sys.version_info < (3,10))'; then
  printf '\nInstall Python 3.10 or newer from https://www.python.org/downloads/ and run this again.\n'
  read -r -p 'Press Return to close. ' answer
  exit 1
fi
venv="$HOME/.agentpilot/companion-venv"
python3 -m venv "$venv"
"$venv/bin/python" -m pip install --upgrade --force-reinstall --no-cache-dir 'https://github.com/premsinghsodha7/AgentPilot/archive/refs/heads/main.zip'
"$venv/bin/python" -m playwright install --no-shell chromium
printf '\nStarting AgentPilot. Keep this window open. Copy the private code after # into the companion frame on the website.\n'
"$venv/bin/agentpilot-workbench" --website
