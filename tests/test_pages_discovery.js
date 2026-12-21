const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync('docs/workspace.html', 'utf8');
const frame = html.match(/<iframe\b[^>]*\bid="companion"[^>]*>/);
assert(frame, 'companion frame exists');
for (const permission of ['local-network-access', 'loopback-network', 'local-network']) assert.match(frame[0], new RegExp(`\\b${permission}\\b`));
assert(!html.includes('openLocalCompanion'), 'do not offer a separate local page');
const els = new Map(), messages = {};
function element(id) {
  if (!els.has(id)) els.set(id, {id, value:'', hidden:false, disabled:false, listeners:{}, classList:{toggle(){},add(){},remove(){}}, setAttribute(){}, removeAttribute(){}, addEventListener(type,fn){this.listeners[type]=fn;}, contentWindow:{}});
  return els.get(id);
}
element('workspaceShell').hidden = true;
let next=1; const timers=new Map(), requests=[];
const context = {document:{getElementById:element,body:{classList:{add(){},remove(){}}}}, navigator:{userAgent:'macOS'}, location:{search:'?port=50127'}, URL, URLSearchParams, AbortController,
  fetch(url, options) { return new Promise((resolve,reject) => requests.push({url,options,resolve,reject})); },
  window:{addEventListener(type,fn){messages[type]=fn;}}, setTimeout(fn){let id=next++;timers.set(id,fn);return id;},clearTimeout(id){timers.delete(id);}};
vm.runInNewContext(fs.readFileSync('docs/workspace.js','utf8'),context);
(async () => {
  assert.equal(requests.length, 0, 'do not contact loopback before a click');
  let pending=element('connect').listeners.click();
  assert.equal(requests[0].url, 'http://127.0.0.1:50127/');
  assert.equal(requests[0].options.targetAddressSpace, 'loopback');
  assert.equal(requests[0].options.credentials, 'omit');
  assert.equal(requests[0].options.mode, 'no-cors');
  assert.equal(requests[0].options.referrerPolicy, 'no-referrer');
  assert.equal(element('workspaceShell').hidden, true, 'do not show frame before permission request');
  messages.message({origin:'http://127.0.0.1:50127',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
  assert.equal(element('workspaceShell').hidden, true, 'ignore stale ready messages while requesting permission');
  requests[0].resolve({type:'opaque'}); await pending;
  assert.equal(element('companion').src, 'http://127.0.0.1:50127/');
  assert.equal(element('workspaceShell').hidden, false);
  messages.message({origin:'https://evil.example',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
  assert.match(element('frameStatus').textContent, /Connecting/);
  messages.message({origin:'http://127.0.0.1:50127',source:{},data:{type:'agentpilot:ready'}});
  assert.match(element('frameStatus').textContent, /Connecting/);
  messages.message({origin:'http://127.0.0.1:50127',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
  assert.equal(element('frameStatus').textContent, 'Local companion');
  assert.equal(timers.size, 0);
  element('showSetup').listeners.click();
  assert.equal(element('companion').src, 'about:blank');
  messages.message({origin:'http://127.0.0.1:50127',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
  assert.equal(element('workspaceShell').hidden, true, 'ignore messages after cancellation');
  pending=element('connect').listeners.click(); requests[1].reject(new TypeError('blocked')); await pending;
  assert.match(element('connectionStatus').textContent, /Could not reach/);
  pending=element('connect').listeners.click();
  const timeout=[...timers.values()][0]; timeout();
  assert.equal(requests[2].options.signal.aborted, true);
  requests[2].resolve({type:'opaque'}); await pending;
  assert.equal(element('workspaceShell').hidden, true, 'ignore late permission response after timeout');
  element('port').value='bad';element('port').listeners.input();element('connect').listeners.click();
  assert.match(element('connectionStatus').textContent,/Enter a port/);
  console.log('Pages discovery consent and handshake checks passed.');
})().catch(error => { console.error(error); process.exitCode=1; });
