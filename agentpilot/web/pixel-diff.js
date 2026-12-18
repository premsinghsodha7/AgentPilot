/* A visual cue only: differences do not prove that a task succeeded. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AgentPilotPixelDiff = factory();
})(typeof globalThis === 'object' ? globalThis : this, function () {
  'use strict';
  function compare(before, after, threshold = 24) {
    if (!before || !after || before.length !== after.length || !before.length || before.length % 4 || !Number.isInteger(threshold) || threshold < 0 || threshold > 255) throw new Error('Invalid pixel data.');
    const mask = new Uint8ClampedArray(before.length);
    let changed = 0;
    for (let i = 0; i < before.length; i += 4) {
      if (Math.max(Math.abs(before[i] - after[i]), Math.abs(before[i + 1] - after[i + 1]), Math.abs(before[i + 2] - after[i + 2])) > threshold) {
        changed++; mask[i] = 255; mask[i + 1] = 65; mask[i + 2] = 35; mask[i + 3] = 180;
      }
    }
    return {changed, total: before.length / 4, mask};
  }
  return {compare};
});
