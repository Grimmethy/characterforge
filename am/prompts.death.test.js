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

test('planPrompt and implementPrompt are still exported as functions', () => {
  assert.equal(typeof planPrompt, 'function');
  assert.equal(typeof implementPrompt, 'function');
});
