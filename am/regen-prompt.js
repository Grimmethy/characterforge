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
  return files.map((f) => {
    try { return readJson(path.join(req, f)); } catch (e) { console.error(`[regen-prompt] skipping corrupt request ${f}: ${e.message}`); return null; }
  }).filter((r) => r && r.id);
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
    let d;
    try { d = readJson(path.join(desc, `${r.id}.json`)); } catch (e) { console.error(`[regen-prompt] skipping corrupt description for ${r.id}: ${e.message}`); continue; }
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
    '2. Write the prompt used to redraw the whole character with an image generator (Danbooru-style tag list, comma separated). Lead with the species and count tags, weighted, for example "(anthropomorphic pig:1.3), pig snout, pig ears", then body, face, hair, every garment with colours, held props, expression, and finish with "watercolor illustration, muted colors" (use another art style only if the description names one). When you match a character, reuse the species words from its keywords. Never drop the species: a prompt without it turns the animal into a human.',
    '3. Write the NEGATIVE list of things the image generator should avoid. Rules, because a negative that names something the character HAS removes it from the picture: (a) never list anything the description mentions: not the species, not its horns, ears, tail or other anatomy, not a garment or prop, not the art style or medium (never negate "watercolor" for a watercolor sprite); (b) never write "no X" or "without X": the generator cannot read negation, so "no snout" REMOVES snouts: list the bare thing to avoid or leave it out; (c) good negatives are generic faults and wrong species: "text, watermark, blurry, extra limbs, deformed, multiple characters, cropped" and the species this character is NOT (a pig sprite may avoid "human, goat").',
    'The result is ONE character sprite. If the picture also shows another figure (overlapping, draped across, behind or beside the main one, even of another species), write the prompt for the MAIN figure only: the most complete, upright one, or the one the user\'s note names. Add "solo" to the prompt and "multiple characters, two characters" to the negative. Never describe the other figure in the prompt: not its species, its horns, its clothes, or "second figure". If the main figure is cut off or damaged, still write the prompt for one complete character.',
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

// A negative that names something the prompt asks for removes it from the picture (a live run: the goat's negative said "large
// horns, spiral horns", another said "watercolor" for a watercolor sprite), and the generator cannot read "no X" ("no snout" removes
// snouts). The writer is told so, but a model drifts, so this enforces it: drop a negative tag whose words are all in the prompt, and
// any tag that starts with a negation word. Returns {negative, dropped}.
const NEG_STOP = new Set(['a', 'an', 'the', 'of', 'and', 'with', 'in', 'on', 'to', 'very', 'too']);
const wordsOf = (t) => String(t).toLowerCase().replace(/[()]/g, ' ').replace(/:[0-9.]+/g, ' ').split(/[^a-z0-9]+/).filter((w) => w && !NEG_STOP.has(w));
// Art-style words are checked against the description too: the sprite IS painted in that style whether or not the prompt repeats it.
const STYLE_WORDS = new Set(['watercolor', 'watercolour', 'gouache', 'painterly', 'brushwork', 'sketch', 'sketchy', 'ink', 'pencil', 'illustration']);
function cleanNegative(prompt, negative, description) {
  const promptWords = new Set(wordsOf(prompt));
  const descWords = new Set(wordsOf(description || ''));
  const kept = []; const dropped = [];
  for (const raw of String(negative || '').split(',')) {
    const tag = raw.trim();
    if (!tag) continue;
    const ws = wordsOf(tag);
    const negated = /^(no|not|without)\b/i.test(tag);
    const inPrompt = ws.length > 0 && ws.every((w) => promptWords.has(w));
    const sprStyle = ws.some((w) => STYLE_WORDS.has(w) && (promptWords.has(w) || descWords.has(w)));
    if (negated || inPrompt || sprStyle) dropped.push(tag); else kept.push(tag);
  }
  return { negative: kept.join(', '), dropped };
}

// Species the roster knows (pig, goat, human, gnome...). A species outside it is more likely a misreading of a damaged sprite than a
// real new species (a live run read a pig with a goat lying across him as "a hare"): flag it and cap the confidence.
function checkSpecies(species, roster) {
  const vocab = [...new Set((roster || []).map((c) => String(c.species || '').toLowerCase().trim()).filter(Boolean))];
  if (!vocab.length) return 'species roster unavailable: check the sprite';
  if (!species) return null;
  return vocab.some((v) => species.includes(v)) ? null : `species not in the roster: check the sprite (got "${species}"; roster: ${vocab.join(', ')})`;
}

// A sprite is ONE character. The first live run's pig-with-a-goat-across-him got "second figure at his legs: (anthropomorphic goat:1.2),
// two characters" in its prompt, so the redraw would have drawn the goat again. Enforced here as well as in the writer prompt:
// tags that announce a second figure are removed, "solo" is always there, "multiple characters" is always in the negative.
const SECOND_FIGURE = /\b(two|2|three|multiple|second|another|other|extra)\s+(characters?|figures?|people|persons?|creatures?)\b|^\s*(second|other)\s+figure|\bdraped (across|over)\b/i;
function soloTags(prompt, negative) {
  const tags = String(prompt).split(',').map((t) => t.trim()).filter(Boolean);
  const kept = tags.filter((t) => !SECOND_FIGURE.test(t));
  const removed = tags.filter((t) => SECOND_FIGURE.test(t));
  if (!kept.some((t) => /^\(?solo\b/i.test(t))) kept.splice(Math.min(kept.length, 2), 0, 'solo');
  const neg = String(negative).split(',').map((t) => t.trim()).filter(Boolean);
  if (!neg.some((t) => /^multiple characters$/i.test(t))) neg.push('multiple characters');
  return { prompt: kept.join(', '), negative: neg.join(', '), removed };
}

// A SceneForge species hint is optional. A string that differs from the chosen species is flagged and caps confidence;
// a malformed hint is ignored and flagged, never thrown.
function hintFlag(species, expectedSpecies) {
  if (expectedSpecies == null || String(expectedSpecies).trim() === '') return null;
  const hint = typeof expectedSpecies === 'string' ? expectedSpecies.toLowerCase().trim() : '';
  if (!/^[a-z][a-z -]{1,30}$/.test(hint)) return { malformed: true, text: 'SceneForge species hint ignored (malformed): check the sprite' };
  if (!species || species.includes(hint) || hint.includes(species)) return null;
  return { malformed: false, text: `species differs from SceneForge hint: ${hint}` };
}

function normalizeProposal(obj, roster, description, expectedSpecies) {
  if (!obj || typeof obj !== 'object') return null;
  const slugs = new Set((roster || []).map((c) => c.slug));
  const str = (v) => String(v == null ? '' : v).trim();
  const prompt = str(obj.prompt);
  if (prompt.length < 20 || !prompt.includes(',')) return null;
  let match = obj.match == null || str(obj.match).toLowerCase() === 'null' ? null : str(obj.match);
  if (match && !slugs.has(match)) match = null;      // a made-up slug is no match
  let confidence = Number(obj.confidence);
  if (!Number.isFinite(confidence)) confidence = 0;
  const species = str(obj.species).toLowerCase();
  const hint = hintFlag(species, expectedSpecies);
  const rosterFlag = checkSpecies(species, roster);
  const warnings = [rosterFlag, hint && hint.text].filter(Boolean);
  const warning = warnings.length ? warnings.join('; ') : null;
  const capped = !!rosterFlag || !!(hint && !hint.malformed);
  const solo = soloTags(prompt, str(obj.negative));
  const neg = cleanNegative(solo.prompt, solo.negative, description);
  confidence = Math.min(1, Math.max(0, confidence));
  if (capped) confidence = Math.min(confidence, 0.4);
  return {
    match, confidence, reason: [str(obj.reason).replace(/([^.!?])$/, '$1.'), warning ? `Warning: ${warning}.` : ''].filter(Boolean).join(' '), name: str(obj.name),
    species, species_phrase: str(obj.species_phrase), outfit: str(obj.outfit),
    prompt: solo.prompt, negative: neg.negative, dropped_negatives: neg.dropped, removed_prompt_tags: solo.removed, species_warning: warning,
  };
}

function validate(task) {
  const resp = String(task.implementResponse || '').trim();
  if (task.source === SOURCE_DESCRIBE) {
    return resp.length >= 60 ? { ok: true } : { ok: false, reason: `description too short (${resp.length} chars)` };
  }
  const tc = task.promptContext || {};
  return normalizeProposal(parseJsonObject(resp), tc.roster, tc.description, tc.expectedSpecies)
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
  const proposal = normalizeProposal(parseJsonObject(resp), ctx.roster, ctx.description, ctx.expectedSpecies);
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
  register, applyRegen, nextDescribeTask, nextWriteTask, normalizeProposal, cleanNegative, checkSpecies, soloTags, validate, describeImplement, writeImplement,
  DOMAIN, SOURCE_DESCRIBE, SOURCE_WRITE, PROFILE_VISION, PROFILE_WRITER,
};
