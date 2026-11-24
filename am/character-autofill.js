'use strict';

// character_autofill: AUTO mode. Fills in the BLANKS of characters that already exist in
// CharacterForge (typically ones imported from a Second Brain note or a PromptForge preset,
// which arrive with a keyword block and maybe a sentence of prose but none of the design
// questionnaire), one narrow task per step:
//
//   each blank section -> keywords (if empty) -> backstory (if empty)
//
// Only characters flagged `autofill: true` are touched (import sets it; a hand-authored
// character opts in with a checkbox), so this never fills sections a person deliberately left
// empty. A section is "blank" when NONE of its questions has an answer. Each step is its own
// task and sees every earlier answer, existing and drafted (narrow turns, never one giant
// call); steps are chained: step N is only offered once N-1 has been applied. Optional
// sections (D&D, living-character hooks) are never auto-drafted.
//
// The output is a PROPOSAL, never canon: drafts/<slug>.json (git-ignored) holds only the new
// fills, and a human accepts or dismisses it in the CharacterForge UI. This source never
// writes into characters/ or the vault.
//
// Low priority, like every CharacterForge source; deterministic review (no majority vote).

const fs = require('fs');
const path = require('path');
const { registerTaskSource } = require('agent-manager/src/task-source-registry.js');
const { planPrompt, implementPrompt } = require('./prompts.js');
const {
  DRAFTS_DIR, CHARACTERS_DIR, PRIORITY_LOW, SECTIONS,
  readJson, writeJsonAtomic, parseJsonObject, filterDrafts, validateDraft, domainConfigured,
} = require('./common.js');

const DOMAIN = 'character_content';
const SOURCE = 'character_autofill';

// Notes larger than this are documents, not a character sketch (seed text cap).
const MAX_SEED_CHARS = 6000;

const SECTION_STEPS = SECTIONS.filter((s) => !s.optional).map((s) => s.id);
const STEPS = [...SECTION_STEPS, 'keywords', 'backstory'];
const sectionById = (id) => SECTIONS.find((s) => s.id === id);

function bodySection(body, title) {
  const m = new RegExp(`^##\\s*${title}\\s*$([\\s\\S]*?)(?=^##\\s|(?![\\s\\S]))`, 'im').exec(body);
  return m ? m[1].trim() : '';
}

// Parse a characters/<slug>.md written by server/core/store.py: JSON frontmatter (valid YAML)
// between `---` fences, then `## Keywords` / `## Backstory`. Older YAML-frontmatter files
// return null (skipped) rather than being mis-parsed.
function readCharacter(file) {
  let text;
  try { text = fs.readFileSync(file, 'utf8'); } catch { return null; }
  const m = /^---\n([\s\S]*?)\n---\n?([\s\S]*)$/.exec(text);
  if (!m) return null;
  if (!m[1].trimStart().startsWith('{')) return null; // legacy YAML frontmatter: skipped, not parsed
  const meta = JSON.parse(m[1]); // corrupt JSON frontmatter throws loudly instead of reading as "no character"
  if (!meta || typeof meta !== 'object') return null;
  const slug = path.basename(file, '.md');
  return {
    slug, name: meta.name || slug.replace(/_/g, ' '), answers: meta.answers || {},
    keywords: bodySection(m[2], 'Keywords'), backstory: bodySection(m[2], 'Backstory'),
    autofill: !!meta.autofill, sourceNote: meta.source_note || null,
  };
}

function listCandidates() {
  let files;
  try { files = fs.readdirSync(CHARACTERS_DIR).filter((f) => f.endsWith('.md')).sort(); } catch { return []; }
  return files.map((f) => readCharacter(path.join(CHARACTERS_DIR, f))).filter((c) => c && c.autofill);
}

const hasAnswer = (answers, id) => String((answers || {})[id] || '').trim() !== '';

// Steps that still need drafting for this character: a section with no answers at all (in the
// character or in the draft so far), or an empty keywords/backstory. Recomputed each call, so
// hand edits between steps are respected.
function neededSteps(c, draft) {
  const answers = { ...c.answers, ...((draft && draft.answers) || {}) };
  return STEPS.filter((step) => {
    if (draft && (draft.done || []).includes(step)) return false;
    if (step === 'keywords') return !c.keywords.trim() && !(draft && String(draft.keywords || '').trim());
    if (step === 'backstory') return !c.backstory.trim() && !(draft && String(draft.backstory || '').trim());
    return !sectionById(step).questions.some((q) => hasAnswer(answers, q.id));
  });
}

// The author's own words are the best seed: the vault note if one is linked and readable,
// otherwise the character's hook + keyword block.
function seedFor(c) {
  if (c.sourceNote) {
    try { const t = fs.readFileSync(c.sourceNote, 'utf8'); if (t.length <= MAX_SEED_CHARS) return t; } catch { /* fall through */ }
  }
  return [c.name, c.answers.hook, c.keywords].filter((x) => x && String(x).trim()).join('\n');
}

function taskIdFor(slug, step) { return `character-autofill-${slug}-${step}`.toLowerCase(); }

function nextCharacterAutofillTask({ taskIdExistsInQueue }) {
  for (const c of listCandidates()) {
    const draft = readJson(path.join(DRAFTS_DIR, `${c.slug}.json`));
    if (draft && ['ready', 'accepted', 'dismissed'].includes(draft.status)) continue;
    const step = neededSteps(c, draft)[0];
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
        seed: seedFor(c), seedLabel: 'Existing canon (author-written; never contradict it)',
        name: c.name,
        section: sec ? sec.id : '', sectionTitle: sec ? sec.title : '',
        questions: sec ? sec.questions : [],
        known: { ...c.answers, ...((draft && draft.answers) || {}) },
        sourceNote: c.sourceNote || '',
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

  const c = readCharacter(path.join(CHARACTERS_DIR, `${ctx.slug}.md`));
  const remaining = c ? neededSteps(c, d) : [];
  const drafted = Object.keys(d.answers).length || String(d.keywords).trim() || String(d.backstory).trim();
  if (remaining.length) d.status = 'drafting';
  else d.status = drafted ? 'ready' : 'dismissed'; // a chain that produced nothing has nothing to review
  d.updated = new Date().toISOString();
  writeJsonAtomic(file, d);
  if (note) return { skipped: true, reason: `${ctx.slug}/${ctx.step}: ${note}` };
  return { file, doneMarker: `autofill ${ctx.slug}/${ctx.step} -> ${file} (${d.status})` };
}

function register({ taskIdExistsInQueue }) {
  registerTaskSource(SOURCE, {
    priority: PRIORITY_LOW,
    next: () => (domainConfigured() ? nextCharacterAutofillTask({ taskIdExistsInQueue }) : null),
    buildPlanPrompt: planPrompt,
    buildImplementPrompt: implementPrompt,
    deterministicReviewValidate: validateDraft,
    noAutoRetry: true,
  });
}

module.exports = { register, nextCharacterAutofillTask, applyCharacterAutofill, listCandidates, readCharacter, neededSteps, STEPS, DOMAIN, SOURCE };
