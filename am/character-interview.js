'use strict';

// character_interview: the CharacterForge task source. Same shape as wikiforge's
// wiki_transcript_extract (agent-manager/docs/PLUGIN_API.md): next() scans a pool -- here
// CharacterForge's own jobs/requests/ -- and emits one task per request that has no
// result yet; the approved implement response is applied by am/apply.js (results/<id>.json).
//
// Model calls therefore run on Agent Manager's workers, under its GPU arbitration and
// pinned num_ctx. CharacterForge itself never talks to Ollama.

const fs = require('fs');
const path = require('path');
const { registerTaskSource } = require('agent-manager/src/task-source-registry.js');
const { planPrompt, implementPrompt } = require('./prompts.js');

const DOMAIN = 'character_content';
const SOURCE = 'character_interview';
// Interactive, a person is waiting on it: rank above bulk/hygiene work. Tunable once we
// see how it interleaves with the priority ladder on the Job List.
const PRIORITY = 10;

const JOBS_DIR = process.env.CHARACTERFORGE_JOBS_DIR || path.join(__dirname, '..', 'jobs');
const dirs = () => ({ req: path.join(JOBS_DIR, 'requests'), res: path.join(JOBS_DIR, 'results') });

function readJson(p) {
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return null; }
}

function taskIdFor(requestId) { return `character-interview-${requestId}`.toLowerCase(); }

function nextCharacterInterviewTask({ taskIdExistsInQueue }) {
  const { req, res } = dirs();
  let files;
  try { files = fs.readdirSync(req).filter((f) => f.endsWith('.json')).sort(); } catch { return null; }
  for (const f of files) { // ids start with a timestamp, so this is oldest-first
    const id = f.slice(0, -5);
    if (fs.existsSync(path.join(res, f))) continue;
    if (taskIdExistsInQueue(taskIdFor(id))) continue;
    const r = readJson(path.join(req, f));
    if (!r || !r.kind) continue;
    return {
      id: taskIdFor(id),
      domain: DOMAIN,
      source: SOURCE,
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

// Pull the first {...} object out of a model reply (tolerates a stray code fence / prose).
function parseJsonObject(text) {
  const s = String(text || '');
  const a = s.indexOf('{'); const b = s.lastIndexOf('}');
  if (a < 0 || b <= a) return null;
  try { const o = JSON.parse(s.slice(a, b + 1)); return o && typeof o === 'object' ? o : null; } catch { return null; }
}

function writeResult(id, body) {
  const { res } = dirs();
  fs.mkdirSync(res, { recursive: true });
  const tmp = path.join(res, `${id}.json.tmp`);
  fs.writeFileSync(tmp, JSON.stringify({ id, finished: new Date().toISOString(), ...body }, null, 2));
  fs.renameSync(tmp, path.join(res, `${id}.json`));
}

// The real write. Always writes a result (done or error) so the UI stops polling and the
// request is never regenerated as a duplicate task.
function applyCharacterInterview({ task }) {
  const ctx = task.promptContext;
  const response = String(task.implementResponse || '').trim();
  if (ctx.kind === 'section') {
    const obj = parseJsonObject(response);
    const wanted = new Set((ctx.questions || []).map((q) => q.id));
    const drafts = {};
    for (const [k, v] of Object.entries(obj || {})) {
      if (wanted.has(k) && String(v).trim()) drafts[k] = String(v).trim();
    }
    if (!Object.keys(drafts).length) {
      writeResult(ctx.requestId, { status: 'error', error: 'model reply held no usable answers for the requested questions' });
      return { skipped: true, reason: `${ctx.requestId}: no parseable drafts` };
    }
    writeResult(ctx.requestId, { status: 'done', drafts });
    return { file: path.join(dirs().res, `${ctx.requestId}.json`), drafted: Object.keys(drafts).length };
  }
  if (!response) {
    writeResult(ctx.requestId, { status: 'error', error: 'empty model reply' });
    return { skipped: true, reason: `${ctx.requestId}: empty ${ctx.kind} reply` };
  }
  writeResult(ctx.requestId, { status: 'done', text: response });
  return { file: path.join(dirs().res, `${ctx.requestId}.json`), chars: response.length };
}

function register({ taskIdExistsInQueue }) {
  registerTaskSource(SOURCE, {
    priority: PRIORITY,
    next: () => nextCharacterInterviewTask({ taskIdExistsInQueue }),
    buildPlanPrompt: planPrompt,
    buildImplementPrompt: implementPrompt,
    // A one-shot creative draft the user is waiting on and can simply click again:
    // no blind redraft-and-retry cycle (agent-manager core PR #501).
    noAutoRetry: true,
    // No `apply` field: like wiki_content, this domain is intercepted before writeArtifact's
    // per-source dispatch; see the seam registered in ../register.js.
  });
}

module.exports = { register, nextCharacterInterviewTask, applyCharacterInterview, parseJsonObject, DOMAIN, SOURCE };
