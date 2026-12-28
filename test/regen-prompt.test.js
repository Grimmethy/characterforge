'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

const jobsDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-regen-'));
process.env.CHARACTERFORGE_JOBS_DIR = jobsDir;

const registry = require('agent-manager/src/task-source-registry.js');
const { getModelProfile, clearModelProfileRegistry: clearModelProfiles } = require('agent-manager/src/model-profile-registry.js');
const rp = require('../am/regen-prompt.js');

const base = path.join(jobsDir, 'regen');
const none = () => false;
const roster = [{ slug: 'Bourgeois_pig', name: 'Bourgeois', species: 'pig', hook: 'a plump landlord', keywords: '(anthropomorphic pig:1.3), pig snout' }];
function request(id, extra = {}) {
  fs.mkdirSync(path.join(base, 'requests'), { recursive: true });
  fs.writeFileSync(path.join(base, 'requests', `${id}.json`), JSON.stringify({ id, image: '/tmp/x.png', hint: 'h', name: 'Pig', roster, ...extra }));
}
const put = (dir, id, body) => { fs.mkdirSync(path.join(base, dir), { recursive: true }); fs.writeFileSync(path.join(base, dir, `${id}.json`), JSON.stringify(body)); };
const read = (dir, id) => JSON.parse(fs.readFileSync(path.join(base, dir, `${id}.json`), 'utf8'));
const proposal = { match: 'Bourgeois_pig', confidence: 0.8, reason: 'same coat', name: 'Bourgeois', species: 'Pig',
  species_phrase: '(anthropomorphic pig:1.3)', outfit: 'brown frock coat', prompt: '(anthropomorphic pig:1.3), pig snout, brown frock coat, watercolor illustration', negative: 'text' };

function registeredWith(env) {
  for (const k of ['CHARACTERFORGE_VISION_MODEL', 'CHARACTERFORGE_WRITER_MODEL']) delete process.env[k];
  Object.assign(process.env, env);
  registry.clearRegistry();
  clearModelProfiles();
  rp.register({ taskIdExistsInQueue: none });
  return [registry.getRegisteredSource('character_sprite_describe'), registry.getRegisteredSource('character_regen_prompt')];
}

test('registers two interactive-priority sources with deterministic review', () => {
  const [d, w] = registeredWith({});
  for (const s of [d, w]) {
    assert.strictEqual(s.priority, 1);            // interactive: a person is waiting; must beat background sources (arch_* run at 2-5 here)
    assert.strictEqual(s.noAutoRetry, true);
    assert.strictEqual(s.strictOutputOnly, true);
    assert.strictEqual(typeof s.deterministicReviewValidate, 'function');
  }
});

test('by default both steps use the resident model: no model profile, so no swap', () => {
  const [d, w] = registeredWith({});
  assert.strictEqual(d.modelProfile, undefined);
  assert.strictEqual(w.modelProfile, undefined);
  assert.strictEqual(getModelProfile('character-vision'), undefined);
});

test('a configured model gets its own profile (and only that step)', () => {
  const [d, w] = registeredWith({ CHARACTERFORGE_WRITER_MODEL: 'writer:test' });
  assert.strictEqual(d.modelProfile, undefined);
  assert.strictEqual(w.modelProfile, 'character-writer');
  assert.strictEqual(getModelProfile('character-writer').model, 'writer:test');
  assert.strictEqual(getModelProfile('character-writer').think, false);
  const [d2] = registeredWith({ CHARACTERFORGE_VISION_MODEL: 'vision:test' });
  assert.strictEqual(d2.modelProfile, 'character-vision');
});

test('describe task carries the picture; the writer task waits for the description', () => {
  request('20260102-000001-aaaaaa');
  const d = rp.nextDescribeTask({ taskIdExistsInQueue: none });
  assert.strictEqual(d.id, 'character-sprite-describe-20260102-000001-aaaaaa');
  assert.deepStrictEqual(d.promptContext.imagePaths, ['/tmp/x.png']);
  assert.strictEqual(rp.nextWriteTask({ taskIdExistsInQueue: none }), null);
  assert.strictEqual(rp.nextDescribeTask({ taskIdExistsInQueue: (id) => id.includes('aaaaaa') }), null);   // already queued
  put('describe', '20260102-000001-aaaaaa', { status: 'done', description: 'x'.repeat(80) });
  assert.strictEqual(rp.nextDescribeTask({ taskIdExistsInQueue: none }), null);
  const w = rp.nextWriteTask({ taskIdExistsInQueue: none });
  assert.strictEqual(w.id, 'character-regen-prompt-20260102-000001-aaaaaa');
  assert.strictEqual(w.promptContext.roster[0].slug, 'Bourgeois_pig');
  put('results', '20260102-000001-aaaaaa', { status: 'done' });
  assert.strictEqual(rp.nextWriteTask({ taskIdExistsInQueue: none }), null);
});

test('the writer prompt shows the roster and the description and asks for JSON', () => {
  const t = { source: 'character_regen_prompt', promptContext: { description: 'a pig in a brown coat', hint: 'keep the pot', roster } };
  const p = rp.writeImplement(t, 'plan');
  for (const bit of ['Bourgeois_pig | Bourgeois | pig', 'a pig in a brown coat', 'keep the pot', 'ONLY one JSON object']) assert.ok(p.includes(bit), bit);
});

test('a proposal is normalized: unknown slug -> no match, clamped confidence, usable prompt required', () => {
  const n = rp.normalizeProposal({ ...proposal, match: 'Made_Up', confidence: 7 }, roster);
  assert.strictEqual(n.match, null);
  assert.strictEqual(n.confidence, 1);
  assert.strictEqual(n.species, 'pig');
  assert.strictEqual(rp.normalizeProposal({ ...proposal, match: 'null' }, roster).match, null);
  assert.strictEqual(rp.normalizeProposal({ ...proposal, prompt: 'pig' }, roster), null);
  assert.strictEqual(rp.normalizeProposal(null, roster), null);
});

test('validate: description length, and a writer reply that parses', () => {
  assert.strictEqual(rp.validate({ source: 'character_sprite_describe', implementResponse: 'short' }).ok, false);
  assert.strictEqual(rp.validate({ source: 'character_sprite_describe', implementResponse: 'y'.repeat(100) }).ok, true);
  const t = (r) => ({ source: 'character_regen_prompt', implementResponse: r, promptContext: { roster } });
  assert.strictEqual(rp.validate(t('```json\n' + JSON.stringify(proposal) + '\n```')).ok, true);
  assert.strictEqual(rp.validate(t('no json here')).ok, false);
});

test('apply writes the describe file, then the result; failures write an error so the UI stops polling', () => {
  const id = '20260102-000009-zzzzzz';
  const dt = { source: 'character_sprite_describe', implementResponse: 'z'.repeat(90), promptContext: { requestId: id } };
  rp.applyRegen({ task: dt });
  assert.strictEqual(read('describe', id).status, 'done');
  const wt = { source: 'character_regen_prompt', implementResponse: JSON.stringify(proposal), promptContext: { requestId: id, description: 'd', roster } };
  rp.applyRegen({ task: wt });
  const res = read('results', id);
  assert.strictEqual(res.status, 'done');
  assert.strictEqual(res.proposal.match, 'Bourgeois_pig');
  const bad = '20260102-000010-bbbbbb';
  const r = rp.applyRegen({ task: { source: 'character_sprite_describe', implementResponse: 'no', promptContext: { requestId: bad } } });
  assert.ok(r.skipped);
  assert.strictEqual(read('results', bad).status, 'error');
});

// --- replays of the live 2026-10-16 run (pigs-vs-goat) ------------------------------------------------------------------------
const liveRoster = [
  { slug: 'Peasant_A_goat', name: 'Peasant A', species: 'goat', hook: 'a thin farmhand', keywords: '(anthropomorphic goat:1.3)' },
  { slug: 'Bourgeois_pig', name: 'Bourgeois', species: 'pig', hook: 'a plump landlord', keywords: '(anthropomorphic pig:1.3)' },
  { slug: 'Cindy', name: 'Cindy', species: 'human', hook: 'a girl', keywords: '1girl' },
];

test('a negative never removes what the prompt asks for: the goat\'s horns, a watercolor sprite\'s style', () => {
  const goat = rp.cleanNegative('(anthropomorphic goat:1.3), (large curled spiral ram horns:1.3), white fur, tunic',
    'human hands, large horns, spiral horns, muscular, watercolor, photorealistic, 3d render', 'A watercolor goat with horns');
  assert.deepStrictEqual(goat.dropped, ['large horns', 'spiral horns', 'watercolor']);
  assert.strictEqual(goat.negative, 'human hands, muscular, photorealistic, 3d render');
});

test('"no X" and "without X" are dropped: the generator cannot read negation (\"no snout\" removes snouts)', () => {
  const r = rp.cleanNegative('(anthropomorphic pig:1.3), pig snout, pig ears', 'human, no snout, no pig ears, without tail, extra limbs, missing limbs');
  assert.deepStrictEqual(r.dropped, ['no snout', 'no pig ears', 'without tail']);
  assert.strictEqual(r.negative, 'human, extra limbs, missing limbs');
});

test('a generic fault is kept even when its words appear in the prompt ("extra limbs" vs "long limbs")', () => {
  const r = rp.cleanNegative('slim, long limbs, long arms', 'extra limbs, deformed');
  assert.strictEqual(r.negative, 'extra limbs, deformed');
  assert.deepStrictEqual(r.dropped, []);
});

test('the sprite\'s own style is dropped from the negative when only the DESCRIPTION names it', () => {
  const r = rp.cleanNegative('pig, vest, illustrative style, flat shading', 'watercolor, bleeding edges, text', 'A loose watercolor painting of a pig.');
  assert.deepStrictEqual(r.dropped, ['watercolor']);
  assert.strictEqual(r.negative, 'bleeding edges, text');
});

test('a species outside the roster is flagged and its confidence capped (the "hare" that was a pig with a goat across him)', () => {
  const p = rp.normalizeProposal({ ...proposal, species: 'rabbit', confidence: 0.95, match: null,
    prompt: '(anthropomorphic rabbit:1.3), rabbit ears, newsboy cap, waistcoat' }, liveRoster, 'a pink lanky rabbit');
  assert.ok(p.confidence <= 0.4);
  assert.match(p.species_warning, /species not in the roster: check the sprite \(got "rabbit"; roster: goat, pig, human\)/);
  assert.match(p.reason, /^same coat\. Warning: species not in the roster: check the sprite/);
});

test('a SceneForge species hint that differs from the chosen species is flagged and caps confidence; no hint changes nothing', () => {
  const base = { ...proposal, species: 'pig', confidence: 0.9 };
  const none = rp.normalizeProposal(base, liveRoster, '');
  assert.strictEqual(none.confidence, 0.9);
  assert.strictEqual(none.species_warning, null);
  const mismatch = rp.normalizeProposal(base, liveRoster, '', 'goat');
  assert.ok(mismatch.confidence <= 0.4);
  assert.match(mismatch.species_warning, /species differs from SceneForge hint: goat/);
  const same = rp.normalizeProposal(base, liveRoster, '', 'pig');
  assert.strictEqual(same.species_warning, null);
});

test('a malformed SceneForge hint is ignored and flagged, not thrown', () => {
  const p = rp.normalizeProposal({ ...proposal, species: 'pig', confidence: 0.9 }, liveRoster, '', { bad: true });
  assert.strictEqual(p.confidence, 0.9);
  assert.match(p.species_warning, /SceneForge species hint ignored/);
});

test('an empty roster flags the species and never passes silently at high confidence', () => {
  const p = rp.normalizeProposal({ ...proposal, species: 'pig', confidence: 0.95 }, [], 'desc');
  assert.ok(p.confidence <= 0.4);
  assert.match(p.species_warning, /species roster unavailable: check the sprite/);
});

test('a roster species passes cleanly, compound words included ("goat-like creature")', () => {
  assert.strictEqual(rp.checkSpecies('pig', liveRoster), null);
  assert.strictEqual(rp.checkSpecies('', liveRoster), null);
  assert.strictEqual(rp.checkSpecies('goat-like creature', liveRoster), null);
  assert.match(rp.checkSpecies('rabbit', []), /species roster unavailable: check the sprite/);
  const p = rp.normalizeProposal({ ...proposal, species: 'pig', confidence: 0.8 }, liveRoster);
  assert.strictEqual(p.confidence, 0.8);
  assert.strictEqual(p.species_warning, null);
});

test('a hint that matches the species, or an empty species, is never flagged', () => {
  const same = rp.normalizeProposal({ ...proposal, species: 'pig-like', confidence: 0.9 }, liveRoster, '', 'pig');
  assert.strictEqual(same.species_warning, null);
  assert.strictEqual(same.confidence, 0.9);
  const empty = rp.normalizeProposal({ ...proposal, species: '', confidence: 0.9 }, liveRoster, '', 'goat');
  assert.strictEqual(empty.species_warning, null);
  assert.strictEqual(empty.confidence, 0.9);
});

test('normalizeProposal returns the cleaned negative and what it dropped; the prompt changes only by "solo"', () => {
  const p = rp.normalizeProposal({ ...proposal, negative: 'human, no pig ears, text, pig snout' }, liveRoster);
  assert.strictEqual(p.negative, 'human, text, multiple characters');
  assert.deepStrictEqual(p.dropped_negatives, ['no pig ears', 'pig snout']);
  assert.strictEqual(p.prompt, proposal.prompt.split(', ').slice(0, 2).concat(['solo'], proposal.prompt.split(', ').slice(2)).join(', '));
  assert.deepStrictEqual(p.removed_prompt_tags, []);
});

test('a sprite is ONE character: tags that announce a second figure are removed, solo and the negative are always there (live sprite 4)', () => {
  const live = '(anthropomorphic pig:1.3), pig snout, pig ears, slim, wide open grin, olive flat cap, leather waistcoat, teal trousers, '
    + 'second figure at his legs: (anthropomorphic goat:1.2), cream fur, curved horns, green vest, slumped draped across the pig\'s lower legs, '
    + 'two characters, painterly digital illustration, muted earth tones';
  const r = rp.soloTags(live, 'text, watermark, human');
  assert.deepStrictEqual(r.removed, ['second figure at his legs: (anthropomorphic goat:1.2)', "slumped draped across the pig's lower legs", 'two characters']);
  assert.ok(r.prompt.split(', ').includes('solo'));
  assert.ok(!/second figure|two characters|draped/.test(r.prompt));
  assert.ok(r.prompt.includes('olive flat cap'));                       // the pig's own tags survive
  assert.strictEqual(r.negative, 'text, watermark, human, multiple characters');
});

test('solo is not added twice, and "multiple characters" is not added twice; "one other" style tags are untouched', () => {
  const r = rp.soloTags('(anthropomorphic goat:1.3), (solo:1.1), 1other, horns', 'text, Multiple Characters');
  assert.strictEqual((r.prompt.match(/solo/g) || []).length, 1);
  assert.strictEqual(r.negative, 'text, Multiple Characters');
  assert.deepStrictEqual(r.removed, []);
});

test('the writer prompt states the negative rules and the finishing style', () => {
  const t = { source: 'character_regen_prompt', promptContext: { description: 'd', hint: '', roster: liveRoster } };
  const text = rp.writeImplement(t, 'plan');
  for (const bit of ['never list anything the description mentions', 'never write "no X"', 'never negate "watercolor"', 'ONE character sprite', 'Never describe the other figure', 'watercolor illustration, muted colors']) {
    assert.ok(text.includes(bit), bit);
  }
});
