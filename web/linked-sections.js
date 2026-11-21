'use strict';

// Pure helpers for the linked-images area of the editor (no DOM, so node tests can run them).
// One collapsible section per role: header "<Role label> n/10", a thumbnail strip, a star per
// thumbnail, and a "full - replace one" state at the cap. web/app.js does the rendering.

const DEFAULT_OPEN_ROLE = 'neutral-reference';

const isRanked = (r) => Number.isInteger(r && r.rank);

// Ranked pictures first by rank (1 = best), then the unranked ones by file name (the order every role had before ranking existed).
function byRank(a, b) {
  if (isRanked(a) && isRanked(b)) return a.rank - b.rank || String(a.file).localeCompare(String(b.file));
  if (isRanked(a)) return -1;
  if (isRanked(b)) return 1;
  return String(a.file).localeCompare(String(b.file));
}

// The ids after taking the item at `from` and putting it at index `to` (its index in the NEW list). Out-of-range or no move: a copy.
function moveItem(ids, from, to) {
  const out = ids.slice();
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < 0 || from >= out.length || to >= out.length || from === to) return out;
  const [x] = out.splice(from, 1);
  out.splice(to, 0, x);
  return out;
}

// Where a dragged picture would land: the insertion slot 0..n (before the first, between two, after the last) nearest to the pointer,
// from the thumbnails' rectangles [{left, top, width, height}] in reading order. Rows of a wrapped strip are told apart by y.
function insertSlot(rects, x, y) {
  if (!rects.length) return 0;
  let best = 0, bestD = Infinity;
  rects.forEach((r, i) => {
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const d = (x - cx) * (x - cx) + (y - cy) * (y - cy) * 4;      // a row is worth more than a column
    if (d < bestD) { bestD = d; best = i; }
  });
  const r = rects[best];
  return x < r.left + r.width / 2 ? best : best + 1;
}

// Insertion slot -> the dragged picture's index in the new list.
function finalIndex(from, slot) { return slot > from ? slot - 1 : slot; }

// categories: /api/link-target "categories" ([{id, label, order}]); recs: the entry's linked
// records. Returns one section per category, in order; records of an unknown role are not lost,
// they get a section of their own at the end.
function buildSections(categories, recs, max = 10) {
  const known = new Set(categories.map((c) => c.id));
  const extra = [...new Set(recs.filter((r) => !known.has(r.role)).map((r) => r.role))].map((id) => ({ id, label: id }));
  return [...categories, ...extra].map((c) => {
    const mine = recs.filter((r) => r.role === c.id).sort(byRank);
    return { id: c.id, label: c.label || c.id, count: mine.length, max, missing: Math.max(0, max - mine.length), full: mine.length >= max, open: c.id === DEFAULT_OPEN_ROLE, ranked: mine.some(isRanked), recs: mine };
  });
}

// Where the info panel opens: the role section of the record with this id (null when there is no such record), so the panel sits
// directly under the category the clicked picture belongs to.
function panelSlot(recs, id) {
  const r = (recs || []).find((x) => x.id === id);
  return r ? r.role : null;
}

// What the browser does after the server posted a hand-off to PromptForge (res = {id, url, pf_port}). Framed in the dashboard: ask the dashboard to
// switch to the PromptForge tab (the dashboard then hands the id to the PromptForge frame). Standalone: go to PromptForge's own page.
function handoffTarget(res, framed, host) {
  if (!res || !/^[A-Za-z0-9_-]{6,64}$/.test(String(res.id || ''))) return null;
  if (framed) return { kind: 'message', message: { type: 'forge-navigate', tab: 'promptforge', handoff: res.id } };
  return { kind: 'url', url: `http://${host || 'localhost'}:${res.pf_port || 7430}/?handoff=${encodeURIComponent(res.id)}` };
}

// How many blank cards each role needs: max minus the pictures it has (0 at the cap or over it). roles: ids; returns {role: n}.
function emptySlots(recs, roles, max = 10) {
  const out = {};
  for (const role of roles) out[role] = Math.max(0, max - (recs || []).filter((r) => r.role === role).length);
  return out;
}

function headerText(s) { return `${s.label} ${s.count}/${s.max}`; }

// The form fields for adding a file straight into a role; replaceId swaps one existing record.
function uploadFields(role, replaceId) {
  const f = [['role', role], ['verdict', 'needs-work'], ['source', JSON.stringify({ forge: 'characterforge', file: 'manual upload' })]];
  if (replaceId) f.push(['replace', replaceId]);
  return f;
}

function replaceMessage(old, created) {
  if (!old || typeof old !== 'object') return `Added ${created && created.file}.`;
  return `Replaced ${old.file} with ${created.file}. The old file and its record went to the trash (linked/.trash) and are deleted after 1 day.`;
}

// Sidebar thumbnail: the entry's primaryImage (starred linked picture, else neutral, else the
// first linked one); no primaryImage keeps the plain placeholder.
function thumbSrc(c) {
  if (!c || !c.primaryImage) return null;
  return c.primaryImage + (c.primaryImage.includes('?') ? '&' : '?') + 'v=' + (c.image || 0);
}

// The enlarged view of the picture in the info panel (#linkzoom): clicking the picture toggles between 'fit' (whole picture on screen) and 'full' (the file at its own size, scrolled).
function nextZoom(mode) { return mode === 'full' ? 'fit' : 'full'; }

if (typeof module !== 'undefined' && module.exports) module.exports = { nextZoom, emptySlots, handoffTarget, buildSections, byRank, isRanked, moveItem, insertSlot, finalIndex, panelSlot, headerText, uploadFields, replaceMessage, thumbSrc, DEFAULT_OPEN_ROLE };
