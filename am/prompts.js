'use strict';

// buildPlanPrompt / buildImplementPrompt for the character_interview source, as plain
// string joins (core's lib/prompt-assembly.js is not part of the PLUGIN_API.md surface;
// same choice wikiforge/content-pipeline/prompts.js makes).
//
// The plan pass is deliberately tiny: the interview is a single narrow drafting call, so
// the plan only has to name the approach. The real output is the implement response,
// which am/apply.js parses.

const RULES = [
  'Be concise: 1-3 sentences per answer, in the author\'s tone.',
  'Stay consistent with everything under "Already decided"; never contradict it.',
  'Invent concrete specifics rather than hedging or asking questions back.',
  'Do not repeat the question text in the answer.',
];

function knownBlock(known) {
  const lines = Object.entries(known || {}).filter(([, v]) => String(v).trim()).map(([k, v]) => `- ${k}: ${v}`);
  return lines.length ? lines.join('\n') : '(nothing yet)';
}

function context(ctx) {
  const seedLine = `${ctx.seedLabel || 'Seed idea'}: ${ctx.seed}`;
  if (ctx.kind === 'section') {
    return [
      seedLine,
      '',
      'Already decided:',
      knownBlock(ctx.known),
      '',
      `Section: ${ctx.sectionTitle}`,
      'Questions to answer:',
      ...ctx.questions.map((q) => `- ${q.id}: ${q.prompt}`),
    ].join('\n');
  }
  // keywords / backstory: derive from the answers; autofill also carries the author's own note.
  const lines = [`Character: ${ctx.name || '(unnamed)'}`];
  if (ctx.seed) lines.push(seedLine);
  lines.push('Notes:', knownBlock(ctx.known));
  return lines.join('\n');
}

function planPrompt(task) {
  const ctx = task.promptContext;
  const what = ctx.kind === 'section' ? 'drafting answers to a character-design questionnaire section'
    : ctx.kind === 'keywords' ? 'converting appearance notes into a Danbooru-style tag list'
    : 'writing a narrative backstory';
  return [
    `You are scoping one small creative task: ${what}. Write a 2-3 line PLAN naming the tone and the key traits to keep consistent. Do not write the final answer yet.`,
    '',
    context(ctx),
  ].join('\n');
}

function implementPrompt(task, planText) {
  const ctx = task.promptContext;
  let format;
  if (ctx.kind === 'section') {
    format = ['Reply with ONLY one JSON object mapping each question id above to its answer string. No prose, no code fence.', ...RULES.map((r) => `- ${r}`)];
  } else if (ctx.kind === 'keywords') {
    format = ['Reply with ONLY a comma-separated tag list: lead with count/species tags (e.g. 1girl, anthro), then traits, clothing, props, palette. Use (tag:1.2) weights sparingly for the defining features. No prose.'];
  } else {
    format = ['Reply with ONLY a 3-5 paragraph third-person backstory weaving together origin, formative event, relationships, motivations, flaws and secrets. Do not contradict the notes or add conflicting facts. No headings.'];
  }
  return [context(ctx), '', 'PLAN:', planText || '(none)', '', ...format].join('\n');
}

// Death-account pair (step 1 of 5). Built here, not yet wired; nothing calls it until step 2.
const DEATH_FIELDS = ['sim_date', 'age', 'cause', 'place', 'present'];

function deathBlock(ctx) {
  return DEATH_FIELDS.map((f) => `- ${f}: ${ctx[f] === undefined || ctx[f] === '' ? '(unknown)' : ctx[f]}`).join('\n');
}

const deathAccountPrompt = {
  plan(task) {
    const ctx = task.promptContext || {};
    return [
      'You are scoping one short in-world account of a death. Write a 2-3 line PLAN naming which death payload facts (sim_date, age, cause, place, present) the account will use, and state that nothing outside the payload and backstory may be added. Do not write the final account yet.',
      '',
      'Death payload:',
      deathBlock(ctx),
      `Backstory: ${ctx.backstory || '(none)'}`,
    ].join('\n');
  },
  implement(task, planText) {
    const ctx = task.promptContext || {};
    return [
      'Write an in-world account of the death of 2-4 sentences, as the world around the character would record it.',
      'Ground every sentence only in the death payload and backstory below. Nothing may be invented: no extra names, causes, places, times, or people.',
      '',
      'Death payload:',
      deathBlock(ctx),
      `Backstory: ${ctx.backstory || '(none)'}`,
      '',
      'PLAN:',
      planText || '(none)',
      '',
      'Reply with ONLY the account as plain prose: 2-4 sentences, no JSON, no headings, no code fence.',
    ].join('\n');
  },
};

module.exports = { planPrompt, implementPrompt, deathAccountPrompt };
