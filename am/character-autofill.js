'use strict';

// character_autofill: AUTO mode. Finds characters that were started elsewhere (a Second
// Brain `Characters/*.md` note, whether it began as a brain dump or was hand-written) and
// fills in the blanks of the full CharacterForge question set, one narrow task per step:
//
//   identity -> appearance -> ... -> production -> keywords -> backstory
//
// Each step is its own task and sees every earlier answer, so later sections stay
// consistent with earlier ones (narrow turns, never one giant call). Steps are chained: step
// N is only offered once step N-1 has been applied. Optional sections (D&D, living-character
// hooks) are never auto-drafted.
//
// The output is a PROPOSAL, never canon: it accumulates in drafts/<slug>.json (git-ignored)
// and a human accepts or dismisses it in the CharacterForge UI. This source never writes to
// the vault or into characters/ (brain-dump-derived work stays human-gated).
//
// Low priority, like every CharacterForge source; deterministic review (no majority vote).

const fs = require('fs');
const path = require('path');
const { registerTaskSource } = require('agent-manager/src/task-source-registry.js');
const { planPrompt, implementPrompt } = require('./prompts.js');
const {
  DRAFTS_DIR, CHARACTERS_DIR, SAMPLES_DIR, SECOND_BRAIN_DIR, PRIORITY_LOW, SECTIONS,
  readJson, writeJsonAtomic, parseJsonObject, filterDrafts, slugify, validateDraft,
} = require('./common.js');

const DOMAIN = 'character_content';
const SOURCE = 'character_autofill';

// Notes larger than this are documents (design notes, research), not a character sketch.
const MAX_NOTE_CHARS = 6000;

const STEPS = [...SECTIONS.filter((s) => !s.optional).map((s) => s.id), 'keywords', 'backstory'];
const sectionById = (id) => SECTIONS.find((s) => s.id === id);

// A character note: has a `## Keywords` heading (the PromptForge sheet shape) or says
// "Character concept" (the brain-dump sorter's label for one).
function looksLikeCharacterNote(text) {
  return /^#{1,6}\s*keywords?\s*$/im.test(text) || /character concept/i.test(text);
}

function listCandidates() {
  const dir = path.join(SECOND_BRAIN_DIR, 'Characters');
  let files;
  try { files = fs.readdirSync(dir).filter((f) => f.endsWith('.md')).sort(); } catch { return []; }
  const out = [];
  for (const f of files) {
    let text;
    try { text = fs.readFileSync(path.join(dir, f), 'utf8'); } catch { continue; }
    if (text.length > MAX_NOTE_CHARS || !looksLikeCharacterNote(text)) continue;
    const slug = slugify(path.basename(f, '.md'));
    if (!slug) continue;
    const title = (/^#\s+(.+)$/m.exec(text) || [])[1];
    out.push({ slug, name: (title || slug.replace(/_/g, ' ')).trim(), file: path.join(dir, f), text });
  }
  return out;
}

// Already a CharacterForge character (user or sample), or already reviewed/dismissed.
function isCovered(slug, draft) {
  if (fs.existsSync(path.join(CHARACTERS_DIR, `${slug}.md`)) || fs.existsSync(path.join(SAMPLES_DIR, `${slug}.md`))) return true;
  return !!draft && ['ready', 'accepted', 'dismissed'].includes(draft.status);
}

function taskIdFor(slug, step) { return `character-autofill-${slug}-${step}`.toLowerCase(); }

function nextCharacterAutofillTask({ taskIdExistsInQueue }) {
  for (const c of listCandidates()) {
    const draft = readJson(path.join(DRAFTS_DIR, `${c.slug}.json`));
    if (isCovered(c.slug, draft)) continue;
    const done = (draft && draft.done) || [];
    const step = STEPS.find((s) => !done.includes(s));
    if (!step) continue;
    const id = taskIdFor(c.slug, step);
    if (taskIdExistsInQueue(id)) continue; // this character's next step is already in flight
    const sec = sectionById(step);
    return {
      id,
      domain: DOMAIN,
      source: SOURCE,
      title: sec ? `Autofill: draft "${sec.title}" for ${c.name}` : `Autofill: draft ${step} for ${c.name}`,
      promptContext: {
        requestId: c.slug, autofill: true, slug: c.slug, step,
        kind: sec ? 'section' : step,
        seed: c.text, seedLabel: 'Existing canon note (author-written; never contradict it)',
        name: (draft && draft.name) || c.name,
        section: sec ? sec.id : '', sectionTitle: sec ? sec.title : '',
        questions: sec ? sec.questions : [],
        known: (draft && draft.answers) || {},
        sourceNote: c.file,
      },
    };
  }
  return null;
}

// Merge one applied step into drafts/<slug>.json. ALWAYS records the step as done (with an
// error note if it produced nothing) so the chain advances and never re-files the same step.
function applyCharacterAutofill({ task }) {
  const ctx = task.promptContext;
  const file = path.join(DRAFTS_DIR, `${ctx.slug}.json`);
  const d = readJson(file) || {
    slug: ctx.slug, name: ctx.name, source_note: ctx.sourceNote,
    answers: {}, keywords: '', backstory: '', done: [], errors: {}, status: 'drafting',
  };
  const response = String(task.implementResponse || '').trim();
  let note = null;
  if (ctx.kind === 'section') {
    const got = filterDrafts(parseJsonObject(response), (ctx.questions || []).map((q) => q.id));
    if (Object.keys(got).length) {
      for (const [k, v] of Object.entries(got)) if (!String(d.answers[k] || '').trim()) d.answers[k] = v; // never overwrite
    } else note = 'no usable answers';
  } else if (response) {
    d[ctx.kind] = response;
  } else note = `empty ${ctx.kind} reply`;
  if (note) d.errors[ctx.step] = note;
  if (!d.done.includes(ctx.step)) d.done.push(ctx.step);
  d.status = STEPS.every((s) => d.done.includes(s)) ? 'ready' : 'drafting';
  d.updated = new Date().toISOString();
  writeJsonAtomic(file, d);
  if (note) return { skipped: true, reason: `${ctx.slug}/${ctx.step}: ${note}` };
  return { file, doneMarker: `autofill ${ctx.slug}/${ctx.step} -> ${file} (${d.status})` };
}

function register({ taskIdExistsInQueue }) {
  registerTaskSource(SOURCE, {
    priority: PRIORITY_LOW,
    next: () => nextCharacterAutofillTask({ taskIdExistsInQueue }),
    buildPlanPrompt: planPrompt,
    buildImplementPrompt: implementPrompt,
    deterministicReviewValidate: validateDraft,
    noAutoRetry: true,
  });
}

module.exports = { register, nextCharacterAutofillTask, applyCharacterAutofill, listCandidates, looksLikeCharacterNote, STEPS, DOMAIN, SOURCE };
