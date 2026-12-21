const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync('docs/workspace.html', 'utf8');
const frame = html.match(/<iframe\b[^>]*\bid="companion"[^>]*>/);
assert(frame, 'companion frame exists');
for (const permission of ['local-network-access', 'loopback-network', 'local-network']) {
  assert.match(frame[0], new RegExp(`\\b${permission}\\b`), `delegate ${permission} to the frame`);
}
const els = new Map(), messages = {};
function element(id) {
  if (!els.has(id)) els.set(id, {id, value:'', hidden:false, disabled:false, listeners:{}, classList:{toggle(){},add(){},remove(){}}, setAttribute(){}, removeAttribute(){}, addEventListener(type,fn){this.listeners[type]=fn;}, contentWindow:{}});
  return els.get(id);
}
element('workspaceShell').hidden = true;
let next=1; const timers=new Map();
const context = {document:{getElementById:element,body:{classList:{add(){},remove(){}}}}, navigator:{userAgent:'macOS'}, location:{search:'?port=50127'}, URL, URLSearchParams,
  window:{addEventListener(type,fn){messages[type]=fn;}}, setInterval(fn){let id=next++;timers.set(id,fn);return id;},clearInterval(id){timers.delete(id);},setTimeout(fn){let id=next++;timers.set(id,fn);return id;},clearTimeout(id){timers.delete(id);}};
vm.runInNewContext(fs.readFileSync('docs/workspace.js','utf8'),context);
assert.equal(timers.size,0, 'do not probe loopback before the user clicks Find companion');
assert.match(element('connectionStatus').textContent,/select Find companion/);
element('connect').listeners.click();
assert.equal(element('welcome').hidden,true);
assert.equal(element('workspaceShell').hidden,false, 'show the iframe during the connection attempt');
assert.equal(element('openLocalCompanion').href,'http://127.0.0.1:50127/');
assert.equal(element('openLocalCompanion').hidden,false);
const timeout=[...timers.values()].at(-1);timeout();
assert.match(element('connectionStatus').textContent,/did not respond/);
assert.equal(element('welcome').hidden,false);
assert.equal(element('workspaceShell').hidden,true);
messages.message({origin:'http://127.0.0.1:50127',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
assert.equal(element('workspaceShell').hidden,true, 'ignore late messages after timeout');
assert.equal(timers.size,0);
element('port').value='bad';element('port').listeners.input();assert.equal(element('openLocalCompanion').hidden,true);
element('connect').listeners.click();assert.match(element('connectionStatus').textContent,/Enter a port/);
element('port').value='50127';element('connect').listeners.click();
messages.message({origin:'https://evil.example',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
assert.equal(element('frameStatus').textContent,'Connecting to the local companion. Use Connection help to cancel.');
messages.message({origin:'http://127.0.0.1:50127',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
assert.equal(element('welcome').hidden,true);assert.equal(element('workspaceShell').hidden,false);
assert.equal(element('frameStatus').textContent,'Local companion');
element('showSetup').listeners.click();
messages.message({origin:'http://127.0.0.1:50127',source:element('companion').contentWindow,data:{type:'agentpilot:ready'}});
assert.equal(element('workspaceShell').hidden,true, 'ignore late messages after cancellation');
console.log('Pages discovery fallback checks passed.');
