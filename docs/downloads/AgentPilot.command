#!/bin/bash
# AgentPilot launcher: review at https://github.com/premsinghsodha7/AgentPilot
set -e
release='4ddf1667000395fb02bd0151f3d9e27ed50094cc'
root="${AGENTPILOT_HOME:-$HOME/.agentpilot}"
venv="$root/companion-venv"
marker="$root/companion-version"
printf '\nAgentPilot companion\n\n'
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(sys.version_info < (3,10))'; then
  printf 'Python 3.10+ is needed. Install it from https://www.python.org/downloads/ and open this launcher again.\n'
  exit 1
fi
mkdir -p "$root"
if [ ! -f "$marker" ] || [ "$(cat "$marker")" != "$release" ] || [ ! -x "$venv/bin/agentpilot-workbench" ] || ! "$venv/bin/python" -c 'import agentpilot, playwright' 2>/dev/null; then
  printf 'First-time setup: preparing the companion environment...\n'
  python3 -m venv "$venv"
  printf '\nInstalling AgentPilot and its Python dependencies. This can take a few minutes...\n'
  "$venv/bin/python" -m pip install --upgrade --force-reinstall "https://github.com/premsinghsodha7/AgentPilot/archive/$release.zip"
  printf '\nInstalling the browser used for supervised tasks...\n'
  "$venv/bin/python" -m playwright install --no-shell chromium
  printf '%s\n' "$release" > "$marker"
else
  printf 'Companion is installed. Starting without reinstalling dependencies.\n'
fi
printf '\nStarting AgentPilot. Keep this window open. Paste the private code after # into the companion frame on the website.\nStart Ollama separately if it is not running.\n'
args=(--website)
if [ -n "${AGENTPILOT_PORT:-}" ]; then args+=(--port "$AGENTPILOT_PORT"); fi
if [ "${AGENTPILOT_NO_OPEN:-0}" = 1 ]; then args+=(--no-open); fi
"$venv/bin/agentpilot-workbench" "${args[@]}"
