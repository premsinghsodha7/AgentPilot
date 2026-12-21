const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('agentpilot/web/app.js', 'utf8');
const start = source.indexOf('let memoryProbeTimer = null');
const end = source.indexOf('let comparisonTimer = null', start);
assert(start >= 0 && end > start);
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {hidden: false, textContent: '', checked: false, disabled: false, listeners: {}, addEventListener(type, handler) { this.listeners[type] = handler; }});
  return elements.get(id);
}
let pending;
const context = vm.createContext({$: element, api: () => new Promise(resolve => { pending = resolve; }), clearTimeout() {}, setTimeout() { return 1; }});
vm.runInContext(source.slice(start, end), context);

(async () => {
  const stale = vm.runInContext('pollMemoryProbe()', context);
  vm.runInContext('invalidateMemoryProbeView()', context);
  pending({status: 'finished', message: 'old result', result: {model: 'old', observation: {}}});
  await stale;
  assert.equal(element('memoryProbeResult').hidden, true);
  assert.equal(element('memoryProbeResult').textContent, '');

  const fresh = vm.runInContext('pollMemoryProbe()', context);
  pending({status: 'finished', message: 'done', result: {model: 'smollm:135m', matched_expected: false, elapsed_seconds: .3,
    observation: {inference_samples: 2, inference_sampled_tree_footprint_bytes: 1048576, error: null}}});
  await fresh;
  assert.match(element('memoryProbeResult').textContent, /limited sampling/);
  assert.match(element('memoryProbeResult').textContent, /not a guaranteed per-model/);
  assert.match(element('memoryProbeResult').textContent, /different response/);
  console.log('Memory probe UI checks passed.');
})().catch(error => { console.error(error); process.exitCode = 1; });
