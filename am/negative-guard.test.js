const test = require('node:test');
const assert = require('node:assert/strict');
const { STOP_WORDS, dropDescriptionNegatives, dropNegationTags, ensureStyleWords } = require('./negative-guard');

test('STOP_WORDS includes the contract words', () => {
  for (const w of ['a', 'the', 'with', 'and', 'of', 'in', 'on', 'its', 'no', 'without']) {
    assert.ok(STOP_WORDS.includes(w), w);
  }
});

test('dropDescriptionNegatives drops tags sharing a content word with the description', () => {
  const out = dropDescriptionNegatives(['large horns', 'spiral horns', 'no rabbit ears'], 'huge spiral horns, watercolor');
  assert.deepEqual(out, ['no rabbit ears']);
});

test('dropDescriptionNegatives keeps tags whose words do not appear in the description', () => {
  const input = ['photorealistic', '3d render'];
  const out = dropDescriptionNegatives(input, 'watercolor goat');
  assert.deepEqual(out, ['photorealistic', '3d render']);
});

test('dropDescriptionNegatives does not mutate its input', () => {
  const input = ['large horns', 'photorealistic'];
  dropDescriptionNegatives(input, 'huge horns');
  assert.deepEqual(input, ['large horns', 'photorealistic']);
});

test('dropDescriptionNegatives ignores stop words in the description', () => {
  const out = dropDescriptionNegatives(['a hat'], 'a goat with a scarf');
  assert.deepEqual(out, ['a hat']);
});

test('dropDescriptionNegatives throws on a non-array', () => {
  assert.throws(() => dropDescriptionNegatives('large horns', 'horns'), TypeError);
});

test('dropNegationTags drops tags beginning with no or without', () => {
  const out = dropNegationTags(['no rabbit ears', 'without hats', 'north light', 'photorealistic']);
  assert.deepEqual(out, ['north light', 'photorealistic']);
});

test('dropNegationTags throws on a non-array', () => {
  assert.throws(() => dropNegationTags(null), TypeError);
});

test('ensureStyleWords appends a named style word that is missing', () => {
  const out = ensureStyleWords('a goat', 'watercolor goat');
  assert.ok(out.includes('watercolor'), out);
  assert.equal(out, 'a goat, watercolor');
});

test('ensureStyleWords returns the positive prompt unchanged when the style word is present', () => {
  assert.equal(ensureStyleWords('a goat, watercolor', 'watercolor goat'), 'a goat, watercolor');
});

test('ensureStyleWords returns the positive prompt unchanged when the description names no style', () => {
  assert.equal(ensureStyleWords('a goat', 'a grey goat'), 'a goat');
});
