'use strict';

// Ranking linked pictures by drag (web/linked-sections.js helpers, web/app.js wiring): left = best.
// The pure helpers are tested directly; the pointer wiring is checked structurally here and in a real browser (see the task text).

const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { buildSections, byRank, isRanked, moveItem, insertSlot, finalIndex } = require('../web/linked-sections.js');

const read = (f) => fs.readFileSync(path.join(__dirname, '..', 'web', f), 'utf8');
const cats = [{ id: 'pose', label: 'Pose', order: 1 }, { id: 'other', label: 'Other', order: 2 }];
const rec = (role, n, rank) => ({ id: 'a'.repeat(11) + n, role, file: `${role}-0${n}.png`, ...(rank === undefined ? {} : { rank }) });

test('moveItem puts the picture at its new index and never mutates the input', () => {
  const ids = ['a', 'b', 'c', 'd', 'e'];
  assert.deepStrictEqual(moveItem(ids, 3, 0), ['d', 'a', 'b', 'c', 'e']);
  assert.deepStrictEqual(moveItem(ids, 0, 3), ['b', 'c', 'd', 'a', 'e']);
  assert.deepStrictEqual(moveItem(ids, 0, 4), ['b', 'c', 'd', 'e', 'a']);
  assert.deepStrictEqual(moveItem(ids, 4, 0), ['e', 'a', 'b', 'c', 'd']);
  assert.deepStrictEqual(moveItem(ids, 2, 2), ids);
  assert.deepStrictEqual(ids, ['a', 'b', 'c', 'd', 'e']);
  for (const [f, t] of [[-1, 2], [2, -1], [5, 0], [0, 5], [1.5, 2], [1, NaN]]) assert.deepStrictEqual(moveItem(ids, f, t), ids);
  assert.notStrictEqual(moveItem(ids, 2, 2), ids, 'a copy, not the same array');
});

test('finalIndex turns an insertion slot into the new index of the dragged picture', () => {
  assert.strictEqual(finalIndex(3, 0), 0);      // dropped before the first
  assert.strictEqual(finalIndex(0, 4), 3);      // dropped between the 4th and 5th: it lands at index 3
  assert.strictEqual(finalIndex(2, 2), 2);      // dropped where it was
  assert.strictEqual(finalIndex(2, 3), 2);      // just after itself: no move
  assert.strictEqual(finalIndex(1, 5), 4);      // after the last of five
});

test('insertSlot finds the slot nearest the pointer, row by row', () => {
  const r = (left, top) => ({ left, top, width: 96, height: 124 });
  const row = [r(0, 0), r(104, 0), r(208, 0)];
  assert.strictEqual(insertSlot(row, 10, 60), 0);        // left half of the first
  assert.strictEqual(insertSlot(row, 90, 60), 1);        // right half of the first = between 1st and 2nd
  assert.strictEqual(insertSlot(row, 130, 60), 1);       // left half of the second
  assert.strictEqual(insertSlot(row, 400, 60), 3);       // beyond the last: after it
  assert.strictEqual(insertSlot([], 5, 5), 0);
  const two = [r(0, 0), r(104, 0), r(0, 140), r(104, 140)];   // a wrapped strip
  assert.strictEqual(insertSlot(two, 10, 200), 2);       // second row, left: before the third
  assert.strictEqual(insertSlot(two, 300, 200), 4);      // second row, far right: after the last
});

test('buildSections orders a ranked role by rank, unranked ones after by file name, and reports ranked', () => {
  const s = buildSections(cats, [rec('pose', 1), rec('pose', 2, 2), rec('pose', 3, 1), rec('other', 2), rec('other', 1)]);
  assert.deepStrictEqual(s[0].recs.map((x) => x.id.slice(-1)), ['3', '2', '1']);
  assert.strictEqual(s[0].ranked, true);
  assert.deepStrictEqual(s[1].recs.map((x) => x.file), ['other-01.png', 'other-02.png']);     // nobody ranked: file order as before
  assert.strictEqual(s[1].ranked, false);
  assert.strictEqual(isRanked({ rank: 1 }), true);
  assert.strictEqual(isRanked({ rank: 0.5 }), false);
  assert.strictEqual(isRanked({}), false);
  assert.ok(byRank({ rank: 1, file: 'z' }, { file: 'a' }) < 0);
});

test('app.js wires pointer drag, the grip, the order route, feature detection and the keyboard', () => {
  const a = read('app.js');
  assert.match(a, /const rankable = !!t\.rankable && !ro;/);
  assert.match(a, /aria-label="Drag to rank"/);
  assert.match(a, /addEventListener\('pointerdown'/);
  assert.match(a, /addEventListener\('pointermove', move\)/);
  assert.match(a, /addEventListener\('pointerup', finish\)/);
  assert.match(a, /setPointerCapture/);
  assert.match(a, /const DRAG_START_PX = 6/);
  assert.match(a, /api\(`\$\{linkBase\(\)\}\/order`, \{method: 'PUT', body: \{role, ids\}\}\)/);
  assert.match(a, /if \(rankable\) wireRanking\(\);/);
  assert.match(a, /e\.altKey \|\| \(e\.key !== 'ArrowLeft' && e\.key !== 'ArrowRight'\)/);
});

test('an error shows a message and the strip is redrawn from the server (the old order comes back)', async () => {
  const a = read('app.js');
  const body = a.slice(a.indexOf('async function saveOrder'), a.indexOf('function wireRanking'));
  assert.match(body, /Could not save the order: /);
  assert.ok(body.indexOf('catch (err)') < body.indexOf('await showLinked(cur)'), 'showLinked runs after the catch, so success and failure both redraw from the server');
  
  // Manual spy for console.error to verify it's called with the expected message
  const originalConsoleError = console.error;
  let errorCalled = false;
  let errorArgs = [];
  
  console.error = function(...args) {
    errorCalled = true;
    errorArgs = args;
  };
  
  try {
    // Extract the function body (without the declaration)
    const fnBody = body.slice(body.indexOf('{') + 1, body.lastIndexOf('}'));
    
    // Create mock dependencies
    const mockApi = async () => { throw new Error('Network error'); };
    const mockLinkBase = () => '/api';
    const mockShowLinked = async () => {};
    const mockDocument = { querySelector: () => null };
    
    // Create and execute the saveOrder function
    const saveOrder = new Function('api', 'linkBase', 'showLinked', 'document', `
      return async function(role, ids, focusId) {
        ${fnBody}
      };
    `)(mockApi, mockLinkBase, mockShowLinked, mockDocument);
    
    // Call saveOrder and catch the error
    try {
      await saveOrder('test-role', ['id1', 'id2'], null);
    } catch (err) {
      // Expected error from the mock API
    }
    
    // Assert that console.error was called with the expected message
    assert.ok(errorCalled, 'console.error should have been called');
    assert.ok(errorArgs.length > 0, 'console.error should have been called with arguments');
    const errorMessage = errorArgs[0];
    assert.ok(typeof errorMessage === 'string', 'First argument should be a string');
    assert.match(errorMessage, /saveOrder failed/, 'Error message should contain "saveOrder failed"');
  } finally {
    // Restore original console.error
    console.error = originalConsoleError;
  }
});

test('saveOrder failure path: api rejects, console.error logs, linkmsg shows the error, showLinked redraws', async () => {
  const a = read('app.js');
  const body = a.slice(a.indexOf('async function saveOrder'), a.indexOf('function wireRanking'));
  
  // Counting stub for showLinked
  let showLinkedCount = 0;
  const mockShowLinked = async () => { showLinkedCount++; };
  
  // Recorder for console.error
  const originalConsoleError = console.error;
  let errorArgs = [];
  console.error = function(...args) { errorArgs = args; };
  
  // Mock DOM element for linkmsg
  let linkmsgText = '';
  const mockLinkmsg = {
    get textContent() { return linkmsgText; },
    set textContent(v) { linkmsgText = v; }
  };
  
  // Mock document methods
  const mockDocument = {
    getElementById: (id) => {
      if (id === 'linkmsg') return mockLinkmsg;
      return null;
    },
    querySelector: () => null
  };
  
  try {
    const fnBody = body.slice(body.indexOf('{') + 1, body.lastIndexOf('}'));
    const mockApi = async () => { throw new Error('boom'); };
    const mockLinkBase = () => '/api';
    
    const saveOrder = new Function('api', 'linkBase', 'showLinked', 'document', '$', 'cur', `
      return async function(role, ids, focusId) {
        ${fnBody}
      };
    `)(mockApi, mockLinkBase, mockShowLinked, mockDocument, (id) => mockDocument.getElementById(id), { slug: 'test-slug' });
    
    // saveOrder must resolve without throwing (no rethrow)
    await saveOrder('test-role', ['id1', 'id2'], 'focus-1');
    
    // showLinked was called once (redraws from server after failure)
    assert.strictEqual(showLinkedCount, 1, 'showLinked called once');
    
    // console.error received the error with role, ids, focusId
    assert.ok(errorArgs.length >= 3, 'console.error called with args');
    assert.strictEqual(errorArgs[0], 'saveOrder failed', 'first arg is "saveOrder failed"');
    assert.deepStrictEqual(errorArgs[1], { role: 'test-role', ids: ['id1', 'id2'], focusId: 'focus-1' }, 'second arg is context object');
    assert.ok(errorArgs[2] instanceof Error, 'third arg is the error');
    assert.strictEqual(errorArgs[2].message, 'boom', 'error message is "boom"');
    
    // linkmsg shows the error message
    assert.ok(linkmsgText.includes('Could not save the order: boom'), `linkmsg should contain error message, got: "${linkmsgText}"`);
  } finally {
    // Restore original console.error
    console.error = originalConsoleError;
  }
});

test('a drop outside the strip cancels, and a drop into another role is never saved', () => {
  const a = read('app.js');
  const body = a.slice(a.indexOf('function wireRanking'));
  assert.match(body, /if \(!inside\(ev\.clientX, ev\.clientY\)\) \{ slot = null;/);
  assert.match(body, /if \(!dragging \|\| slot === null \|\| ev\.type === 'pointercancel'\) return;/);
  assert.match(body, /saveOrder\(strip\.closest\('details'\)\.dataset\.role, moveItem\(ids, from, to\), fig\.dataset\.id\)/);
});

test('the grip is a 32px touch handle that stops the page scrolling only on itself; ranks show as numbers', () => {
  const c = read('style.css');
  assert.match(c, /\.grip\{[^}]*width:32px;height:32px[^}]*touch-action:none/);
  assert.match(c, /\.rnum\{/);
  assert.match(c, /figure\.best \.rnum\{/);
  assert.match(c, /\.dropmark\{/);
});
