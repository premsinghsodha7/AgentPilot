const commands={unix:`git clone https://github.com/premsinghsodha7/AgentPilot.git
cd AgentPilot
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
python -m playwright install chromium
ollama pull qwen3.5:4b
agentpilot-workbench`,windows:`git clone https://github.com/premsinghsodha7/AgentPilot.git
cd AgentPilot
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -e .
python -m playwright install chromium
ollama pull qwen3.5:4b
agentpilot-workbench`};
const output=document.getElementById('commands'),choice=document.getElementById('platform'),copy=document.getElementById('copy');function update(){output.textContent=commands[choice.value]}choice.addEventListener('change',update);copy.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(output.textContent);copy.textContent='Copied';setTimeout(()=>copy.textContent='Copy commands',2000)}catch{copy.textContent='Select and copy the commands'}});update();
