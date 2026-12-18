'use strict';
const assert = require('node:assert/strict');
const {compare} = require('../agentpilot/web/ocr-diff.js');
assert.deepEqual(compare(['Paid', '5', '5'], ['Paid', '5', '6']), {removed: ['5'], added: ['6']});
assert.deepEqual(compare(['one', 'two'], ['two', 'one']), {removed: [], added: []});
assert.deepEqual(compare(['ready'], ['READY']), {removed: ['ready'], added: ['READY']});
assert.throws(() => compare(null, []));
assert.throws(() => compare(Array(201).fill('a'), []));
console.log('OCR word comparison checks passed.');
