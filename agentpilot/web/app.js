const fragmentToken = location.hash.slice(1);
const isTokenFragment = /^[A-Za-z0-9_-]{43}$/.test(fragmentToken);
if (isTokenFragment) sessionStorage.setItem('agentpilot-token', fragmentToken);
const token = isTokenFragment ? fragmentToken : (sessionStorage.getItem('agentpilot-token') || '');
if (isTokenFragment) history.replaceState(null, '', location.pathname + location.search);
const $ = id => document.getElementById(id);
let current = null, previous = '', pickerKey = '', chatCurrent = null, chatPrevious = '';
let automaticHost = 'example.com';

async function api(path, data) {
  const options = {headers: {'X-AgentPilot-Token': token}};
  if (data !== undefined) {
    options.method = 'POST';
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || 'Request failed');
  return body;
}

function render(s) {
  current = s;
  const active = ['starting', 'thinking', 'approval', 'executing', 'recovering', 'model_error', 'resuming', 'continuing', 'finished', 'limit_reached', 'stopping'].includes(s.status);
  const canTarget = s.status === 'approval' && ['click', 'type'].includes(s.action?.action) && s.controls?.length;
  const key = canTarget ? `${s.run_id}:${s.step}` : '';
  if (key !== pickerKey) {
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = 'Use model coordinates';
    const choices = (canTarget ? s.controls : []).filter(control => s.action.action !== 'type' || ['input', 'text', 'email', 'search', 'url', 'tel', 'number', 'textarea'].includes(control.kind)).map(control => {
      const option = document.createElement('option');
      option.value = String(control.id);
      option.textContent = `${control.id}. ${control.label || control.kind} (${control.kind}, ${control.x}, ${control.y})`;
      return option;
    });
    $('targetSelect').replaceChildren(defaultOption, ...choices);
    pickerKey = key;
  }
  $('targetPicker').hidden = !canTarget;
  const selected = canTarget ? s.controls.find(c => String(c.id) === $('targetSelect').value) : null;
  const preview = selected ? {...s.action, x: selected.x, y: selected.y, selected_control: selected.label || selected.kind} : s.action;
  $('status').textContent = s.status.replaceAll('_', ' ').toUpperCase();
  $('message').textContent = s.message;
  $('currentUrl').textContent = s.url || 'No page open';
  $('step').textContent = s.step ? `STEP ${s.step} OF ${s.max_steps}` : 'WAITING';
  $('approve').disabled = s.status !== 'approval';
  $('approve').textContent = s.action?.action === 'finish' ? 'Accept completion' : 'Approve this action';
  $('revise').disabled = s.status !== 'approval';
  $('stop').disabled = !active || ['finishing', 'stopping'].includes(s.status);
  $('stop').textContent = ['finished', 'limit_reached'].includes(s.status) ? 'Close browser session' : 'Stop session';
  $('followupForm').hidden = !['finished', 'limit_reached'].includes(s.status);
  $('resume').hidden = !['recovering', 'model_error'].includes(s.status);
  $('resume').disabled = !['recovering', 'model_error'].includes(s.status);
  $('resume').textContent = s.status === 'model_error' ? 'Retry local model' : 'Reopen last page';
  $('start').disabled = active;
  $('action').hidden = !preview;
  $('action').textContent = preview ? JSON.stringify(preview, null, 2) : '';
  if (s.screenshot) $('image').src = `data:image/png;base64,${s.screenshot}`;
  $('screen-frame').hidden = !s.screenshot;
  document.querySelector('.screen-empty').hidden = !!s.screenshot;
  const target = s.status === 'approval' && preview && ['click', 'type', 'scroll'].includes(preview.action);
  $('target').hidden = !target;
  if (target) {
    $('target').style.left = `${preview.x / 1280 * 100}%`;
    $('target').style.top = `${preview.y / 800 * 100}%`;
  }
  const eventsKey = JSON.stringify(s.events);
  if (eventsKey !== previous) {
    $('events').replaceChildren(...(s.events.length ? s.events : ['Activity will appear here as the session runs.']).map(event => {
      const li = document.createElement('li'); li.textContent = event; return li;
    }));
    previous = eventsKey;
  }
}
async function pollOnce() { render(await api('/api/state')); }
async function poll() {
  try { await pollOnce(); $('error').textContent = ''; }
  catch (e) { $('error').textContent = `Cannot reach local workbench: ${e.message}`; }
  setTimeout(poll, 1300);
}
function renderChat(state) {
  chatCurrent = state;
  const busy = ['thinking', 'discarding'].includes(state.status);
  $('chatStatus').textContent = state.message;
  $('chatSend').disabled = busy;
  $('chatToTask').disabled = !state.messages.some(row => row.role === 'user');
  const key = JSON.stringify(state.messages);
  if (key === chatPrevious) return;
  const rows = state.messages.length ? state.messages.map(row => {
    const article = document.createElement('article');
    article.className = `chat-message ${row.role === 'user' ? 'user' : 'assistant'}`;
    const name = document.createElement('strong'); name.textContent = row.role === 'user' ? 'You' : 'Local model';
    const text = document.createElement('p'); text.textContent = row.content;
    article.append(name, text); return article;
  }) : [Object.assign(document.createElement('p'), {textContent: 'Start a conversation with an installed Ollama model.'})];
  $('chatMessages').replaceChildren(...rows);
  $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
  chatPrevious = key;
}
async function pollChat() {
  try { renderChat(await api('/api/chat')); }
  catch (e) { $('chatStatus').textContent = `Cannot reach local chat: ${e.message}`; }
  setTimeout(pollChat, 1300);
}
async function models() {
  $('refreshModels').disabled = true;
  try {
    const system = await api('/api/system');
    const size = bytes => typeof bytes === 'number' ? `${(bytes / 1024 ** 3).toFixed(1)} GiB` : 'Unavailable';
    $('systemStatus').textContent = `Home volume free: ${size(system.home_volume_free_bytes)} · Physical memory: ${size(system.physical_memory_bytes)}`;
  } catch (_) { $('systemStatus').textContent = 'System capacity is unavailable.'; }
  try {
    const data = await api('/api/models');
    $('model-options').replaceChildren(...data.models.map(model => {
      const option = document.createElement('option'); option.value = model.name; return option;
    }));
    $('modelList').replaceChildren(...data.models.map(model => {
      const chip = document.createElement('div'); chip.className = 'model-chip';
      chip.append(document.createTextNode(model.name));
      const size = document.createElement('span'); size.textContent = `${(model.size / 1024 ** 3).toFixed(1)} GiB`;
      chip.append(size); return chip;
    }));
    $('modelStatus').textContent = `${data.models.length} downloaded model(s) found. Choose an image-capable model for browser tasks.`;
  } catch (err) { $('modelStatus').textContent = err.message; $('modelList').replaceChildren(); }
  finally { $('refreshModels').disabled = false; }
}
$('refreshModels').addEventListener('click', models);
$('catalogForm').addEventListener('submit', async e => {
  e.preventDefault();
  $('catalogSearch').disabled = true; $('catalogStatus').textContent = 'Searching Hugging Face…';
  try {
    const result = await api(`/api/catalog?search=${encodeURIComponent($('catalogQuery').value.trim())}`);
    $('catalogResults').replaceChildren(...result.models.map(model => {
      const item = document.createElement('article'); item.className = 'catalog-item';
      const link = document.createElement('a'); link.href = `https://huggingface.co/${model.id.split('/').map(encodeURIComponent).join('/')}`;
      link.target = '_blank'; link.rel = 'noreferrer'; link.textContent = model.id;
      const details = document.createElement('p');
      const storage = typeof model.storage_bytes === 'number' ? `${(model.storage_bytes / 1024 ** 3).toFixed(1)} GiB repository` : 'Repository size unavailable';
      details.textContent = `${storage} · ${model.license ? `License: ${model.license}` : 'License: check model card'}${model.pipeline ? ` · ${model.pipeline}` : ''}`;
      item.append(link, details); return item;
    }));
    $('catalogStatus').textContent = result.models.length ? `${result.models.length} public repositories found.` : 'No public repositories found.';
  } catch (err) { $('catalogStatus').textContent = err.message; $('catalogResults').replaceChildren(); }
  finally { $('catalogSearch').disabled = false; }
});
$('url').addEventListener('input', () => {
  try {
    const url = new URL($('url').value);
    if (url.protocol === 'https:' && ($('hosts').value.trim() === automaticHost || !$('hosts').value.trim())) {
      automaticHost = url.hostname; $('hosts').value = automaticHost;
    }
  } catch (_) { /* Wait for a complete URL. */ }
});
$('form').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/start', {url: $('url').value, hosts: $('hosts').value.split(',').map(x => x.trim()).filter(Boolean), model: $('model').value, task: $('task').value, max_steps: Number($('maxSteps').value), control_hints: $('controlHints').checked});
    await pollOnce();
  } catch (err) { $('error').textContent = err.message; }
});
$('targetSelect').addEventListener('change', () => render(current));
$('chatForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/chat/send', {model: $('chatModel').value, message: $('chatInput').value});
    $('chatInput').value = ''; renderChat(await api('/api/chat'));
  } catch (err) { $('chatStatus').textContent = err.message; }
});
$('chatClear').addEventListener('click', async () => {
  try { await api('/api/chat/clear', {}); renderChat(await api('/api/chat')); }
  catch (err) { $('chatStatus').textContent = err.message; }
});
$('chatToTask').addEventListener('click', () => {
  const message = [...(chatCurrent?.messages || [])].reverse().find(row => row.role === 'user');
  if (!message) return;
  const destination = ['finished', 'limit_reached'].includes(current?.status) ? $('followupTask') : $('task');
  destination.value = message.content;
  if (!['finished', 'limit_reached'].includes(current?.status)) $('model').value = $('chatModel').value;
  destination.focus(); destination.scrollIntoView({behavior: 'smooth', block: 'center'});
});
$('followupForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/followup', {run_id: current.run_id, task: $('followupTask').value});
    $('followupTask').value = ''; await pollOnce();
  } catch (err) { $('error').textContent = err.message; }
});
$('approve').addEventListener('click', async () => {
  try {
    const selected = $('targetPicker').hidden ? '' : $('targetSelect').value;
    await api('/api/decision', {approved: true, step: current.step, run_id: current.run_id, target_id: selected ? Number(selected) : null});
    $('approve').disabled = true; $('revise').disabled = true;
  } catch (err) { $('error').textContent = err.message; }
});
$('revise').addEventListener('click', async () => {
  try {
    await api('/api/decision', {approved: false, step: current.step, run_id: current.run_id, guidance: $('guidance').value});
    $('guidance').value = ''; $('revise').disabled = true; $('approve').disabled = true;
  } catch (err) { $('error').textContent = err.message; }
});
$('stop').addEventListener('click', async () => {
  try { await api('/api/stop', {}); await pollOnce(); } catch (err) { $('error').textContent = err.message; }
});
$('resume').addEventListener('click', async () => {
  try { await api('/api/resume', {step: current.step, run_id: current.run_id, guidance: current.status === 'model_error' ? $('guidance').value : ''}); $('guidance').value = ''; await pollOnce(); }
  catch (err) { $('error').textContent = err.message; }
});
$('export').addEventListener('click', () => {
  const report = {status: current?.status || 'idle', steps: current?.step || 0, events: current?.events || []};
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: 'application/json'}));
  const link = document.createElement('a'); link.href = url; link.download = 'agentpilot-activity.json'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
poll(); pollChat(); models();
