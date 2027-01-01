// Set to the full published commit containing agentpilot-setup before release.
const GUIDED_RELEASE_SHA = '802cac129ab6e22b77dab3fea53a585602735b1b';
const GUIDED_RELEASE_VERIFIED = true; // Exact public archive tested with pipx on a configured macOS arm64 system.
const setup = {
  mac: `brew install pipx ollama\npipx install https://github.com/premsinghsodha7/AgentPilot/archive/${GUIDED_RELEASE_SHA || 'RELEASE_COMMIT'}.zip\n~/.local/bin/agentpilot-setup`,
  linux: `python3 -m venv ~/.agentpilot/companion-venv\n~/.agentpilot/companion-venv/bin/python -m pip install --upgrade --force-reinstall https://github.com/premsinghsodha7/AgentPilot/archive/802cac129ab6e22b77dab3fea53a585602735b1b.zip\n~/.agentpilot/companion-venv/bin/python -m playwright install --no-shell chromium\n~/.agentpilot/companion-venv/bin/agentpilot-workbench --website`,
  windows: `py -3 -m venv "$env:LOCALAPPDATA\\AgentPilot\\companion-venv"\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m pip install --upgrade --force-reinstall https://github.com/premsinghsodha7/AgentPilot/archive/802cac129ab6e22b77dab3fea53a585602735b1b.zip\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m playwright install --no-shell chromium\n& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\agentpilot-workbench.exe" --website`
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
const validPort = value => typeof value === 'string' && /^[0-9]{1,5}$/.test(value) && Number(value) >= 1 && Number(value) <= 65535;
const savedPortKey = 'agentpilot.lastConnectedPort';
let savedPort = null;
try { savedPort = window.localStorage.getItem(savedPortKey); } catch (_) { /* Browser storage is optional. */ }
if (validPort(requestedPort)) $('port').value = requestedPort;
else if (validPort(savedPort)) $('port').value = savedPort;
let expectedOrigin = '', timeout = null, probeController = null, attempt = 0, frameLoading = false;
function stopLooking() {
  attempt++;
  frameLoading = false;
  if (timeout !== null) clearTimeout(timeout);
  if (probeController) probeController.abort();
  timeout = null; probeController = null;
}
async function findCompanion() {
  const port = Number($('port').value);
  if (!Number.isInteger(port) || port < 1 || port > 65535) { stopLooking(); expectedOrigin = ''; $('connectionStatus').textContent = 'Enter a port from 1 to 65535.'; return; }
  stopLooking(); expectedOrigin = `http://127.0.0.1:${port}`;
  const current = attempt, controller = new AbortController(); probeController = controller;
  $('companion').src = 'about:blank';
  $('connectionStatus').textContent = 'Requesting access to the companion. Allow access to apps on this device if your browser asks.';
  timeout = setTimeout(() => {
    if (current !== attempt) return;
    stopLooking(); expectedOrigin = ''; $('companion').src = 'about:blank'; $('welcome').hidden = false; $('workspaceShell').hidden = true;
    document.body.classList.remove('workspace-open');
    $('connectionStatus').textContent = 'Connection timed out. Check that the companion is running on this port and that browser access to apps on this device is allowed, then retry.';
  }, 30000);
  try {
    // The opaque response is not evidence of a companion. It only initiates the
    // browser permission request; the origin-checked frame handshake proves readiness.
    await fetch(expectedOrigin + '/', {method: 'GET', mode: 'no-cors', credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer', targetAddressSpace: 'loopback', signal: controller.signal});
    if (current !== attempt) return;
    probeController = null;
    $('welcome').hidden = true; $('workspaceShell').hidden = false; document.body.classList.add('workspace-open');
    $('frameStatus').textContent = 'Connecting to the local companion. Use Connection help to cancel.';
    frameLoading = true; $('companion').src = expectedOrigin + '/';
  } catch (_) {
    if (current !== attempt) return;
    stopLooking(); expectedOrigin = '';
    $('connectionStatus').textContent = 'Could not reach the companion. Check its port and allow access to apps on this device in your browser, then retry.';
    const failedAttempt = attempt;
    try {
      if (!navigator.permissions?.query) return;
      const permission = await navigator.permissions.query({name: 'loopback-network'});
      if (failedAttempt !== attempt) return;
      if (permission.state === 'denied') $('connectionStatus').textContent = 'Your browser reports that access to apps on this device is blocked. Allow loopback or local network access for this site in your browser site settings, then retry.';
      else if (permission.state === 'granted') $('connectionStatus').textContent = 'Browser loopback permission is allowed, but the connection failed. Check that the companion is running on this port and check browser or device network policies, then retry.';
    } catch (_) { /* This browser may not expose the granular permission state. */ }
  }
}
$('port').addEventListener('input', () => { stopLooking(); expectedOrigin = ''; $('connectionStatus').textContent = 'Port changed. Select Find companion to try again.'; });
$('connect').addEventListener('click', findCompanion);
window.addEventListener('message', event => {
  if (!frameLoading || event.origin !== expectedOrigin || event.source !== $('companion').contentWindow || !event.data || event.data.type !== 'agentpilot:ready') return;
  // Remember only the port, never a pairing code, and only after the origin-checked ready message.
  try { window.localStorage.setItem(savedPortKey, new URL(expectedOrigin).port); } catch (_) { /* Browser storage is optional. */ }
  stopLooking(); $('welcome').hidden = true; $('workspaceShell').hidden = false; document.body.classList.add('workspace-open');
  $('frameStatus').textContent = 'Local companion';
  $('connectionStatus').textContent = 'Companion found. Enter its private code inside the local frame.';
});
$('showSetup').addEventListener('click', () => { stopLooking(); expectedOrigin = ''; $('companion').src = 'about:blank'; $('welcome').hidden = false; $('workspaceShell').hidden = true; document.body.classList.remove('workspace-open'); $('connectionStatus').textContent = 'Connection help is open. Select Find companion to reconnect.'; });
$('connectionStatus').textContent = 'Start the companion, then select Find companion. Your browser may ask to access apps on this device.';
