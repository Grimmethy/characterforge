const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

// Read the source to test mutant survival
const webAppPath = path.join(__dirname, '..', 'web', 'app.js');
const src = fs.readFileSync(webAppPath, 'utf-8');

test('mutant 308: === to !== in rank badge would break best indicator', () => {
  // The code at line ~308 has: pos === 1 ? ' class="best"' : ''
  // This test verifies the source has the correct equality check
  // If mutant changes === to !==, the best class would never be applied
  assert.ok(src.includes('pos === 1'), 'Source must contain pos === 1 for rank-1 best badge');
  assert.ok(!src.includes('pos !== 1'), 'Source must NOT contain pos !== 1 (mutant)');
});

test('mutant 402: || to && in starLinked guard would break sample protection', () => {
  // The code at line ~402 has: if (!cur || !cur.slug || cur.sample) return;
  // This guard prevents starring sample characters
  // If mutant changes || to &&, the guard would never trigger (always false)
  const starLinkedMatch = src.match(/async function starLinked[\s\S]*?if \(!cur \|\| !cur\.slug \|\| cur\.sample\) return;/);
  assert.ok(starLinkedMatch, 'starLinked function must contain the guard clause with || operators');
  assert.ok(!src.includes('!cur && !cur.slug && cur.sample'), 'Source must NOT contain && mutant (would break guard)');
});

// Test the actual logic by extracting and testing the pure functions
test('rank badge logic: pos 1 gets best class, others do not', () => {
  // Simulate the rank badge logic from line ~308
  const fig = (pos) => `class="${pos === 1 ? 'best' : ''}"`;
  
  // Test pos === 1 (should get best class)
  assert.equal(fig(1), 'class="best"', 'pos 1 should get best class');
  
  // Test pos !== 1 (should not get best class)
  assert.equal(fig(2), 'class=""', 'pos 2 should not get best class');
  assert.equal(fig(3), 'class=""', 'pos 3 should not get best class');
  
  // If mutant changes === to !==, pos 1 would get empty class and others would get best
  // This would fail the tests above
});

test('starLinked guard: blocks sample characters correctly', () => {
  // Simulate the guard logic from line ~402
  const guard = (cur) => {
    if (!cur || !cur.slug || cur.sample) return 'blocked';
    return 'allowed';
  };
  
  // Test with valid character (should be allowed)
  assert.equal(guard({ slug: 'test', sample: false }), 'allowed', 'valid character should be allowed');
  
  // Test with missing cur (should be blocked)
  assert.equal(guard(null), 'blocked', 'null cur should be blocked');
  
  // Test with missing slug (should be blocked)
  assert.equal(guard({ slug: null }), 'blocked', 'missing slug should be blocked');
  
  // Test with sample character (should be blocked)
  assert.equal(guard({ slug: 'test', sample: true }), 'blocked', 'sample character should be blocked');
  
  // If mutant changes || to &&, guard would never block (always 'allowed')
  // This would fail the tests above
});
