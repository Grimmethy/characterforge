'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');

// Point the module's directories at a generated temp folder before it loads (common.js reads them at load).
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'cf-death-account-'));
process.env.CHARACTERFORGE_JOBS_DIR = path.join(tmp, 'jobs');
process.env.CHARACTERFORGE_DIR = path.join(tmp, 'characters');
const da = require('./death-account.js');

const reqDir = path.join(tmp, 'jobs', 'death_account', 'requests');
const charDir = path.join(tmp, 'characters');

function reset() {
  fs.rmSync(path.join(tmp, 'jobs'), { recursive: true, force: true });
  fs.rmSync(charDir, { recursive: true, force: true });
}

function setup(slug, events, requests) {
  fs.mkdirSync(reqDir, { recursive: true });
  fs.mkdirSync(charDir, { recursive: true });
  fs.writeFileSync(path.join(charDir, slug + '.history.jsonl'), events.map((e) => JSON.stringify(e)).join('\n') + '\n');
  for (const r of requests) {
    fs.writeFileSync(path.join(reqDir, r.death_event_id + '.json'), JSON.stringify({ slug, death_event_id: r.death_event_id }));
  }
}

const death = (id) => ({ event_id: id, type: 'death', payload: { cause: 'flood', place: 'ford' } });
const account = (id, deathId) => ({ event_id: id, type: 'death_account', payload: { death_event_id: deathId, text: 'x' } });

test('two deaths on one slug with different deathEventIds both yield tasks', () => {
  reset();
  setup('ada_vance', [death('d1'), death('d2')], [{ death_event_id: 'd1' }, { death_event_id: 'd2' }]);
  const first = da.nextDeathAccountTask({ taskIdExistsInQueue: () => false });
  assert.equal(first.promptContext.deathEventId, 'd1');
  const second = da.nextDeathAccountTask({ taskIdExistsInQueue: (id) => id === first.id });
  assert.equal(second.promptContext.deathEventId, 'd2');
  assert.notEqual(first.id, second.id);
});

test('a death that already has a death_account event yields no task and records one skip', () => {
  reset();
  setup('bo_ruin', [death('s1'), account('a1', 's1'), death('s2')], [{ death_event_id: 's1' }, { death_event_id: 's2' }]);
  const t = da.nextDeathAccountTask({ taskIdExistsInQueue: () => false });
  assert.equal(t.promptContext.deathEventId, 's2', 'a later death on the same slug must still get a task');
  const again = da.nextDeathAccountTask({ taskIdExistsInQueue: (id) => id === t.id });
  assert.equal(again, null);
  const skips = da.skippedDeaths().filter((s) => s.deathEventId === 's1');
  assert.equal(skips.length, 1);
  assert.equal(skips[0].slug, 'bo_ruin');
});

test('validateAccount rejects empty and over-long text and trims good text', () => {
  assert.equal(da.validateAccount('   ').ok, false);
  assert.equal(da.validateAccount('a'.repeat(da.MAX_TEXT_CHARS + 1)).ok, false);
  const ok = da.validateAccount('  The ford took her.  ');
  assert.equal(ok.ok, true);
  assert.equal(ok.text, 'The ford took her.');
});

test('deathIndex is the 1-based position among death events', () => {
  reset();
  setup('ada_vance', [death('e1'), death('e2')], []);
  assert.equal(da.deathIndex('ada_vance', 'e2'), 2);
  assert.equal(da.deathIndex('ada_vance', 'nope'), 0);
});

test('register.js registers the character_death_account key exactly once (source-text check)', () => {
  const src = fs.readFileSync(path.join(__dirname, '..', 'register.js'), 'utf8');
  const hits = src.split("registerTaskSource('character_death_account'").length - 1;
  assert.equal(hits, 1);
  assert.equal(src.includes('deathAccount.SOURCE'), false);
});
