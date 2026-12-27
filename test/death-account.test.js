'use strict';

const { test, beforeEach } = require('node:test');
const assert = require('node:assert/strict');
const EventEmitter = require('events');
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');

// Temp folders, set before the module loads (common.js reads these env vars at load).
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-death-account-'));
const JOBS = path.join(TMP, 'jobs');
const CHARS = path.join(TMP, 'characters');
process.env.CHARACTERFORGE_JOBS_DIR = JOBS;
process.env.CHARACTERFORGE_DIR = CHARS;
process.on('exit', () => fs.rmSync(TMP, { recursive: true, force: true }));

const { nextDeathAccountTask, applyDeathAccount, validateAccount, deathIndex } = require('../am/death-account.js');

const none = () => false;

const death = (id) => ({
  event_id: id, sim_date: '1204-05-09', type: 'death', version: 1,
  payload: { sim_date: '1204-05-09', age: 41, cause: 'fever', place: 'Ashford', present: [], account: null },
});

const account = (id, deathId) => ({
  event_id: id, sim_date: '1204-05-09', type: 'death_account', version: 1,
  payload: { sim_date: '1204-05-09', death_event_id: deathId, account: 'A story.' },
});

function writeHistory(slug, events) {
  fs.mkdirSync(CHARS, { recursive: true });
  fs.writeFileSync(path.join(CHARS, slug + '.history.jsonl'), events.map((e) => JSON.stringify(e) + '\n').join(''));
}

function writeRequest(slug, deathId) {
  const dir = path.join(JOBS, 'death_account', 'requests');
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, deathId + '.json'),
    JSON.stringify({ id: deathId, slug, death_event_id: deathId, created: '2026-12-24T00:00:00Z' }));
}

beforeEach(() => {
  fs.rmSync(JOBS, { recursive: true, force: true });
  fs.rmSync(CHARS, { recursive: true, force: true });
  fs.mkdirSync(CHARS, { recursive: true });
});

test('a new death on a slug that already has a death_account event is still emitted', () => {
  writeHistory('Mira', [death('d1'), account('a1', 'd1'), death('d2')]);
  writeRequest('Mira', 'd2');
  const task = nextDeathAccountTask({ taskIdExistsInQueue: none });
  assert.ok(task);
  assert.equal(task.promptContext.deathEventId, 'd2');
  assert.equal(task.promptContext.slug, 'Mira');
});

test('a death whose own deathEventId already has a death_account event is skipped', () => {
  writeHistory('Mira', [death('d1'), account('a1', 'd1')]);
  writeRequest('Mira', 'd1');
  assert.equal(nextDeathAccountTask({ taskIdExistsInQueue: none }), null);
});

test('validate rejects empty and over-600-character text and trims the rest', () => {
  assert.equal(validateAccount('').ok, false);
  assert.equal(validateAccount('   ').ok, false);
  assert.equal(validateAccount('a'.repeat(601)).ok, false);
  assert.equal(validateAccount('a'.repeat(600)).ok, true);
  assert.equal(validateAccount('  hi  ').text, 'hi');
});

test('apply returns retry on a stubbed http connection error', async () => {
  writeHistory('Mira', [death('d1')]);
  const original = http.request;
  http.request = () => {
    const req = new EventEmitter();
    req.end = () => process.nextTick(() => req.emit('error', new Error('connect ECONNREFUSED')));
    return req;
  };
  try {
    const result = await applyDeathAccount({
      task: { implementResponse: 'A story.', promptContext: { slug: 'Mira', deathEventId: 'd1' } },
    });
    assert.equal(result.status, 'retry');
  } finally {
    http.request = original;
  }
});

test('a death not in the history log gives index 0 and apply does not store it', async () => {
  writeHistory('Mira', [death('d1')]);
  assert.equal(deathIndex('Mira', 'dX'), 0);
  const original = http.request;
  let called = false;
  http.request = () => { called = true; throw new Error('http must not be called'); };
  try {
    const result = await applyDeathAccount({
      task: { implementResponse: 'A story.', promptContext: { slug: 'Mira', deathEventId: 'dX' } },
    });
    assert.equal(result.status, 'retry');
    assert.equal(called, false);
  } finally {
    http.request = original;
  }
});
