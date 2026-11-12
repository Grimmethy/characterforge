'use strict';

// Send to PromptForge from the linked-images area: the plus card for empty slots, the hand-off navigation, and the wiring (web/linked-sections.js, web/app.js).

const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { buildSections, handoffTarget, emptySlots } = require('../web/linked-sections.js');

const read = (f) => fs.readFileSync(path.join(__dirname, '..', 'web', f), 'utf8');
const cats = [{ id: 'pose', label: 'Pose' }, { id: 'outfit', label: 'Outfit' }];
const rec = (role, i) => ({ id: `${role}${i}`, role, file: `${role}-${i}.png` });

test('each section reports how many slots are empty; a full one reports 0', () => {
  const recs = [rec('pose', 1), rec('pose', 2), ...Array.from({ length: 10 }, (_, i) => rec('outfit', i))];
  const [pose, outfit] = buildSections(cats, recs, 10);
  assert.strictEqual(pose.missing, 8);
  assert.strictEqual(outfit.missing, 0);
  assert.strictEqual(outfit.full, true);
});

test('an empty role has all slots missing; the cap is honoured', () => {
  assert.strictEqual(buildSections(cats, [], 10)[0].missing, 10);
  assert.strictEqual(buildSections(cats, [rec('pose', 1)], 4)[0].missing, 3);
});

test('over the cap never goes negative', () => {
  assert.strictEqual(buildSections(cats, Array.from({ length: 12 }, (_, i) => rec('pose', i)), 10)[0].missing, 0);
});

test('emptySlots: blank cards per role, 0 at 10, never negative, only for the asked roles', () => {
  const recs = [...Array.from({ length: 3 }, (_, i) => rec('pose', i)), ...Array.from({ length: 10 }, (_, i) => rec('outfit', i)), ...Array.from({ length: 11 }, (_, i) => rec('other', i))];
  assert.deepStrictEqual(emptySlots(recs, ['pose', 'outfit', 'other', 'action'], 10), { pose: 7, outfit: 0, other: 0, action: 10 });
  assert.deepStrictEqual(emptySlots([], ['pose'], 4), { pose: 4 });
});

test('framed in the dashboard: ask the dashboard to switch tab and carry the hand-off id', () => {
  const t = handoffTarget({ id: 'abc123def456', pf_port: 7430 }, true, 'localhost');
  assert.deepStrictEqual(t, { kind: 'message', message: { type: 'forge-navigate', tab: 'promptforge', handoff: 'abc123def456' } });
});

test('standalone: navigate to PromptForge on the same host and its own port', () => {
  const t = handoffTarget({ id: 'abc123def456', pf_port: 7431 }, false, 'grimm');
  assert.deepStrictEqual(t, { kind: 'url', url: 'http://grimm:7431/?handoff=abc123def456' });
  assert.strictEqual(handoffTarget({ id: 'abc123def456' }, false).url, 'http://localhost:7430/?handoff=abc123def456');
});

test('an unusable id gives no navigation (no script or path can ride in the id)', () => {
  for (const bad of [null, {}, { id: '' }, { id: 'a b' }, { id: '../x/yyyy' }, { id: 'x' }, { id: '<script>' }]) assert.strictEqual(handoffTarget(bad, true), null);
});

test('wiring: plus cards and the button call the two send routes, samples get no plus card, the card is not a figure', () => {
  const app = read('app.js'), html = read('index.html');
  assert.match(app, /slots\/\$\{encodeURIComponent\(b\.dataset\.plus\)\}\/send-to-promptforge/);
  assert.match(app, /images\/\$\{encodeURIComponent\(\$\('linkform'\)\.dataset\.id\)\}\/send-to-promptforge/);
  assert.match(app, /ro \|\| !s\.missing \? '' : `<button type="button" class="plusCard"/);
  assert.doesNotMatch(app, /<figure[^>]*plusCard/);
  assert.match(app, /window\.parent\.postMessage\(go\.message, '\*'\)/);
  assert.match(app, /aria-label="Add a picture for \$\{esc\(s\.label\)\}: open PromptForge with matching keywords"/);
  assert.match(app, /<svg class="plusCircle"/);
  assert.match(html, /id="linkSend"[^>]*>🎨 Send to PromptForge</);
});
