/* Compare recognized word counts, not task success or complete visual state. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AgentPilotOcrDiff = factory();
})(typeof globalThis === 'object' ? globalThis : this, function () {
  'use strict';
  function compare(before, after) {
    if (!Array.isArray(before) || !Array.isArray(after) || before.length > 200 || after.length > 200 || [...before, ...after].some(word => typeof word !== 'string' || word.length > 200)) throw new Error('Invalid OCR words.');
    const count = words => { const map = new Map(); for (const word of words) map.set(word, (map.get(word) || 0) + 1); return map; };
    const a = count(before), b = count(after);
    const difference = (items, from, other) => {
      const remaining = new Map();
      for (const [word, total] of from) remaining.set(word, Math.max(0, total - (other.get(word) || 0)));
      return items.filter(word => { const left = remaining.get(word) || 0; if (!left) return false; remaining.set(word, left - 1); return true; });
    };
    return {removed: difference(before, a, b), added: difference(after, b, a)};
  }
  return {compare};
});
