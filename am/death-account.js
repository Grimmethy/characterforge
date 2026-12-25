'use strict';

// character_death_account: drafts the account text for one recorded death. server/core/jobs.py
// writes a request file per death (death_account/requests/<death_event_id>.json) when record_death
// runs. This source reads those files when the runner asks for work, drafts the account, and apply
// POSTs the text to the server, which stores it as a death_account event.
//
// The server route is keyed by n, the 1-based index of the death among the character's death
// events in the append-only history log. apply computes n from that same log.
//
// Low priority, like every CharacterForge source; deterministic review (no majority vote).

const fs = require('fs');
const path = require('path');
const { CHARACTERS_DIR, JOBS_DIR, PRIORITY_LOW, readJson, slugify, domainConfigured } = require('./common.js');

const DOMAIN = 'character_content';
const SOURCE = 'character_death_account';
const DEATH_ACCOUNT = 'death_account';
const MAX_TEXT_CHARS = 600;
const DEFAULT_URL = 'http://127.0.0.1:7433';
const REQ_DIR = path.join(JOBS_DIR, 'death_account', 'requests');

function readEvents(slug) {
  const name = slugify(slug);
  if (!name) return [];
  let text;
  try { text = fs.readFileSync(path.join(CHARACTERS_DIR, name + '.history.jsonl'), 'utf8'); } catch { return []; }
  const events = [];
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    try { events.push(JSON.parse(line)); } catch { /* unreadable line: the server reports these, skip here */ }
  }
  return events;
}

// 1-based index of the death among the character's death events; 0 when it is not in the log.
function deathIndex(slug, deathEventId) {
  const deaths = readEvents(slug).filter((e) => e && e.type === 'death');
  const i = deaths.findIndex((e) => e.event_id === deathEventId);
  return i < 0 ? 0 : i + 1;
}

function section(body, title) {
  const out = [];
  let on = false;
  for (const line of body.split('\n')) {
    if (line.startsWith('## ')) {
      if (on) break;
      on = line.trim() === '## ' + title;
      continue;
    }
    if (on) out.push(line);
  }
  return out.join('\n').trim();
}

// Name and backstory from characters/<slug>.md (JSON frontmatter between --- fences, then sections).
function readCharacterMeta(slug) {
  const name = slugify(slug);
  let text;
  try { text = fs.readFileSync(path.join(CHARACTERS_DIR, name + '.md'), 'utf8'); } catch { return { name: slug.replace(/_/g, ' '), backstory: '' }; }
  let meta = {};
  let body = text;
  if (text.startsWith('---\n')) {
    const end = text.indexOf('\n---', 4);
    if (end > 0) { meta = JSON.parse(text.slice(4, end)) || {}; body = text.slice(end + 4); }
  }
  return { name: meta.name || slug.replace(/_/g, ' '), backstory: section(body, 'Backstory') };
}

function listRequests() {
  let files;
  try { files = fs.readdirSync(REQ_DIR).filter((f) => f.endsWith('.json')).sort(); } catch { return []; }
  return files.map((f) => readJson(path.join(REQ_DIR, f))).filter((r) => r && r.slug && r.death_event_id);
}

const taskIdFor = (deathEventId) => `character-death-account-${deathEventId}`.toLowerCase();

// Deaths skipped because they already have a death_account event, keyed by deathEventId so a
// repeated poll records each one once. Read with skippedDeaths(); lets a wrongly dropped case be found.
const skipped = new Map();

function skippedDeaths() {
  return [...skipped.values()];
}

function nextDeathAccountTask({ taskIdExistsInQueue }) {
  for (const req of listRequests()) {
    const deathEventId = req.death_event_id;
    const events = readEvents(req.slug);
    const death = events.find((e) => e && e.type === 'death' && e.event_id === deathEventId);
    if (!death) continue;
    // this death already has its account (a new death on the same slug is still emitted)
    const accounted = events.some((e) => e && e.type === DEATH_ACCOUNT && e.payload && e.payload.death_event_id === deathEventId);
    if (accounted) {
      skipped.set(deathEventId, { deathEventId, slug: req.slug, reason: 'already has a death_account event' });
      continue;
    }
    const id = taskIdFor(deathEventId);
    if (taskIdExistsInQueue(id)) continue; // already in flight
    const c = readCharacterMeta(req.slug);
    return {
      id,
      domain: DOMAIN,
      source: SOURCE,
      title: `Death account: ${c.name}`,
      promptContext: { requestId: deathEventId, slug: req.slug, deathEventId, death: death.payload, backstory: c.backstory, name: c.name },
    };
  }
  return null;
}

// Trim, then reject empty text and text over MAX_TEXT_CHARS.
function validateAccount(raw) {
  const text = String(raw == null ? '' : raw).trim();
  if (!text) return { ok: false, reason: 'account text is empty' };
  if (text.length > MAX_TEXT_CHARS) return { ok: false, reason: `account text is ${text.length} characters (max ${MAX_TEXT_CHARS})` };
  return { ok: true, text };
}

function postAccount(http, slug, n, text) {
  const base = new URL(process.env.CHARACTERFORGE_URL || DEFAULT_URL);
  const body = JSON.stringify({ text });
  return new Promise((resolve, reject) => {
    const req = http.request({
      hostname: base.hostname,
      port: base.port || '80',
      method: 'POST',
      path: `/api/characters/${encodeURIComponent(slug)}/death/${n}/account`,
      headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) },
    }, (res) => { res.resume(); resolve(res.statusCode); });
    req.on('error', reject);
    req.end(body);
  });
}

async function applyDeathAccount({ task }) {
  const http = require('http');
  const ctx = task.promptContext || {};
  const v = validateAccount(task.implementResponse);
  if (!v.ok) return { status: 'retry', reason: v.reason };
  const n = deathIndex(ctx.slug, ctx.deathEventId);
  if (!n) return { status: 'retry', reason: `death ${ctx.deathEventId} not in history of ${ctx.slug}` };
  try {
    const code = await postAccount(http, ctx.slug, n, v.text);
    if (code >= 200 && code < 300) return { status: 'done', doneMarker: `death account ${ctx.slug}/${ctx.deathEventId} (HTTP ${code})` };
    return { status: 'retry', reason: `HTTP ${code}` };
  } catch (e) {
    return { status: 'retry', reason: `connection error: ${e.message}` };
  }
}

// agent-manager is required here, not at load, so this module (and its tests) load without it.
function register({ taskIdExistsInQueue }) {
  const { registerTaskSource } = require('agent-manager/src/task-source-registry.js');
  const { planPrompt, implementPrompt } = require('./prompts.js');
  registerTaskSource(SOURCE, {
    priority: PRIORITY_LOW,
    next: () => (domainConfigured() ? nextDeathAccountTask({ taskIdExistsInQueue }) : null),
    buildPlanPrompt: planPrompt,
    buildImplementPrompt: implementPrompt,
    deterministicReviewValidate: (task) => {
      const v = validateAccount(task.implementResponse);
      return v.ok ? { ok: true } : { ok: false, reason: v.reason };
    },
    noAutoRetry: true,
  });
}

module.exports = { register, nextDeathAccountTask, applyDeathAccount, validateAccount, deathIndex, skippedDeaths, SOURCE, DOMAIN, MAX_TEXT_CHARS };
