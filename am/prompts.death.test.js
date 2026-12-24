'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { planPrompt, implementPrompt, deathAccountPrompt } = require('./prompts.js');

const task = {
  promptContext: {
    sim_date: '2026-03-14',
    age: 41,
    cause: 'river crossing in flood',
    place: 'Millbrook ford',
    present: 'Ada Vance, two farmhands',
    backstory: 'A ferry-keeper who never learned to swim.',
  },
};

test('deathAccountPrompt exposes plan and implement as functions', () => {
  assert.equal(typeof deathAccountPrompt.plan, 'function');
  assert.equal(typeof deathAccountPrompt.implement, 'function');
});

test('deathAccountPrompt.implement carries the length rule, the no-invention rule and the payload fields', () => {
  const out = deathAccountPrompt.implement(task, 'PLAN TEXT');
  assert.ok(out.includes('2-4 sentences'), 'missing length rule');
  assert.ok(out.includes('invented'), 'missing no-invention rule');
  for (const field of ['sim_date', 'cause', 'place', 'present']) {
    assert.ok(out.includes(field), `missing payload field ${field}`);
  }
  assert.ok(out.includes('PLAN TEXT'), 'plan text not included');
});

test('deathAccountPrompt.plan reads the payload fields', () => {
  const out = deathAccountPrompt.plan(task);
  assert.ok(out.includes('Millbrook ford'));
  assert.ok(out.includes('river crossing in flood'));
});

const noBackstory = {
  promptContext: {
    sim_date: '2026-03-14',
    age: 41,
    cause: 'river crossing in flood',
    place: 'Millbrook ford',
    present: 'Ada Vance, two farmhands',
  },
};

const sparse = {
  promptContext: {
    sim_date: '2026-03-14',
    age: 41,
    cause: '',
    present: 'Ada Vance',
  },
};

test('deathAccountPrompt.plan carries the exact payload values and backstory', () => {
  const out = deathAccountPrompt.plan(task);
  assert.ok(out.includes('- sim_date: 2026-03-14'), 'missing sim_date value');
  assert.ok(out.includes('- age: 41'), 'missing age value');
  assert.ok(out.includes('- present: Ada Vance, two farmhands'), 'missing present value');
  assert.ok(out.includes(`Backstory: ${task.promptContext.backstory}`), 'backstory value not shown');
  assert.ok(!out.includes('Backstory: (none)'), 'backstory wrongly shown as (none)');
});

test('deathAccountPrompt.plan shows Backstory: (none) when no backstory is set', () => {
  const out = deathAccountPrompt.plan(noBackstory);
  assert.ok(out.includes('Backstory: (none)'), 'missing (none) backstory');
});

test('deathAccountPrompt.implement carries the exact payload values and backstory', () => {
  const out = deathAccountPrompt.implement(task, 'PLAN TEXT');
  assert.ok(out.includes('- sim_date: 2026-03-14'), 'missing sim_date value');
  assert.ok(out.includes('- age: 41'), 'missing age value');
  assert.ok(out.includes('- cause: river crossing in flood'), 'missing cause value');
  assert.ok(out.includes('- place: Millbrook ford'), 'missing place value');
  assert.ok(out.includes('- present: Ada Vance, two farmhands'), 'missing present value');
  assert.ok(out.includes(`Backstory: ${task.promptContext.backstory}`), 'backstory value not shown');
});

test('deathAccountPrompt.implement shows Backstory: (none) when no backstory is set', () => {
  const out = deathAccountPrompt.implement(noBackstory, 'PLAN TEXT');
  assert.ok(out.includes('Backstory: (none)'), 'missing (none) backstory');
});

test('deathAccountPrompt.implement with no promptContext does not throw and shows (none)', () => {
  let out;
  assert.doesNotThrow(() => {
    out = deathAccountPrompt.implement({}, 'PLAN TEXT');
  });
  assert.ok(out.includes('Backstory: (none)'), 'missing (none) backstory');
  assert.ok(out.includes('- cause: (unknown)'), 'missing (unknown) cause');
});

test('deathAccountPrompt renders empty or absent payload fields as (unknown)', () => {
  const out = deathAccountPrompt.implement(sparse, 'PLAN TEXT');
  assert.ok(out.includes('- cause: (unknown)'), 'empty cause not shown as (unknown)');
  assert.ok(out.includes('- place: (unknown)'), 'absent place not shown as (unknown)');
  assert.ok(out.includes('- present: Ada Vance'), 'present value lost');
});

test('planPrompt and implementPrompt are still exported as functions', () => {
  assert.equal(typeof planPrompt, 'function');
  assert.equal(typeof implementPrompt, 'function');
});
