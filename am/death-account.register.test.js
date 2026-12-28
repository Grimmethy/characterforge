'use strict';

// Tests for the character_death_account wiring. agent-manager is not resolvable in every
// checkout, so the test stubs its modules through Module._load. CharacterForge paths are read from
// env at load time, so they point at a fresh temp directory before any am/ module is required.

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const Module = require('module');

const root = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-death-account-'));
const charDir = path.join(root, 'characters');
const jobsDir = path.join(root, 'jobs');
const reqDir = path.join(jobsDir, 'death_account', 'requests');
fs.mkdirSync(charDir, { recursive: true });
fs.mkdirSync(reqDir, { recursive: true });
process.env.CHARACTERFORGE_DIR = charDir;
process.env.CHARACTERFORGE_JOBS_DIR = jobsDir;

const registered = [];
let captured = null;
const stubs = {
  'agent-manager/src/task-source-registry.js': { registerTaskSource: (name, cfg) => registered.push({ name, cfg }) },
  'agent-manager/src/task-sources.js': { taskIdExistsInQueue: () => false },
  'agent-manager/src/domain-apply-route.js': { registerDomainApply: (domain, fn) => { captured = fn; } },
};
const origLoad = Module._load;
Module._load = function (request, ...rest) {
  if (Object.prototype.hasOwnProperty.call(stubs, request)) return stubs[request];
  if (request.startsWith('agent-manager/')) return {};
  return origLoad.call(this, request, ...rest);
};

const da = require('./death-account.js');

function clearJobs() {
  for (const f of fs.readdirSync(reqDir)) fs.unlinkSync(path.join(reqDir, f));
}
function writeCharacter(slug, events) {
  fs.writeFileSync(path.join(charDir, slug + '.history.jsonl'), events.map((e) => JSON.stringify(e)).join('\n') + '\n');
}
function request(slug, id) {
  fs.writeFileSync(path.join(reqDir, id + '.json'), JSON.stringify({ slug, death_event_id: id }));
}
// Pull every task the source would file, marking each id as in-queue after it is returned.
function drain() {
  const seen = new Set();
  const ids = [];
  for (;;) {
    const t = da.nextDeathAccountTask({ taskIdExistsInQueue: (id) => seen.has(id) });
    if (!t) break;
    seen.add(t.id);
    ids.push(t.promptContext.deathEventId);
  }
  return ids;
}

test('register.js registers character_death_account exactly once', () => {
  require('../register.js');
  const n = registered.filter((r) => r.name === 'character_death_account').length;
  assert.strictEqual(n, 1);
});

test('two deaths on one slug, neither accounted, yield two tasks', () => {
  clearJobs();
  writeCharacter('ana', [
    { type: 'death', event_id: 'd1', payload: {} },
    { type: 'death', event_id: 'd2', payload: {} },
  ]);
  request('ana', 'd1');
  request('ana', 'd2');
  assert.deepStrictEqual(drain(), ['d1', 'd2']);
});

test('a death that already has its own death_account event yields no task; a later death still does', () => {
  clearJobs();
  writeCharacter('ana', [
    { type: 'death', event_id: 'd1', payload: {} },
    { type: 'death_account', payload: { death_event_id: 'd1', text: 'x' } },
    { type: 'death', event_id: 'd2', payload: {} },
  ]);
  request('ana', 'd1');
  request('ana', 'd2');
  assert.deepStrictEqual(drain(), ['d2']);
});

test('a death with its own account and no other request yields no task', () => {
  clearJobs();
  writeCharacter('ana', [
    { type: 'death', event_id: 'd1', payload: {} },
    { type: 'death_account', payload: { death_event_id: 'd1', text: 'x' } },
  ]);
  request('ana', 'd1');
  assert.deepStrictEqual(drain(), []);
});

test('the domain handler routes character_death_account to applyDeathAccount with { task }', () => {
  require('../register.js');
  assert.strictEqual(typeof captured, 'function');
  const task = { id: 't-death', source: 'character_death_account' };
  const orig = da.applyDeathAccount;
  const calls = [];
  da.applyDeathAccount = (arg) => { calls.push(arg); return 'death-result'; };
  try {
    assert.strictEqual(captured({ task }), 'death-result');
  } finally {
    da.applyDeathAccount = orig;
  }
  assert.strictEqual(calls.length, 1);
  assert.deepStrictEqual(calls[0], { task });
});

test('the domain handler does not route other sources to applyDeathAccount and throws for unknown ones', () => {
  require('../register.js');
  const orig = da.applyDeathAccount;
  let called = 0;
  da.applyDeathAccount = () => { called++; return 'x'; };
  try {
    assert.throws(() => captured({ task: { id: 't-other', source: 'not_a_real_source' } }), /unknown source/);
  } finally {
    da.applyDeathAccount = orig;
  }
  assert.strictEqual(called, 0);
});
