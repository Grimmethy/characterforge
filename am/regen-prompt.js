'use strict';

// character_sprite_describe + character_regen_prompt: the two steps that turn a SPRITE PICTURE into a redraw prompt
// and a "which character is this" decision (server/core/regen.py files the requests under jobs/regen/).
//
//   1. character_sprite_describe  promptContext.imagePaths -> agent-manager shows the picture to a vision-capable model;
//                                 its reply is a neutral description.
//   2. character_regen_prompt     a model reads that description + the character roster and replies with one JSON object.
// Both use the pipeline's own RESIDENT model unless data/regen.json (or the env) names another: the resident qwen3.8 is
// vision-capable, and every other model costs a full unload/load (70-110 s from this box's spinning disk) each way. A
// model profile is only registered for a step that has a model configured.
//
// Interactive (a person is waiting at a button in SceneForge), so both run at the interactive priority (1: ahead of the
// busiest background sources), not the low background tier. Review is deterministic. Nothing here calls a model: agent-manager's workers do.

const fs = require('fs');
const path = require('path');
const { registerTaskSource } = require('agent-manager/src/task-source-registry.js');
const { registerModelProfile } = require('agent-manager/src/model-profile-registry.js');
const {
  JOBS_DIR, ROOT, PRIORITY_INTERACTIVE, readJson, writeJsonAtomic, parseJsonObject, domainConfigured,
} = require('./common.js');

const DOMAIN = 'character_content';
const SOURCE_DESCRIBE = 'character_sprite_describe';
const SOURCE_WRITE = 'character_regen_prompt';
const PROFILE_VISION = 'character-vision';
const PROFILE_WRITER = 'character-writer';

const dirs = () => {
  const base = path.join(JOBS_DIR, 'regen');
  return { req: path.join(base, 'requests'), desc: path.join(base, 'describe'), res: path.join(base, 'results') };
};
const describeId = (rid) => `character-sprite-describe-${rid}`.toLowerCase();
const writeId = (rid) => `character-regen-prompt-${rid}`.toLowerCase();

function models() {
  const cfg = readJson(path.join(ROOT, 'data', 'regen.json')) || {};
  return {
    vision: process.env.CHARACTERFORGE_VISION_MODEL || cfg.vision_model,
    writer: process.env.CHARACTERFORGE_WRITER_MODEL || cfg.writer_model,
  };
}

function requests() {
  const { req } = dirs();
  let files;
  try { files = fs.readdirSync(req).filter((f) => f.endsWith('.json')).sort(); } catch { return []; }
  return files.map((f) => readJson(path.join(req, f))).filter((r) => r && r.id);
}

function nextDescribeTask({ taskIdExistsInQueue }) {
  const { desc, res } = dirs();
  for (const r of requests()) {
    if (fs.existsSync(path.join(res, `${r.id}.json`)) || fs.existsSync(path.join(desc, `${r.id}.json`))) continue;
    if (taskIdExistsInQueue(describeId(r.id))) continue;
    return {
      id: describeId(r.id), domain: DOMAIN, source: SOURCE_DESCRIBE,
      title: `Describe a sprite${r.name ? `: ${r.name}` : ''}`,
      promptContext: { requestId: r.id, imagePaths: [r.image], hint: r.hint || '', spriteName: r.name || '' },
    };
  }
  return null;
}

function nextWriteTask({ taskIdExistsInQueue }) {
  const { desc, res } = dirs();
  for (const r of requests()) {
    if (fs.existsSync(path.join(res, `${r.id}.json`))) continue;
    const d = readJson(path.join(desc, `${r.id}.json`));
    if (!d || d.status !== 'done' || !d.description) continue;
    if (taskIdExistsInQueue(writeId(r.id))) continue;
    return {
      id: writeId(r.id), domain: DOMAIN, source: SOURCE_WRITE,
      title: `Write a regeneration prompt${r.name ? `: ${r.name}` : ''}`,
      promptContext: { requestId: r.id, description: d.description, hint: r.hint || '', spriteName: r.name || '', roster: r.roster || [] },
    };
  }
  return null;
}

// --- prompts -----------------------------------------------------------------------------------------------------

function describePlan() {
  return 'Plan in 2 lines how you will describe the character in this picture for an illustrator who must redraw them faithfully. Do not write the description yet.';
}

function describeImplement(task) {
  const ctx = task.promptContext || {};
  return [
    'Look at the character in the picture and describe them for an illustrator who has to redraw them faithfully.',
    'Neutral and factual, as plain lines: species and body type; build; face, hair, fur or skin colours; EVERY garment and accessory with its colour and material; anything held or carried; pose; expression; the art style and palette.',
    'Describe only what is visible. Do not guess a name or a backstory. If part of the figure is missing, cut off or damaged, say so plainly.',
    ctx.hint ? `Note from the user: ${ctx.hint}` : '',
    'Reply with the description only, no preamble.',
  ].filter(Boolean).join('\n');
}

function rosterBlock(roster) {
  return (roster || []).map((c) => `- ${c.slug} | ${c.name} | ${c.species} | ${c.hook} | keywords: ${c.keywords}`).join('\n') || '(none)';
}

function writePlan(task) {
  return ['Plan in 3 lines: which existing character (if any) this description is, and the species and outfit words the redraw prompt must keep. Do not write the final answer yet.', '', `Description:\n${task.promptContext.description}`].join('\n');
}

function writeImplement(task, planText) {
  const ctx = task.promptContext || {};
  return [
    'A sprite picture of a character was described below. Do two things.',
    '1. Decide whether it is one of the EXISTING characters. Match on species AND the signature look (outfit, colours, build), not on pose. If it is a different outfit of an existing character, still match it. If nothing fits, match is null.',
    '2. Write the prompt used to redraw the whole character with an image generator (Danbooru-style tag list, comma separated). Lead with the species and count tags, weighted, for example "(anthropomorphic pig:1.3), pig snout, pig ears", then body, face, hair, every garment with colours, held props, expression, and finish with "watercolor illustration, muted colors". When you match a character, reuse the species words from its keywords. Never drop the species: a prompt without it turns the animal into a human.',
    '',
    `Description:\n${ctx.description}`,
    ctx.hint ? `\nNote from the user: ${ctx.hint}` : '',
    '',
    'Existing characters (slug | name | species | hook | keywords):',
    rosterBlock(ctx.roster),
    '',
    'PLAN:', planText || '(none)', '',
    'Reply with ONLY one JSON object, no prose, no code fence, with exactly these keys:',
    '{"match": "<slug from the list or null>", "confidence": <0 to 1>, "reason": "<one sentence>", "name": "<character name; the matched one, or a short new one>", "species": "<one word>", "species_phrase": "<the weighted species tags>", "outfit": "<2-4 word label for what they are wearing>", "prompt": "<the full redraw tag list>", "negative": "<tags to avoid, comma separated>"}',
  ].filter((l) => l !== null).join('\n');
}

// --- validation + apply ------------------------------------------------------------------------------------------

function normalizeProposal(obj, roster) {
  if (!obj || typeof obj !== 'object') return null;
  const slugs = new Set((roster || []).map((c) => c.slug));
  const str = (v) => String(v == null ? '' : v).trim();
  const prompt = str(obj.prompt);
  if (prompt.length < 20 || !prompt.includes(',')) return null;
  let match = obj.match == null || str(obj.match).toLowerCase() === 'null' ? null : str(obj.match);
  if (match && !slugs.has(match)) match = null;      // a made-up slug is no match
  let confidence = Number(obj.confidence);
  if (!Number.isFinite(confidence)) confidence = 0;
  return {
    match, confidence: Math.min(1, Math.max(0, confidence)), reason: str(obj.reason), name: str(obj.name),
    species: str(obj.species).toLowerCase(), species_phrase: str(obj.species_phrase), outfit: str(obj.outfit),
    prompt, negative: str(obj.negative),
  };
}

function validate(task) {
  const resp = String(task.implementResponse || '').trim();
  if (task.source === SOURCE_DESCRIBE) {
    return resp.length >= 60 ? { ok: true } : { ok: false, reason: `description too short (${resp.length} chars)` };
  }
  return normalizeProposal(parseJsonObject(resp), (task.promptContext || {}).roster)
    ? { ok: true } : { ok: false, reason: 'reply is not a JSON object with a usable comma-separated "prompt"' };
}

function writeFile(dir, rid, body) {
  writeJsonAtomic(path.join(dir, `${rid}.json`), { id: rid, finished: new Date().toISOString(), ...body });
}

function applyRegen({ task }) {
  const ctx = task.promptContext || {};
  const { desc, res } = dirs();
  const resp = String(task.implementResponse || '').trim();
  if (task.source === SOURCE_DESCRIBE) {
    if (resp.length < 60) {
      writeFile(desc, ctx.requestId, { status: 'error', error: 'the vision model returned no usable description' });
      writeFile(res, ctx.requestId, { status: 'error', error: 'the vision model returned no usable description' });
      return { skipped: true, reason: `${ctx.requestId}: empty description` };
    }
    writeFile(desc, ctx.requestId, { status: 'done', description: resp });
    return { file: path.join(desc, `${ctx.requestId}.json`), chars: resp.length };
  }
  const proposal = normalizeProposal(parseJsonObject(resp), ctx.roster);
  if (!proposal) {
    writeFile(res, ctx.requestId, { status: 'error', error: 'the writer reply held no usable prompt' });
    return { skipped: true, reason: `${ctx.requestId}: no usable proposal` };
  }
  writeFile(res, ctx.requestId, { status: 'done', proposal, description: ctx.description });
  return { file: path.join(res, `${ctx.requestId}.json`), matched: proposal.match };
}

function register({ taskIdExistsInQueue }) {
  const m = models();
  const profileFor = (name, model) => {
    if (!model) return undefined;            // empty = the resident model, no swap
    try { registerModelProfile(name, { backend: 'local', model, think: false }); } catch { /* already registered in this process */ }
    return name;
  };
  const common = { priority: PRIORITY_INTERACTIVE, deterministicReviewValidate: validate, noAutoRetry: true, strictOutputOnly: true };
  registerTaskSource(SOURCE_DESCRIBE, {
    ...common, modelProfile: profileFor(PROFILE_VISION, m.vision), buildPlanPrompt: describePlan, buildImplementPrompt: describeImplement,
    next: () => (domainConfigured() ? nextDescribeTask({ taskIdExistsInQueue }) : null),
  });
  registerTaskSource(SOURCE_WRITE, {
    ...common, modelProfile: profileFor(PROFILE_WRITER, m.writer), buildPlanPrompt: writePlan, buildImplementPrompt: writeImplement,
    next: () => (domainConfigured() ? nextWriteTask({ taskIdExistsInQueue }) : null),
  });
}

module.exports = {
  register, applyRegen, nextDescribeTask, nextWriteTask, normalizeProposal, validate, describeImplement, writeImplement,
  DOMAIN, SOURCE_DESCRIBE, SOURCE_WRITE, PROFILE_VISION, PROFILE_WRITER,
};
