'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { buildSections, headerText, uploadFields, replaceMessage, thumbSrc } = require('../web/linked-sections.js');

const cats = [{ id: 'neutral-reference', label: 'Neutral reference', order: 1 }, { id: 'pose', label: 'Pose', order: 2 }, { id: 'other', label: 'Other', order: 8 }];
const rec = (role, n) => ({ id: 'a'.repeat(11) + n, role, file: `${role}-${String(n).padStart(2, '0')}.png` });

test('one section per category in order; only neutral-reference is open; header shows n/10', () => {
  const s = buildSections(cats, [rec('pose', 2), rec('pose', 1)]);
  assert.deepStrictEqual(s.map((x) => [x.id, x.count, x.open, x.full]), [['neutral-reference', 0, true, false], ['pose', 2, false, false], ['other', 0, false, false]]);
  assert.strictEqual(headerText(s[1]), 'Pose 2/10');
  assert.deepStrictEqual(s[1].recs.map((r) => r.file), ['pose-01.png', 'pose-02.png']);
});

test('a section at the cap is full; one below is not', () => {
  const ten = Array.from({ length: 10 }, (_, i) => rec('pose', i));
  const nine = ten.slice(0, 9);
  assert.strictEqual(buildSections(cats, ten)[1].full, true);
  assert.strictEqual(buildSections(cats, nine)[1].full, false);
  assert.strictEqual(headerText(buildSections(cats, ten)[1]), 'Pose 10/10');
});

test('records of an unknown role get their own trailing section instead of vanishing', () => {
  const s = buildSections(cats, [rec('mystery', 1)]);
  assert.deepStrictEqual(s.map((x) => x.id), ['neutral-reference', 'pose', 'other', 'mystery']);
  assert.strictEqual(s[3].count, 1);
});

test('upload fields carry the role and only add replace when one is chosen', () => {
  assert.deepStrictEqual(uploadFields('pose').map((x) => x[0]), ['role', 'verdict', 'source']);
  assert.strictEqual(uploadFields('pose')[0][1], 'pose');
  const r = uploadFields('pose', 'abc123abc123');
  assert.deepStrictEqual(r[r.length - 1], ['replace', 'abc123abc123']);
});

test('replace message says the old file went to the trash and is deleted after 1 day', () => {
  const m = replaceMessage({ file: 'pose-04.png' }, { file: 'pose-04.png' });
  assert.match(m, /went to the trash/);
  assert.match(m, /deleted after 1 day/);
  assert.doesNotMatch(m, /nothing was deleted/);
});

test('replace message tolerates a missing old record', () => {
  for (const old of [undefined, null]) {
    const m = replaceMessage(old, { file: 'x.png' });
    assert.strictEqual(typeof m, 'string');
    assert.match(m, /x\.png/);
  }
});

test('sidebar thumbnail follows primaryImage and keeps the placeholder when there is none', () => {
  assert.strictEqual(thumbSrc({ primaryImage: null, image: 5 }), null);
  assert.strictEqual(thumbSrc({ image: 5 }), null);
  assert.strictEqual(thumbSrc({ primaryImage: '', image: 5 }), null);
  assert.strictEqual(thumbSrc({}), null);
  assert.strictEqual(thumbSrc(null), null);
  assert.strictEqual(thumbSrc(undefined), null);
  assert.strictEqual(thumbSrc({ primaryImage: '/api/characters/x/images/abc/file', image: 5 }), '/api/characters/x/images/abc/file?v=5');
  assert.strictEqual(thumbSrc({ primaryImage: '/x?a=1', image: 0 }), '/x?a=1&v=0');
});
