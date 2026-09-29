'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-autofill-'));
process.env.CHARACTERFORGE_DRAFTS_DIR = path.join(tmp, 'drafts');
process.env.CHARACTERFORGE_DIR = path.join(tmp, 'characters');
fs.mkdirSync(process.env.CHARACTERFORGE_DIR, { recursive: true });

const registry = require('agent-manager/src/task-source-registry.js');
const af = require('../am/character-autofill.js');
const none = () => false;

// Same shape server/core/store.py writes: JSON frontmatter + ## Keywords / ## Backstory.
function writeChar(slug, meta, { keywords = '', backstory = '' } = {}) {
  fs.writeFileSync(path.join(process.env.CHARACTERFORGE_DIR, `${slug}.md`),
    `---\n${JSON.stringify(meta, null, 2)}\n---\n# ${meta.name}\n\n## Keywords\n\n${keywords}\n\n## Backstory\n\n${backstory}\n`);
}
const draftFile = (slug) => path.join(process.env.CHARACTERFORGE_DRAFTS_DIR, `${slug}.json`);

writeChar('Borin', { name: 'Borin', answers: { name: 'Borin', hook: 'grumpy dwarf keeper' }, autofill: true }, { keywords: '1boy, dwarf' });
writeChar('Handmade', { name: 'Handmade', answers: { name: 'Handmade' }, autofill: false });   // not opted in
fs.writeFileSync(path.join(process.env.CHARACTERFORGE_DIR, 'Legacy.md'), '---\nname: Old yaml\nautofill: true\n---\n# x\n'); // old YAML frontmatter

test('only characters that opted in (autofill: true) with parseable frontmatter are candidates', () => {
  assert.deepStrictEqual(af.listCandidates().map((c) => c.slug), ['Borin']);
  const c = af.readCharacter(path.join(process.env.CHARACTERFORGE_DIR, 'Borin.md'));
  assert.strictEqual(c.keywords, '1boy, dwarf');
  assert.strictEqual(c.answers.hook, 'grumpy dwarf keeper');
});

test('registers LOW priority with deterministic review and no majority vote', () => {
  registry.clearRegistry();
  af.register({ taskIdExistsInQueue: none });
  const s = registry.getRegisteredSource('character_autofill');
  assert.strictEqual(s.priority, 95);
  assert.strictEqual(typeof s.deterministicReviewValidate, 'function');
  assert.strictEqual(s.noAutoRetry, true);
});

test('a section counts as blank only when NONE of its questions is answered', () => {
  const c = af.readCharacter(path.join(process.env.CHARACTERFORGE_DIR, 'Borin.md'));
  const needed = af.neededSteps(c, null);
  assert.ok(!needed.includes('identity'), 'identity has name+hook, so it is not blank');
  assert.ok(!needed.includes('keywords'), 'keywords already present');
  assert.ok(needed.includes('appearance') && needed.includes('backstory'));
  assert.ok(!needed.includes('dnd') && !needed.includes('continuity')); // optional sections never auto-drafted
});

test('chain starts at the first BLANK step, seeds from the character, and advances on apply', () => {
  const t1 = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none });
  assert.strictEqual(t1.id, 'character-autofill-borin-appearance');
  assert.strictEqual(t1.domain, 'character_content');
  assert.strictEqual(t1.source, 'character_autofill');
  assert.strictEqual(t1.promptContext.kind, 'section');
  assert.match(t1.promptContext.seed, /grumpy dwarf keeper/);          // hook + keywords seed (no source note)
  assert.deepStrictEqual(t1.promptContext.known, { name: 'Borin', hook: 'grumpy dwarf keeper' });
  assert.strictEqual(af.nextCharacterAutofillTask({ taskIdExistsInQueue: (id) => id === t1.id }), null); // in flight

  const out = af.applyCharacterAutofill({ task: { ...t1, implementResponse: '```json\n{"build":"Stocky","clothing":"Oilskins","bogus":"x"}\n```' } });
  assert.match(out.doneMarker, /Borin\/appearance/);
  const t2 = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none });
  assert.strictEqual(t2.id, 'character-autofill-borin-personality');
  assert.strictEqual(t2.promptContext.known.build, 'Stocky');           // sees earlier drafted answers
  assert.strictEqual(JSON.parse(fs.readFileSync(draftFile('Borin'), 'utf8')).answers.bogus, undefined);
});

test('apply never overwrites, and a failed step is recorded so the chain advances', () => {
  const d = JSON.parse(fs.readFileSync(draftFile('Borin'), 'utf8'));
  d.answers.build = 'HUMAN EDIT'; fs.writeFileSync(draftFile('Borin'), JSON.stringify(d));
  const t = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }); // personality
  const bad = af.applyCharacterAutofill({ task: { ...t, implementResponse: 'I cannot help' } });
  assert.strictEqual(bad.skipped, true);
  const after = JSON.parse(fs.readFileSync(draftFile('Borin'), 'utf8'));
  assert.ok(after.done.includes('personality') && after.errors.personality);
  assert.strictEqual(after.answers.build, 'HUMAN EDIT');
  assert.strictEqual(af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }).id, 'character-autofill-borin-background');
});

test('finishing every needed step marks the draft ready; ready/dismissed drafts are never redone', () => {
  let guard = 0;
  for (;;) {
    const t = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none });
    if (!t || guard++ > 30) break;
    const resp = t.promptContext.kind === 'section'
      ? JSON.stringify(Object.fromEntries(t.promptContext.questions.map((q) => [q.id, 'a'])))
      : 'x, y, z, ' + 'w'.repeat(300);
    af.applyCharacterAutofill({ task: { ...t, implementResponse: resp } });
  }
  const d = JSON.parse(fs.readFileSync(draftFile('Borin'), 'utf8'));
  assert.strictEqual(d.status, 'ready');
  assert.ok(d.backstory && !d.done.includes('identity') && !d.done.includes('keywords')); // never redrafted what existed
  assert.strictEqual(af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }), null);
});

test('a hand edit between steps is respected, and a chain that drafts nothing is dismissed, not "ready"', () => {
  writeChar('Blank', { name: 'Blank', answers: { name: 'Blank' }, autofill: true }, { keywords: 'k', backstory: 'b'.repeat(10) });
  // fill every non-identity section by hand except appearance -> only appearance is needed
  const { SECTIONS } = require('../am/common.js');
  const answers = { name: 'Blank' };
  for (const s of SECTIONS.filter((x) => !x.optional && x.id !== 'appearance')) answers[s.questions[0].id] = 'hand';
  writeChar('Blank', { name: 'Blank', answers, autofill: true }, { keywords: 'k', backstory: 'b' });
  const t = af.nextCharacterAutofillTask({ taskIdExistsInQueue: none });
  assert.strictEqual(t.id, 'character-autofill-blank-appearance');
  af.applyCharacterAutofill({ task: { ...t, implementResponse: 'nope' } });   // produced nothing
  assert.strictEqual(JSON.parse(fs.readFileSync(draftFile('Blank'), 'utf8')).status, 'dismissed');
  assert.strictEqual(af.nextCharacterAutofillTask({ taskIdExistsInQueue: none }), null);
});
