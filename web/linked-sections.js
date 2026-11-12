'use strict';

// Pure helpers for the linked-images area of the editor (no DOM, so node tests can run them).
// One collapsible section per role: header "<Role label> n/10", a thumbnail strip, a star per
// thumbnail, and a "full - replace one" state at the cap. web/app.js does the rendering.

const DEFAULT_OPEN_ROLE = 'neutral-reference';

// categories: /api/link-target "categories" ([{id, label, order}]); recs: the entry's linked
// records. Returns one section per category, in order; records of an unknown role are not lost,
// they get a section of their own at the end.
function buildSections(categories, recs, max = 10) {
  const known = new Set(categories.map((c) => c.id));
  const extra = [...new Set(recs.filter((r) => !known.has(r.role)).map((r) => r.role))].map((id) => ({ id, label: id }));
  return [...categories, ...extra].map((c) => {
    const mine = recs.filter((r) => r.role === c.id).sort((a, b) => String(a.file).localeCompare(String(b.file)));
    return { id: c.id, label: c.label || c.id, count: mine.length, max, full: mine.length >= max, open: c.id === DEFAULT_OPEN_ROLE, recs: mine };
  });
}

// Where the info panel opens: the role section of the record with this id (null when there is no such record), so the panel sits
// directly under the category the clicked picture belongs to.
function panelSlot(recs, id) {
  const r = (recs || []).find((x) => x.id === id);
  return r ? r.role : null;
}

function headerText(s) { return `${s.label} ${s.count}/${s.max}`; }

// The form fields for adding a file straight into a role; replaceId swaps one existing record.
function uploadFields(role, replaceId) {
  const f = [['role', role], ['verdict', 'needs-work'], ['source', JSON.stringify({ forge: 'characterforge', file: 'manual upload' })]];
  if (replaceId) f.push(['replace', replaceId]);
  return f;
}

function replaceMessage(old, created) {
  return `Replaced ${old.file} with ${created.file}. The old file and its record went to the trash (linked/.trash) and are deleted after 1 day.`;
}

// Sidebar thumbnail: the entry's primaryImage (starred linked picture, else neutral, else the
// first linked one); no primaryImage keeps the plain placeholder.
function thumbSrc(c) {
  if (!c || !c.primaryImage) return null;
  return c.primaryImage + (c.primaryImage.includes('?') ? '&' : '?') + 'v=' + (c.image || 0);
}

if (typeof module !== 'undefined' && module.exports) module.exports = { buildSections, panelSlot, headerText, uploadFields, replaceMessage, thumbSrc, DEFAULT_OPEN_ROLE };
