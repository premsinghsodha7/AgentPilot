const setup = {
  mac: `python3 -m venv ~/.agentpilot/companion-venv\n~/.agentpilot/companion-venv/bin/python -m pip install --upgrade --force-reinstall --no-cache-dir https://github.com/premsinghsodha7/AgentPilot/archive/refs/heads/main.zip\n~/.agentpilot/companion-venv/bin/python -m playwright install --no-shell chromium\n~/.agentpilot/companion-venv/bin/agentpilot-workbench --website`,
  linux: `python3 -m venv ~/.agentpilot/companion-venv\n~/.agentpilot/companion-venv/bin/python -m pip install --upgrade --force-reinstall --no-cache-dir https://github.com/premsinghsodha7/AgentPilot/archive/refs/heads/main.zip\n~/.agentpilot/companion-venv/bin/python -m playwright install --no-shell chromium\n~/.agentpilot/companion-venv/bin/agentpilot-workbench --website`,
  windows: `py -3 -m venv "$env:LOCALAPPDATA\\AgentPilot\\companion-venv"\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m pip install --upgrade --force-reinstall --no-cache-dir https://github.com/premsinghsodha7/AgentPilot/archive/refs/heads/main.zip\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m playwright install --no-shell chromium\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\agentpilot-workbench.exe" --website`
};
const platforms = {
  mac: ['downloads/AgentPilot-macOS.zip', 'Download macOS launcher', 'Unzip the download, then open AgentPilot.command.'],
  windows: ['downloads/AgentPilot-Windows.cmd', 'Download Windows launcher', 'Open the downloaded command file.'],
  linux: ['downloads/AgentPilot.command', 'Download Linux launcher', 'Run the downloaded script with bash in a terminal.']
};
const $ = id => document.getElementById(id);
function platform(name) {
  $('setupCommands').textContent = setup[name]; $('platformHelp').textContent = platforms[name][2];
  $('downloadLauncher').href = platforms[name][0]; $('downloadLauncher').textContent = platforms[name][1];
  for (const id of ['mac','windows','linux']) { $(id).classList.toggle('selected', id === name); $(id).setAttribute('aria-pressed', String(id === name)); }
}
for (const id of ['mac','windows','linux']) $(id).addEventListener('click', () => platform(id));
platform(/Windows/i.test(navigator.userAgent) ? 'windows' : /Linux/i.test(navigator.userAgent) && !/Android/i.test(navigator.userAgent) ? 'linux' : 'mac');
$('copySetup').addEventListener('click', async () => { try { await navigator.clipboard.writeText($('setupCommands').textContent); $('copySetup').textContent = 'Copied'; setTimeout(() => $('copySetup').textContent = 'Copy setup commands', 2000); } catch (_) { $('copySetup').textContent = 'Select and copy the commands'; } });
let expectedOrigin = '', timer = null;
function stopLooking() { if (timer !== null) clearInterval(timer); timer = null; }
function findCompanion() {
  const port = Number($('port').value);
  if (!Number.isInteger(port) || port < 1024 || port > 65535) { $('connectionStatus').textContent = 'Enter a port from 1024 to 65535.'; return; }
  stopLooking(); expectedOrigin = `http://127.0.0.1:${port}`;
  $('connectionStatus').textContent = 'Looking for the companion. Start it and allow local-network access if asked.';
  const probe = () => { $('companion').src = expectedOrigin + '/'; };
  probe(); timer = setInterval(probe, 5000);
}
$('connect').addEventListener('click', findCompanion);
window.addEventListener('message', event => {
  if (event.origin !== expectedOrigin || event.source !== $('companion').contentWindow || !event.data || event.data.type !== 'agentpilot:ready') return;
  stopLooking(); $('welcome').hidden = true; $('workspaceShell').hidden = false;
  $('connectionStatus').textContent = 'Companion found. Enter its private code inside the local frame.';
});
$('showSetup').addEventListener('click', () => { stopLooking(); $('welcome').hidden = false; $('workspaceShell').hidden = true; $('connectionStatus').textContent = 'Connection help is open. Select Find companion to reconnect.'; });
findCompanion();
