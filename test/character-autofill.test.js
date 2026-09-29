'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-autofill-'));
process.env.SECOND_BRAIN_DIR = path.join(tmp, 'sb');
process.env.CHARACTERFORGE_DRAFTS_DIR = path.join(tmp, 'drafts');
process.env.CHARACTERFORGE_DIR = path.join(tmp, 'characters');
fs.mkdirSync(path.join(tmp, 'sb', 'Characters'), { recursive: true });
fs.mkdirSync(process.env.CHARACTERFORGE_DIR, { recursive: true });

const registry = require('agent-manager/src/task-source-registry.js');
const af = require('../am/character-autofill.js');
const none = () => false;
const note = (name, body) => fs.writeFileSync(path.join(tmp, 'sb', 'Characters', name), body);

note('Borin_Stonebeard.md', '# Borin Stonebeard\n\nA grumpy dwarf lighthouse keeper.\n\n## Keywords\n\n1boy, dwarf, braided beard\n');
note('Pippin.md', '# Pippin\n\n- **2026-08-25** Character concept. Gnome wizard, too cute to kill.\n');
note('brain-dump-sort.md', '# brain-dump-sort\n\n- 2026-09-05 a task note about sorting\n');           // not a character
note('Huge_Design_Doc.md', '# Doc\n\n## Keywords\n\n' + 'x'.repeat(7000));                           // too big: a document, not a sketch

const ids = () => af.listCandidates().map((c) => c.slug);

test('scanner picks character notes only (keywords heading or "Character concept"), not docs', () => {
  assert.deepStrictEqual(ids(), ['Borin_Stonebeard', 'Pippin']);
  assert.strictEqual(af.looksLikeCharacterNote('random prose'), false);
});

test('registers LOW priority with deterministic review and no majority vote', () => {
  registry.clearRegistry();
  af.register({ taskIdExistsInQueue: none });
  const s = registry.getRegisteredSource('character_autofill');
  assert.strictEqual(s.priority, 95);
  assert.strictEqual(typeof s.deterministicReviewValidate, 'function');
  assert.strictEqual(s.noAutoRetry, true);
});

test('chain: identity first, one step per character at a time, skips in-flight, advances on apply', () => {
  const t1 = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none });
  assert.strictEqual(t1.id, 'character-autofill-borin_stonebeard-identity');
  assert.strictEqual(t1.domain, 'character_content');
  assert.strictEqual(t1.source, 'character_autofill');
  assert.strictEqual(t1.promptContext.kind, 'section');
  assert.match(t1.promptContext.seed, /grumpy dwarf/);          // the author's note is the seed
  assert.ok(t1.promptContext.questions.some((q) => q.id === 'silhouette'));

  // Borin's identity is in flight -> the next candidate is offered instead
  const t2 = af.nextCharacterAutofillTask({ taskIdExistsInQueue: (id) => id === t1.id });
  assert.strictEqual(t2.id, 'character-autofill-pippin-identity');

  // apply identity for Borin -> the chain moves to appearance, seeing the earlier answers
  const out = af.applyCharacterAutofill({ task: { ...t1, implementResponse: '```json\n{"species":"Dwarf","role":"Keeper","bogus":"x"}\n```' } });
  assert.match(out.doneMarker, /Borin_Stonebeard\/identity/);
  const t3 = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none });
  assert.strictEqual(t3.id, 'character-autofill-borin_stonebeard-appearance');
  assert.deepStrictEqual(t3.promptContext.known, { species: 'Dwarf', role: 'Keeper' });
});

test('apply never overwrites an existing answer and records a failed step so the chain advances', () => {
  const draftFile = path.join(process.env.CHARACTERFORGE_DRAFTS_DIR, 'Borin_Stonebeard.json');
  const d = JSON.parse(fs.readFileSync(draftFile, 'utf8'));
  d.answers.role = 'HUMAN EDIT'; fs.writeFileSync(draftFile, JSON.stringify(d));
  const t = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }); // appearance
  const bad = af.applyCharacterAutofill({ task: { ...t, implementResponse: 'I cannot help' } });
  assert.strictEqual(bad.skipped, true);
  const after = JSON.parse(fs.readFileSync(draftFile, 'utf8'));
  assert.ok(after.done.includes('appearance'));
  assert.ok(after.errors.appearance);
  assert.strictEqual(after.answers.role, 'HUMAN EDIT');
  assert.strictEqual(af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }).id, 'character-autofill-borin_stonebeard-personality');
});

test('finishing every step marks the draft ready; ready/dismissed/existing characters are never re-drafted', () => {
  let guard = 0;
  for (;;) {
    const t = af.nextCharacterAutofillTask({ taskIdExistsInQueue: (id) => id.includes('pippin') });
    if (!t || t.id.includes('pippin') || guard++ > 30) break;
    const resp = t.promptContext.kind === 'section' ? JSON.stringify(Object.fromEntries(t.promptContext.questions.map((q) => [q.id, 'a']))) : 'x, y, z, ' + 'w'.repeat(300);
    af.applyCharacterAutofill({ task: { ...t, implementResponse: resp } });
  }
  const d = JSON.parse(fs.readFileSync(path.join(process.env.CHARACTERFORGE_DRAFTS_DIR, 'Borin_Stonebeard.json'), 'utf8'));
  assert.strictEqual(d.status, 'ready');
  assert.deepStrictEqual(d.done, af.STEPS);
  assert.ok(d.keywords && d.backstory);
  assert.ok(!af.STEPS.includes('dnd') && !af.STEPS.includes('continuity')); // optional sections never auto-drafted

  // ready is terminal for the scanner; Pippin is next; once she has a CF character she is covered too
  assert.strictEqual(af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }).id, 'character-autofill-pippin-identity');
  fs.writeFileSync(path.join(process.env.CHARACTERFORGE_DIR, 'Pippin.md'), '# Pippin');
  assert.strictEqual(af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }), null);
});
