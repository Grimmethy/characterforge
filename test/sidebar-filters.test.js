'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { initialOpen, activeCount, summaryText, SHORT_WINDOW } = require('../web/sidebar-filters.js');

test('collapsed by default on windows under 800px tall, open on taller ones', () => {
  assert.strictEqual(SHORT_WINDOW, 800);
  assert.strictEqual(initialOpen(647, null), false);
  assert.strictEqual(initialOpen(799, null), false);
  assert.strictEqual(initialOpen(800, null), true);
  assert.strictEqual(initialOpen(1080, null), true);
});

test('a remembered choice wins over the window height; junk is ignored', () => {
  assert.strictEqual(initialOpen(647, '1'), true);
  assert.strictEqual(initialOpen(1080, '0'), false);
  assert.strictEqual(initialOpen(647, 'junk'), false);
  assert.strictEqual(initialOpen(1080, undefined), true);
});

test('the active count adds facet dropdowns with a value, the image filter and shown variants', () => {
  assert.strictEqual(activeCount({}), 0);
  assert.strictEqual(activeCount({ facetValues: ['', 'goat', '', 'peasants'] }), 2);
  assert.strictEqual(activeCount({ facetValues: ['goat'], image: 'without', variants: true }), 3);
  assert.strictEqual(activeCount({ image: '' }), 0);
});

test('the summary shows the count only when something is active', () => {
  assert.strictEqual(summaryText(0), 'Filters');
  assert.strictEqual(summaryText(3), 'Filters (3 active)');
});
