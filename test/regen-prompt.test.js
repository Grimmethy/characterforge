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
