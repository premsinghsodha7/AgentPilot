const setup = {
  mac: `git clone https://github.com/premsinghsodha7/AgentPilot.git\ncd AgentPilot\npython3 -m venv .venv\nsource .venv/bin/activate\npip install -e .\npython -m playwright install chromium`,
  windows: `git clone https://github.com/premsinghsodha7/AgentPilot.git\ncd AgentPilot\npy -m venv .venv\n.\\.venv\\Scripts\\Activate.ps1\npip install -e .\npython -m playwright install chromium`
};
const $ = id => document.getElementById(id);
function platform(name) { $('setupCommands').textContent = setup[name]; for (const id of ['mac','windows']) { $(id).classList.toggle('selected',id === name); $(id).setAttribute('aria-pressed',String(id === name)); } }
$('mac').addEventListener('click',()=>platform('mac')); $('windows').addEventListener('click',()=>platform('windows')); platform('mac');
async function copy(id, button) { try { await navigator.clipboard.writeText($(id).textContent); button.textContent='Copied'; setTimeout(()=>button.textContent=id==='setupCommands'?'Copy setup commands':'Copy start command',2000); } catch (_) { button.textContent='Select and copy the command'; } }
$('copySetup').addEventListener('click',()=>copy('setupCommands',$('copySetup'))); $('copyStart').addEventListener('click',()=>copy('startCommand',$('copyStart')));
let expectedOrigin = '';
$('connect').addEventListener('click',()=>{
  const port=Number($('port').value); if(!Number.isInteger(port)||port<1024||port>65535){$('connectionStatus').textContent='Enter a port from 1024 to 65535.'; return;}
  expectedOrigin=`http://127.0.0.1:${port}`; $('connectionStatus').textContent='Connecting… Allow loopback access if your browser asks.';
  $('companion').src=expectedOrigin+'/'; $('workspaceShell').hidden=false;
  setTimeout(()=>{ if(!$('welcome').hidden) $('connectionStatus').textContent='Still connecting? Start the companion, check the port, and allow loopback access in your browser.'; },8000);
});
window.addEventListener('message',event=>{if(event.origin!==expectedOrigin||event.source!==$('companion').contentWindow||!event.data||event.data.type!=='agentpilot:ready')return; $('welcome').hidden=true; $('workspaceShell').hidden=false; $('connectionStatus').textContent='Companion ready. Enter its private code inside the local frame.';});
$('showSetup').addEventListener('click',()=>{ $('welcome').hidden=false; $('workspaceShell').hidden=true; $('connectionStatus').textContent='Connection help is open. Select Connect workspace to return.'; });
