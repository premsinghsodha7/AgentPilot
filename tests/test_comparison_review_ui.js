const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('agentpilot/web/app.js', 'utf8');
const start = source.indexOf('let comparisonTimer = null');
const end = source.indexOf('async function pollModels(', start);
assert(start >= 0 && end > start);
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {textContent:'', hidden:false, disabled:false, listeners:{}, addEventListener(type, fn){this.listeners[type]=fn;}, replaceChildren(){}});
  return elements.get(id);
}
let submitResolve, submitCount=0, delayedResolve, delayNext=false;
const review={id:'test-id',previous:'Place on hold',proposed:'Release item',status:'Decision hold',details:'B29 amount: 85'};
let state={status:'review',review,results:[],total:2,completed:0};
const context=vm.createContext({$:element,api:async (path)=>{if(path.endsWith('/review')){submitCount++;return new Promise(resolve=>{submitResolve=resolve;});}if(delayNext){delayNext=false;return new Promise(resolve=>{delayedResolve=resolve;});}return state;},document:{createElement(){return {append(){},replaceChildren(){}};}},AgentPilotComparisonReport:{format(){return '';}},setTimeout(){return 1;},clearTimeout(){},navigator:{}});
vm.runInContext(source.slice(start,end),context);
(async()=>{
 await vm.runInContext('pollComparison()',context);
 assert.equal(element('comparisonKeep').textContent,'Keep Place on hold and confirm');
 assert.equal(element('comparisonChange').textContent,'Approve change to Release item');
 delayNext=true; const stale=vm.runInContext('pollComparison()',context);
 const pending=element('comparisonKeep').listeners.click();
 await element('comparisonChange').listeners.click();
 assert.equal(submitCount,1);
 await vm.runInContext('pollComparison()',context);
 assert.equal(element('comparisonReview').hidden,true,'stale poll must not reopen review during submission');
 state={status:'running',review:null,results:[],total:2,completed:0}; submitResolve({}); await pending;
 delayedResolve({status:'review',review,results:[],total:2,completed:0}); await stale;
 assert.equal(element('comparisonReview').hidden,true);
 console.log('Comparison review UI checks passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
