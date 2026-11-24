'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { readJson, writeJsonAtomic } = require('../am/common.js');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-common-'));

test('writeJsonAtomic round-trips and leaves no temp file', () => {
  const p = path.join(tmp, 'sub', 'a.json');
  writeJsonAtomic(p, { a: 1 });
  assert.deepStrictEqual(readJson(p), { a: 1 });
  assert.deepStrictEqual(fs.readdirSync(path.dirname(p)), ['a.json']);
});

test('readJson returns null for a missing file', () => {
  assert.strictEqual(readJson(path.join(tmp, 'nope.json')), null);
});

test('readJson throws with the path for a truncated file', () => {
  const p = path.join(tmp, 'bad.json');
  fs.writeFileSync(p, '{"a": 1, "b"');
  assert.throws(() => readJson(p), (e) => e.message.includes(p));
});
