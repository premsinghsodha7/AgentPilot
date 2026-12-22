'use strict';
const assert = require('node:assert/strict');
const {capture} = require('../agentpilot/web/window-capture.js');
function source(surface) {
  const track = {stopped: 0, getSettings: () => ({displaySurface: surface}), stop() { this.stopped++; }};
  return {track, stream: {getTracks: () => [track], getVideoTracks: () => [track]}};
}
(async () => {
  const ok = source('window');
  assert.equal(await capture({getDisplayMedia: async opts => { assert.equal(opts.audio, false); return ok.stream; }}, async () => 'frame', () => true), 'frame');
  assert.equal(ok.track.stopped, 1);
  for (const surface of ['monitor', 'browser', undefined]) {
    const bad = source(surface); let called = false;
    await assert.rejects(capture({getDisplayMedia: async () => bad.stream}, async () => { called = true; }, () => true));
    assert.equal(called, false); assert.equal(bad.track.stopped, 1);
  }
  const stale = source('window');
  await assert.rejects(capture({getDisplayMedia: async () => stale.stream}, async () => 'frame', () => false));
  assert.equal(stale.track.stopped, 1);
  const failure = source('window');
  await assert.rejects(capture({getDisplayMedia: async () => failure.stream}, async () => { throw Error('frame error'); }, () => true));
  assert.equal(failure.track.stopped, 1);
  const cleared = source('window'); let current = true;
  await assert.rejects(capture({getDisplayMedia: async () => cleared.stream}, async () => { current = false; return 'discarded'; }, () => current));
  assert.equal(cleared.track.stopped, 1);
  console.log('Window capture consent and source checks passed.');
})().catch(error => { console.error(error); process.exitCode = 1; });
