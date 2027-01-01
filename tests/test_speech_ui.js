'use strict';
// Exercise the actual UI cleanup functions with a synthetic recorder and stream.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('agentpilot/web/app.js', 'utf8');
const speech = source.slice(source.indexOf('let speechAudio ='), source.indexOf('async function pollSpeech'));
const pairing = source.slice(source.indexOf('function showPairing('), source.indexOf('async function connect()'));
assert(speech.includes('function discardLocalSpeech()') && pairing.includes('discardLocalSpeech()'));
const elements = new Map();
const context = {clearTimeout, discardSnapshotView() {}, invalidateMemoryProbeView() {}, document: {body: {classList: {remove() {}}}},
  $: id => { if (!elements.has(id)) elements.set(id, {}); return elements.get(id); }, pollGeneration: 0};
vm.createContext(context);
vm.runInContext(speech + pairing + `
  let recorderStops = 0, trackStops = 0;
  speechRecorder = {state:'recording', stop() { recorderStops++; }};
  speechStream = {getTracks() { return [{stop() { trackStops++; }}]; }};
  speechAudio = 'private synthetic audio'; speechShowResult = true;
  $('speechFile').value = 'synthetic.wav'; $('speechText').textContent = 'synthetic transcript';
  const oldEpoch = speechEpoch;
  showPairing('revoked');
  result = {recorderStops, trackStops, speechRecorder, speechStream, speechAudio,
    speechShowResult, epochAdvanced: speechEpoch > oldEpoch, transcript: $('speechText').textContent,
    file: $('speechFile').value, pairingVisible: !$('pairing').hidden};
`, context);
const result = context.result;
assert.equal(result.recorderStops, 1); assert.equal(result.trackStops, 1);
assert.equal(result.speechRecorder, null); assert.equal(result.speechStream, null); assert.equal(result.speechAudio, null);
assert.equal(result.speechShowResult, false); assert.equal(result.epochAdvanced, true);
assert.equal(result.transcript, ''); assert.equal(result.file, ''); assert.equal(result.pairingVisible, true);
console.log('Speech pairing cleanup passed.');
