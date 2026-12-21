// Set to the full published commit containing agentpilot-setup before release.
const GUIDED_RELEASE_SHA = 'f739d5e5399ad04480d3e503b45323ba0a9623d5';
const GUIDED_RELEASE_VERIFIED = true; // Public pinned archive tested with pipx on macOS arm64.
const setup = {
  mac: `brew install pipx ollama\npipx install https://github.com/premsinghsodha7/AgentPilot/archive/${GUIDED_RELEASE_SHA || 'RELEASE_COMMIT'}.zip\n~/.local/bin/agentpilot-setup`,
  linux: `python3 -m venv ~/.agentpilot/companion-venv\n~/.agentpilot/companion-venv/bin/python -m pip install --upgrade --force-reinstall https://github.com/premsinghsodha7/AgentPilot/archive/f739d5e5399ad04480d3e503b45323ba0a9623d5.zip\n~/.agentpilot/companion-venv/bin/python -m playwright install --no-shell chromium\n~/.agentpilot/companion-venv/bin/agentpilot-workbench --website`,
  windows: `py -3 -m venv "$env:LOCALAPPDATA\\AgentPilot\\companion-venv"\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m pip install --upgrade --force-reinstall https://github.com/premsinghsodha7/AgentPilot/archive/f739d5e5399ad04480d3e503b45323ba0a9623d5.zip\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m playwright install --no-shell chromium\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\agentpilot-workbench.exe" --website`
};
const platforms = {
  mac: ['downloads/AgentPilot-macOS.zip', 'Download macOS launcher', 'Unzip the download, then open AgentPilot.command.'],
  windows: ['downloads/AgentPilot-Windows.cmd', 'Download Windows launcher', 'Open the downloaded command file. This pinned release has not yet been tested on Windows.'],
  linux: ['downloads/AgentPilot.command', 'Download Linux launcher', 'Run the downloaded script with bash in a terminal. This pinned release has not yet been tested on Linux.']
};
const $ = id => document.getElementById(id);
function platform(name) {
  $('launcherFeedback').hidden = true; $('launcherFallback').hidden = true;
  const guided = name === 'mac';
  $('setupCommands').textContent = setup[name]; $('platformHelp').textContent = guided ? (GUIDED_RELEASE_VERIFIED ? 'In Terminal, run these commands one at a time.' : 'Preview only: the pinned installation has not been verified yet.') : platforms[name][2];
  $('guidedSetup').hidden = !guided; $('legacyLauncher').hidden = guided; $('copySetup').disabled = guided && !GUIDED_RELEASE_VERIFIED;
  $('manualSetup').open = guided;
  $('downloadLauncher').href = platforms[name][0]; $('downloadLauncher').textContent = platforms[name][1];
  for (const id of ['mac','windows','linux']) { $(id).classList.toggle('selected', id === name); $(id).setAttribute('aria-pressed', String(id === name)); }
}
for (const id of ['mac','windows','linux']) $(id).addEventListener('click', () => platform(id));
platform(/Windows/i.test(navigator.userAgent) ? 'windows' : /Linux/i.test(navigator.userAgent) && !/Android/i.test(navigator.userAgent) ? 'linux' : 'mac');
let launcherBusy = false;
$('downloadLauncher').addEventListener('click', async event => {
  event.preventDefault();
  if (launcherBusy) return;
  launcherBusy = true;
  const original = $('downloadLauncher').textContent, url = $('downloadLauncher').href;
  const filename = new URL(url).pathname.split('/').pop();
  const feedback = $('launcherFeedback'), progress = $('launcherProgress'), status = $('launcherStatus');
  feedback.hidden = false; $('launcherFallback').hidden = true; $('launcherFallback').href = url;
  progress.hidden = false; progress.removeAttribute('value');
  status.textContent = 'Preparing your download…'; $('downloadLauncher').textContent = 'Preparing…';
  $('downloadLauncher').setAttribute('aria-disabled', 'true');
  for (const id of ['mac', 'windows', 'linux']) $(id).disabled = true;
  try {
    const response = await fetch(url, {cache: 'no-store'});
    if (!response.ok) throw new Error(`Download returned ${response.status}`);
    const length = Number(response.headers.get('content-length'));
    if (length > 2_000_000) throw new Error('Unexpected launcher file size');
    const chunks = []; let loaded = 0;
    if (response.body) {
      const reader = response.body.getReader();
      while (true) {
        const {done, value} = await reader.read(); if (done) break;
        loaded += value.byteLength;
        if (loaded > 2_000_000) { await reader.cancel(); throw new Error('Unexpected launcher file size'); }
        chunks.push(value);
        if (Number.isFinite(length) && length > 0) { progress.max = length; progress.value = loaded; }
        status.textContent = `Preparing launcher: ${(loaded / 1024).toFixed(1)} KB received${length > 0 ? ` of ${(length / 1024).toFixed(1)} KB` : ''}.`;
      }
    } else {
      const value = await response.arrayBuffer(); if (value.byteLength > 2_000_000) throw new Error('Unexpected launcher file size'); chunks.push(value);
    }
    const blobUrl = URL.createObjectURL(new Blob(chunks, {type: response.headers.get('content-type') || 'application/octet-stream'}));
    status.textContent = 'Launcher ready. If your browser asks where to save, choose a location and select Save. Then open the file.';
    progress.hidden = true; $('launcherFallback').hidden = false;
    const link = document.createElement('a'); link.href = blobUrl; link.download = filename; document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
  } catch (error) {
    progress.hidden = true; status.textContent = `Could not prepare the launcher: ${error.message}. Try the direct download link.`; $('launcherFallback').hidden = false;
  } finally {
    launcherBusy = false; $('downloadLauncher').textContent = original; $('downloadLauncher').removeAttribute('aria-disabled');
    for (const id of ['mac', 'windows', 'linux']) $(id).disabled = false;
  }
});
$('copySetup').addEventListener('click', async () => { try { await navigator.clipboard.writeText($('setupCommands').textContent); $('copySetup').textContent = 'Copied'; setTimeout(() => $('copySetup').textContent = 'Copy setup commands', 2000); } catch (_) { $('copySetup').textContent = 'Select and copy the commands'; } });
const requestedPort = new URLSearchParams(location.search).get('port');
if (requestedPort && /^[0-9]{1,5}$/.test(requestedPort) && Number(requestedPort) >= 1 && Number(requestedPort) <= 65535) $('port').value = requestedPort;
let expectedOrigin = '', timer = null, timeout = null;
function stopLooking() { if (timer !== null) clearInterval(timer); if (timeout !== null) clearTimeout(timeout); timer = null; timeout = null; }
function findCompanion() {
  const port = Number($('port').value);
  if (!Number.isInteger(port) || port < 1 || port > 65535) { stopLooking(); $('openLocalCompanion').hidden = true; $('connectionStatus').textContent = 'Enter a port from 1 to 65535.'; return; }
  stopLooking(); expectedOrigin = `http://127.0.0.1:${port}`;
  $('openLocalCompanion').href = expectedOrigin + '/'; $('openLocalCompanion').hidden = false;
  $('connectionStatus').textContent = 'Looking for the companion. Start it and allow local-network access if asked.';
  $('welcome').hidden = true; $('workspaceShell').hidden = false; document.body.classList.add('workspace-open');
  $('frameStatus').textContent = 'Connecting to the local companion. Use Connection help to cancel.';
  const probe = () => { $('companion').src = expectedOrigin + '/'; };
  probe(); timer = setInterval(probe, 5000);
  timeout = setTimeout(() => { stopLooking(); expectedOrigin = ''; $('welcome').hidden = false; $('workspaceShell').hidden = true; document.body.classList.remove('workspace-open'); $('connectionStatus').textContent = 'The embedded companion did not respond. Check its port and browser local-network permission, or open it directly below and enter the code there.'; }, 15000);
}
$('port').addEventListener('input', () => { stopLooking(); expectedOrigin = ''; $('openLocalCompanion').hidden = true; $('connectionStatus').textContent = 'Port changed. Select Find companion to try again.'; });
$('connect').addEventListener('click', findCompanion);
window.addEventListener('message', event => {
  if (event.origin !== expectedOrigin || event.source !== $('companion').contentWindow || !event.data || event.data.type !== 'agentpilot:ready') return;
  stopLooking(); $('welcome').hidden = true; $('workspaceShell').hidden = false; document.body.classList.add('workspace-open');
  $('frameStatus').textContent = 'Local companion';
  $('connectionStatus').textContent = 'Companion found. Enter its private code inside the local frame.';
});
$('showSetup').addEventListener('click', () => { stopLooking(); expectedOrigin = ''; $('welcome').hidden = false; $('workspaceShell').hidden = true; document.body.classList.remove('workspace-open'); $('connectionStatus').textContent = 'Connection help is open. Select Find companion to reconnect.'; });
$('connectionStatus').textContent = 'Start the companion, then select Find companion. Your browser may ask to access apps on this device.';
