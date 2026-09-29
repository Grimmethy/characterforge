'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

const jobsDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-jobs-'));
process.env.CHARACTERFORGE_JOBS_DIR = jobsDir;

const registry = require('agent-manager/src/task-source-registry.js');
const ci = require('../am/character-interview.js');
const { validateDraft } = require('../am/common.js');
const { planPrompt, implementPrompt } = require('../am/prompts.js');

function request(id, body) {
  fs.mkdirSync(path.join(jobsDir, 'requests'), { recursive: true });
  fs.writeFileSync(path.join(jobsDir, 'requests', `${id}.json`), JSON.stringify({ id, ...body }));
}
const none = () => false;
const sectionReq = { kind: 'section', seed: 'a dwarf', section: 'identity', section_title: 'Core identity',
  questions: [{ id: 'species', prompt: 'Species?' }, { id: 'role', prompt: 'Role?' }], known: { name: 'Borin' } };

test('registers a LOW and a PREMIUM source: deterministic review, no apply field', () => {
  registry.clearRegistry();
  ci.register({ taskIdExistsInQueue: none });
  const low = registry.getRegisteredSource('character_interview');
  const prem = registry.getRegisteredSource('character_interview_premium');
  assert.strictEqual(low.priority, 95);   // below every bulk source (wiki 90, hygiene 66-81)
  assert.strictEqual(prem.priority, 12);  // just under adhoc (10)
  for (const s of [low, prem]) {
    assert.strictEqual(s.noAutoRetry, true);
    assert.strictEqual(typeof s.deterministicReviewValidate, 'function'); // no majority vote
    assert.strictEqual(s.apply, undefined); // domain-intercepted
  }
});

test('a premium request is offered ONLY by the premium source, a plain one only by low', () => {
  request('20260102-000001-pppppp', { ...sectionReq, priority: 'premium' });
  request('20260102-000002-llllll', sectionReq); // no priority field: low
  const prem = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: none, tier: 'premium' });
  assert.strictEqual(prem.id, 'character-interview-20260102-000001-pppppp');
  assert.strictEqual(prem.source, 'character_interview_premium');
  const low = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: (id) => !id.includes('20260102-000002'), tier: 'low' });
  assert.strictEqual(low.id, 'character-interview-20260102-000002-llllll');
  assert.strictEqual(low.source, 'character_interview');
  for (const f of ['20260102-000001-pppppp', '20260102-000002-llllll']) fs.unlinkSync(path.join(jobsDir, 'requests', `${f}.json`));
});

test('deterministic validator accepts usable drafts and rejects unusable ones', () => {
  const sec = { promptContext: { kind: 'section', questions: [{ id: 'species' }] } };
  assert.strictEqual(validateDraft({ ...sec, implementResponse: '{"species":"Dwarf"}' }).ok, true);
  assert.strictEqual(validateDraft({ ...sec, implementResponse: '{"other":"x"}' }).ok, false);
  assert.strictEqual(validateDraft({ ...sec, implementResponse: 'no json here' }).ok, false);
  assert.strictEqual(validateDraft({ promptContext: { kind: 'keywords' }, implementResponse: '1boy, dwarf, beard' }).ok, true);
  assert.strictEqual(validateDraft({ promptContext: { kind: 'keywords' }, implementResponse: 'a dwarf' }).ok, false);
  assert.strictEqual(validateDraft({ promptContext: { kind: 'backstory' }, implementResponse: 'x'.repeat(250) }).ok, true);
  assert.strictEqual(validateDraft({ promptContext: { kind: 'backstory' }, implementResponse: 'too short' }).ok, false);
});

test('next() emits oldest unanswered request, skips answered and already-queued', () => {
  request('20260101-000001-aaaaaa', sectionReq);
  request('20260101-000002-bbbbbb', sectionReq);
  const t1 = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: none });
  assert.strictEqual(t1.id, 'character-interview-20260101-000001-aaaaaa');
  assert.strictEqual(t1.domain, 'character_content');
  assert.strictEqual(t1.source, 'character_interview');
  const t2 = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: (id) => id === t1.id });
  assert.strictEqual(t2.id, 'character-interview-20260101-000002-bbbbbb');
  ci.applyCharacterInterview({ task: { ...t1, implementResponse: '{"species":"Dwarf"}' } });
  assert.strictEqual(ci.nextCharacterInterviewTask({ taskIdExistsInQueue: (id) => id === t2.id }), null);
});

test('apply keeps only requested question ids and tolerates fences/prose', () => {
  request('20260101-000003-cccccc', sectionReq);
  const t = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: (id) => id.includes('000001') || id.includes('000002') });
  const out = ci.applyCharacterInterview({ task: { ...t, implementResponse: 'ok\n```json\n{"species":"Dwarf","role":" Keeper ","name":"X","bogus":"y"}\n```' } });
  assert.strictEqual(out.drafted, 2);
  const res = JSON.parse(fs.readFileSync(path.join(jobsDir, 'results', '20260101-000003-cccccc.json'), 'utf8'));
  assert.deepStrictEqual(res.drafts, { species: 'Dwarf', role: 'Keeper' });
  assert.strictEqual(res.status, 'done');
});

test('apply writes an error result (never nothing) on garbage, so the UI stops polling', () => {
  request('20260101-000004-dddddd', sectionReq);
  const t = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: (id) => !id.includes('000004') });
  const out = ci.applyCharacterInterview({ task: { ...t, implementResponse: 'I cannot help with that' } });
  assert.strictEqual(out.skipped, true);
  const res = JSON.parse(fs.readFileSync(path.join(jobsDir, 'results', '20260101-000004-dddddd.json'), 'utf8'));
  assert.strictEqual(res.status, 'error');
});

test('text kinds store the raw reply; empty reply is an error', () => {
  request('20260101-000005-eeeeee', { kind: 'keywords', name: 'Borin', known: { species: 'dwarf' } });
  const t = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: (id) => !id.includes('000005') });
  ci.applyCharacterInterview({ task: { ...t, implementResponse: '1boy, dwarf, (braided beard:1.2)' } });
  assert.strictEqual(JSON.parse(fs.readFileSync(path.join(jobsDir, 'results', '20260101-000005-eeeeee.json'), 'utf8')).text, '1boy, dwarf, (braided beard:1.2)');
  request('20260101-000006-ffffff', { kind: 'backstory', name: 'Borin', known: {} });
  const t2 = ci.nextCharacterInterviewTask({ taskIdExistsInQueue: (id) => !id.includes('000006') });
  assert.strictEqual(ci.applyCharacterInterview({ task: { ...t2, implementResponse: '  ' } }).skipped, true);
});

test('prompts name the questions, known answers and required output format', () => {
  const task = { promptContext: { kind: 'section', seed: 'a dwarf', sectionTitle: 'Core identity', questions: sectionReq.questions, known: { name: 'Borin' } } };
  const p = implementPrompt(task, 'PLAN TEXT');
  assert.match(p, /- species: Species\?/);
  assert.match(p, /- name: Borin/);
  assert.match(p, /ONLY one JSON object/);
  assert.match(planPrompt(task), /PLAN/);
  assert.match(implementPrompt({ promptContext: { kind: 'keywords', name: 'B', known: {} } }, ''), /comma-separated tag list/);
});

test('domainConfigured is fail-closed: true only when the active project defines character_content', () => {
  const common = require('../am/common.js');
  const domainsFile = path.join(jobsDir, 'task-domains.json');
  process.env.AGENT_MANAGER_REPO_ROOT = jobsDir;
  process.env.AGENT_MANAGER_DOMAINS_PATH = domainsFile;

  common.resetDomainCache();
  assert.strictEqual(common.domainConfigured('character_content', 0), false, 'no domains file at all');
  fs.writeFileSync(domainsFile, JSON.stringify({ default: {}, wiki_content: {} }));
  assert.strictEqual(common.domainConfigured('character_content', 0), false, 'domain missing');
  fs.writeFileSync(domainsFile, JSON.stringify({ default: {}, character_content: { workDirKind: 'repoRoot' } }));
  assert.strictEqual(common.domainConfigured('character_content', 0), true, 'domain defined');
  fs.writeFileSync(domainsFile, '{ not json');
  assert.strictEqual(common.domainConfigured('character_content', 0), false, 'unreadable file');
});

test('registered next() emits nothing while the domain is not configured', () => {
  const common = require('../am/common.js');
  process.env.AGENT_MANAGER_DOMAINS_PATH = path.join(jobsDir, 'missing-domains.json');
  common.resetDomainCache();
  request('20260103-000001-gggggg', sectionReq);
  registry.clearRegistry();
  ci.register({ taskIdExistsInQueue: none });
  assert.strictEqual(registry.getRegisteredSource('character_interview').next(), null);
  fs.writeFileSync(path.join(jobsDir, 'ok-domains.json'), JSON.stringify({ character_content: {} }));
  process.env.AGENT_MANAGER_DOMAINS_PATH = path.join(jobsDir, 'ok-domains.json');
  common.resetDomainCache();
  assert.ok(registry.getRegisteredSource('character_interview').next(), 'emits once the domain exists');
});
