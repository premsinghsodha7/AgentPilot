const assert = require('node:assert/strict');
const {format} = require('../agentpilot/web/comparison-report.js');
const report = format({mode:'agent',results:[{model:'local:test',ollama_loaded_bytes:null,sampled_ollama_rss_bytes:1024,rss_samples:1,cases:[{name:'Practice',passed:null,seconds:null,answer:'Unavailable'},{name:'Task',passed:true,seconds:2,answer:'2 steps'}]}]});
assert.match(report,/isolated practice tasks/);
assert.match(report,/not a per-model or guaranteed peak/);
assert.match(report,/Practice: unavailable/);
assert.match(report,/Task: passed \(2 s\)/);
assert.match(report,/1024 bytes \(1 sample\)/);
console.log('Comparison report content checks passed.');
