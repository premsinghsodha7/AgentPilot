const commands={unix:`python3 -m venv ~/.agentpilot/companion-venv
~/.agentpilot/companion-venv/bin/python -m pip install --upgrade --force-reinstall https://github.com/premsinghsodha7/AgentPilot/archive/b9f3ee5f3f489630ada9505bd06b210c59eee1de.zip
~/.agentpilot/companion-venv/bin/python -m playwright install --no-shell chromium
~/.agentpilot/companion-venv/bin/agentpilot-workbench --website`,windows:`py -3 -m venv "$env:LOCALAPPDATA\\AgentPilot\\companion-venv"
& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m pip install --upgrade --force-reinstall https://github.com/premsinghsodha7/AgentPilot/archive/b9f3ee5f3f489630ada9505bd06b210c59eee1de.zip
& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\python.exe" -m playwright install --no-shell chromium
& "$env:LOCALAPPDATA\\AgentPilot\\companion-venv\\Scripts\\agentpilot-workbench.exe" --website`};
const output=document.getElementById('commands'),choice=document.getElementById('platform'),copy=document.getElementById('copy');function update(){output.textContent=commands[choice.value]}choice.addEventListener('change',update);copy.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(output.textContent);copy.textContent='Copied';setTimeout(()=>copy.textContent='Copy commands',2000)}catch{copy.textContent='Select and copy the commands'}});update();
const layers={observe:['A fresh view, each step','A screenshot of the dedicated Chromium window is sent to the local model for the next proposal.'],reason:['A proposal you can inspect','The model suggests one action. AgentPilot validates the action type, coordinates, and navigation destination.'],approve:['A decision that stays yours','Review the current view and exact proposal. Request a revision, approve the action, or stop at any point.'],act:['A bounded action loop','The approved action runs in a temporary browser profile, then the agent observes again. Sessions have a configurable proposal limit.']};
document.querySelectorAll('[data-layer]').forEach(button=>button.addEventListener('click',()=>{const key=button.dataset.layer;document.querySelectorAll('[data-layer]').forEach(b=>{const active=b===button;b.classList.toggle('selected',active);b.setAttribute('aria-pressed',String(active))});document.querySelectorAll('[data-node]').forEach(n=>n.classList.toggle('active',n.dataset.node===key));document.getElementById('arch-title').textContent=layers[key][0];document.getElementById('arch-text').textContent=layers[key][1]}));
const scene=document.querySelector('.visual');if(scene&&matchMedia('(hover: hover) and (prefers-reduced-motion: no-preference)').matches){scene.addEventListener('pointermove',event=>{const rect=scene.getBoundingClientRect();const x=(event.clientX-rect.left)/rect.width-.5,y=(event.clientY-rect.top)/rect.height-.5;scene.style.setProperty('--tilt-x',`${(-y*7).toFixed(2)}deg`);scene.style.setProperty('--tilt-y',`${(x*9).toFixed(2)}deg`)});scene.addEventListener('pointerleave',()=>{scene.style.setProperty('--tilt-x','0deg');scene.style.setProperty('--tilt-y','0deg')})}

// Motion controls are opt-in to movement and respect system preferences.
const motionButton = document.getElementById('motion-toggle');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
function setMotion(paused) { document.body.classList.toggle('motion-paused', paused); motionButton.setAttribute('aria-pressed', String(paused)); motionButton.textContent = paused ? 'Resume motion' : 'Pause motion'; }
function syncMotionPreference() { motionButton.disabled = reducedMotion.matches; setMotion(reducedMotion.matches); if (reducedMotion.matches) motionButton.textContent = 'Motion reduced'; }
syncMotionPreference();
motionButton.addEventListener('click', () => setMotion(!document.body.classList.contains('motion-paused')));
reducedMotion.addEventListener('change', syncMotionPreference);
