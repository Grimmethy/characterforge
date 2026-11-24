'use strict';

// character_interview / character_interview_premium: the CharacterForge MANUAL interview
// sources. Same shape as wikiforge's wiki_transcript_extract (agent-manager
// docs/PLUGIN_API.md): next() scans a pool -- CharacterForge's own jobs/requests/ -- and
// emits one task per request with no result yet; the approved implement response is applied
// by applyCharacterInterview (jobs/results/<id>.json), which the UI polls.
//
// Model calls therefore run on Agent Manager's workers, under its GPU arbitration and
// pinned num_ctx. CharacterForge itself never talks to Ollama.
//
// Two registrations share one implementation, split by the request's `priority`:
//   character_interview          low tier (default): background work, yields to everything
//   character_interview_premium  the request was filed with "premium priority"
// Review is deterministic (no majority vote): the draft is edited by a human anyway.

const fs = require('fs');
const path = require('path');
const { registerTaskSource } = require('agent-manager/src/task-source-registry.js');
const { planPrompt, implementPrompt } = require('./prompts.js');
const {
  JOBS_DIR, PRIORITY_LOW, PRIORITY_PREMIUM,
  readJson, writeJsonAtomic, parseJsonObject, filterDrafts, validateDraft, domainConfigured,
} = require('./common.js');

const DOMAIN = 'character_content';
const SOURCE_LOW = 'character_interview';
const SOURCE_PREMIUM = 'character_interview_premium';

const dirs = () => ({ req: path.join(JOBS_DIR, 'requests'), res: path.join(JOBS_DIR, 'results') });
const taskIdFor = (requestId) => `character-interview-${requestId}`.toLowerCase();

// tier: 'low' | 'premium'. A request with no/unknown priority is low.
function nextCharacterInterviewTask({ taskIdExistsInQueue, tier = 'low' }) {
  const { req, res } = dirs();
  let files;
  try { files = fs.readdirSync(req).filter((f) => f.endsWith('.json')).sort(); } catch { return null; }
  for (const f of files) { // ids start with a timestamp, so this is oldest-first
    const id = f.slice(0, -5);
    if (fs.existsSync(path.join(res, f))) continue;
    if (taskIdExistsInQueue(taskIdFor(id))) continue;
    let r;
    try {
      r = readJson(path.join(req, f));
    } catch (e) {
      // Corrupt request: surface it as an error result so the UI stops polling and it is not silently skipped.
      writeJsonAtomic(path.join(res, f), { id, status: 'error', error: String(e && e.message), finished: new Date().toISOString() });
      continue;
    }
    if (!r || !r.kind) continue;
    if ((r.priority === 'premium' ? 'premium' : 'low') !== tier) continue;
    return {
      id: taskIdFor(id),
      domain: DOMAIN,
      source: tier === 'premium' ? SOURCE_PREMIUM : SOURCE_LOW,
      title: r.kind === 'section'
        ? `Interview: draft "${r.section_title}" answers for a character`
        : `Interview: draft ${r.kind} for ${r.name || 'a character'}`,
      promptContext: {
        requestId: id, kind: r.kind, seed: r.seed || '', name: r.name || '',
        section: r.section || '', sectionTitle: r.section_title || '',
        questions: r.questions || [], known: r.known || {},
      },
    };
  }
  return null;
}

// The real write. Always writes a result (done or error) so the UI stops polling and the
// request is never regenerated as a duplicate task.
function applyCharacterInterview({ task }) {
  const ctx = task.promptContext;
  const resFile = path.join(dirs().res, `${ctx.requestId}.json`);
  const write = (body) => writeJsonAtomic(resFile, { id: ctx.requestId, finished: new Date().toISOString(), ...body });
  const response = String(task.implementResponse || '').trim();
  if (ctx.kind === 'section') {
    const drafts = filterDrafts(parseJsonObject(response), (ctx.questions || []).map((q) => q.id));
    if (!Object.keys(drafts).length) {
      write({ status: 'error', error: 'model reply held no usable answers for the requested questions' });
      return { skipped: true, reason: `${ctx.requestId}: no parseable drafts` };
    }
    write({ status: 'done', drafts });
    return { file: resFile, drafted: Object.keys(drafts).length };
  }
  if (!response) {
    write({ status: 'error', error: 'empty model reply' });
    return { skipped: true, reason: `${ctx.requestId}: empty ${ctx.kind} reply` };
  }
  write({ status: 'done', text: response });
  return { file: resFile, chars: response.length };
}

function register({ taskIdExistsInQueue }) {
  const common = {
    buildPlanPrompt: planPrompt,
    buildImplementPrompt: implementPrompt,
    // Mechanical review instead of the LLM majority vote (agent-manager review-task.js).
    deterministicReviewValidate: validateDraft,
    // A one-shot creative draft the user is waiting on and can simply click again: no blind
    // redraft-and-retry cycle (agent-manager core PR #501).
    noAutoRetry: true,
    // No `apply` field: this domain is intercepted before writeArtifact's per-source
    // dispatch; see the domain apply registered in ../register.js.
  };
  registerTaskSource(SOURCE_LOW, { ...common, priority: PRIORITY_LOW, next: () => (domainConfigured() ? nextCharacterInterviewTask({ taskIdExistsInQueue, tier: 'low' }) : null) });
  registerTaskSource(SOURCE_PREMIUM, { ...common, priority: PRIORITY_PREMIUM, next: () => (domainConfigured() ? nextCharacterInterviewTask({ taskIdExistsInQueue, tier: 'premium' }) : null) });
}

module.exports = { register, nextCharacterInterviewTask, applyCharacterInterview, DOMAIN, SOURCE_LOW, SOURCE_PREMIUM };
