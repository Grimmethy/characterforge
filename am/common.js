'use strict';

// Shared plumbing for the CharacterForge Agent Manager sources (am/*.js): where the
// request/result/draft files live, the question set (data/questions.json, the same file the
// Flask app loads), and small JSON helpers. Kept dependency-free so it can be tested
// without an agent-manager checkout.

const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const JOBS_DIR = process.env.CHARACTERFORGE_JOBS_DIR || path.join(ROOT, 'jobs');
const DRAFTS_DIR = process.env.CHARACTERFORGE_DRAFTS_DIR || path.join(ROOT, 'drafts');
const CHARACTERS_DIR = process.env.CHARACTERFORGE_DIR || path.join(ROOT, 'characters');
const SAMPLES_DIR = path.join(ROOT, 'samples');

// Low tier: below every bulk source on the ladder (wiki_* 90, hygiene 66-81); adhoc is 10
// and "always wins". CharacterForge is background work by default; a single request can be
// filed as premium, which slots in just under adhoc.
const PRIORITY_LOW = 95;
const PRIORITY_PREMIUM = 12;
// User-initiated, someone waiting at a button (sprite regeneration prompts). A task is only generated while fewer than
// `lanes` in-flight tasks have an equal-or-better priority number, so this must beat the busiest background sources:
// on this install arch_* are overridden to 2-5 and 12 / 9 were never asked to generate. 1 is above those.
const PRIORITY_INTERACTIVE = 1;

// Returns null ONLY when the file does not exist. A file that exists but cannot be read or
// does not parse (e.g. a partial write) throws an error naming the path, so callers can't
// mistake a corrupt file for "no job".
function readJson(p) {
  let text;
  try {
    text = fs.readFileSync(p, 'utf8');
  } catch (e) {
    if (e && e.code === 'ENOENT') return null;
    throw new Error(`Cannot read ${p}: ${e && e.message}`);
  }
  try {
    return JSON.parse(text);
  } catch (e) {
    throw new Error(`Corrupt JSON in ${p}: ${e && e.message}`);
  }
}

// Write to a temp file in the same directory, fsync it, then rename over the target so a
// crash mid-write never leaves a partial file at the target path.
function writeJsonAtomic(p, obj) {
  fs.mkdirSync(path.dirname(p), { recursive: true });
  const tmp = `${p}.tmp-${process.pid}`;
  const fd = fs.openSync(tmp, 'w');
  try {
    fs.writeFileSync(fd, JSON.stringify(obj, null, 2));
    fs.fsyncSync(fd);
  } finally {
    fs.closeSync(fd);
  }
  fs.renameSync(tmp, p);
}

const SECTIONS = readJson(path.join(ROOT, 'data', 'questions.json')) || [];

// Pull the first {...} object out of a model reply (tolerates a code fence / stray prose).
function parseJsonObject(text) {
  const s = String(text || '');
  const a = s.indexOf('{'); const b = s.lastIndexOf('}');
  if (a < 0 || b <= a) return null;
  try { const o = JSON.parse(s.slice(a, b + 1)); return o && typeof o === 'object' && !Array.isArray(o) ? o : null; } catch { return null; }
}

// Keep only requested question ids with non-empty string answers.
function filterDrafts(obj, wantedIds) {
  const wanted = new Set(wantedIds);
  const out = {};
  for (const [k, v] of Object.entries(obj || {})) {
    if (wanted.has(k) && typeof v !== 'object' && String(v).trim()) out[k] = String(v).trim();
  }
  return out;
}

function slugify(name) {
  return String(name || '').replace(/[^A-Za-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60);
}

// Fail-closed guard for task generation. Agent Manager's review looks up EVERY task's domain in
// the active project's task-domains.json and blocks the task with "Unknown task domain" if it is
// missing, and plugin sources are registered in every process regardless of which project is
// active (or borrowed from by the idle pool). So these sources only emit tasks while the active
// project's domains file actually defines `character_content`; anywhere else they stay silent
// instead of filing tasks that can only block. Cached briefly: next() is polled constantly.
let domainCache = { at: 0, ok: false };
function domainConfigured(domain = 'character_content', ttlMs = 30000) {
  const now = Date.now();
  if (now - domainCache.at < ttlMs) return domainCache.ok;
  let ok = false;
  try {
    const { getConfig } = require('agent-manager/src/config.js');
    const doms = readJson(getConfig().domainsPath);
    ok = !!(doms && typeof doms === 'object' && doms[domain]);
  } catch { ok = false; }
  domainCache = { at: now, ok };
  return ok;
}
function resetDomainCache() { domainCache = { at: 0, ok: false }; }

// The mechanical replacement for the LLM majority vote (registration field
// `deterministicReviewValidate`, see agent-manager review-task.js). The output is a draft a
// human edits before saving, so review only has to confirm it is well-formed and usable.
function validateDraft(task) {
  const ctx = task.promptContext || {};
  const resp = String(task.implementResponse || '').trim();
  if (ctx.kind === 'section') {
    const got = filterDrafts(parseJsonObject(resp), (ctx.questions || []).map((q) => q.id));
    return Object.keys(got).length ? { ok: true } : { ok: false, reason: 'reply held no usable JSON answers for the requested questions' };
  }
  if (ctx.kind === 'keywords') {
    return resp.includes(',') && resp.length >= 8 ? { ok: true } : { ok: false, reason: 'keywords reply is not a comma-separated tag list' };
  }
  if (ctx.kind === 'backstory') {
    return resp.length >= 200 ? { ok: true } : { ok: false, reason: `backstory reply too short (${resp.length} chars)` };
  }
  return { ok: false, reason: `unknown request kind "${ctx.kind}"` };
}

module.exports = {
  ROOT, JOBS_DIR, DRAFTS_DIR, CHARACTERS_DIR, SAMPLES_DIR,
  PRIORITY_LOW, PRIORITY_PREMIUM, PRIORITY_INTERACTIVE, SECTIONS,
  readJson, writeJsonAtomic, parseJsonObject, filterDrafts, slugify, validateDraft,
  domainConfigured, resetDomainCache,
};
