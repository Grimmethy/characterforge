'use strict';
const $ = (id) => document.getElementById(id);
let QS = [], cur = null; // cur = {slug, sample, draft?}
const api = makeApi(fetch); // web/api.js
const priority = () => ($('premium').checked ? 'premium' : 'low');
const areas = () => [...document.querySelectorAll('#sections textarea')];
const answers = () => Object.fromEntries(areas().map((t) => [t.dataset.q, t.value.trim()]).filter(([, v]) => v));

function buildForm() {
  $('sections').innerHTML = QS.map((s) => `<details class="section" ${s.core ? 'open' : ''}><summary>${s.title}${s.optional ? ' <span class="muted">(optional)</span>' : ''}
    <button class="small" data-sec="${s.id}">Draft</button></summary>${s.questions.map((q) =>
    `<div class="q"><label>${q.prompt}</label><textarea rows="2" data-q="${q.id}"></textarea></div>`).join('')}</details>`).join('');
  document.querySelectorAll('button[data-sec]').forEach((b) => b.onclick = (e) => { e.preventDefault(); draft(b.dataset.sec, b); });
}

const thumb = (c) => thumbSrc(c) ? `<img class="thumb" loading="lazy" src="${thumbSrc(c)}">` : '<span class="nothumb"></span>'; // linked-sections.js: primaryImage, else the plain placeholder
const FILTERS = ['kind', 'species', 'faction', 'role', 'project', 'status', 'form', 'tags'];
let FORMS = [], orderDir = 'asc';
const esc = (t) => String(t == null ? '' : t).replace(/[&<>"]/g, (ch) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[ch]));
const qs = (o) => Object.entries(o).filter(([, v]) => v).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');
async function buildFilters() {
  // Selects keep their value across refreshes; options come from the live facet counts.
  const fc = await api('/api/facets?variants=' + ($('showVariants').checked ? 1 : 0));
  $('filters').innerHTML = FILTERS.map((f) => {
    const old = (document.querySelector(`#filters select[data-f="${f}"]`) || {}).value || '';
    const opts = Object.entries(fc[f] || {}).sort().map(([v, n]) => `<option value="${esc(v)}" ${v === old ? 'selected' : ''}>${esc(v)} (${n})</option>`).join('');
    return Object.keys(fc[f] || {}).length ? `<select data-f="${f}"><option value="">${f}: any</option>${opts}</select>` : '';
  }).join('');
  document.querySelectorAll('#filters select').forEach((el) => el.onchange = refresh);
  for (const f of ['species', 'faction', 'role', 'project', 'tags']) $('dl-' + f).innerHTML = Object.keys(fc[f] || {}).map((v) => `<option value="${esc(v)}">`).join('');
}
// ---- the Filters toggle: collapsed by default on short windows, remembered (sidebar-filters.js) ----
function storedFilters() { try { return localStorage.getItem(STORE_KEY); } catch (e) { return null; } }
function updateToolsSummary() {
  const n = activeCount({facetValues: [...document.querySelectorAll('#filters select')].map((el) => el.value), image: $('imgFilter').value, variants: $('showVariants').checked});
  $('toolsSum').textContent = summaryText(n);
}
$('tools').open = initialOpen(window.innerHeight, storedFilters());
$('tools').addEventListener('toggle', () => { try { localStorage.setItem(STORE_KEY, $('tools').open ? '1' : '0'); } catch (e) { /* private window: the choice just is not remembered */ } });
async function refresh(rebuild = true) {
  if (rebuild === true) await buildFilters();
  updateToolsSummary();
  const params = {q: $('q').value.trim(), sort: $('sort').value, order: orderDir, variants: $('showVariants').checked ? 1 : '', image: $('imgFilter').value};
  document.querySelectorAll('#filters select').forEach((el) => { if (el.value) params[el.dataset.f] = el.value; });
  const list = await api('/api/characters?' + qs(params));
  $('count').textContent = `${list.length} character${list.length === 1 ? '' : 's'}`;
  $('list').innerHTML = list.map((c) => `<div class="item ${cur && cur.slug === c.slug ? 'on' : ''}" data-s="${c.slug}">${thumb(c)}${esc(c.name)}${c.sample ? ' ·sample' : ''}${c.kind === 'archetype' ? ' ·archetype' : ''}${c.kind === 'group' ? ' ·group' : ''}<span class="chips">${[c.species, c.faction, c.role].filter(Boolean).map((x) => `<span class="chip">${esc(x)}</span>`).join('')}</span><small>${esc(c.hook)}</small></div>`).join('');
  document.querySelectorAll('.item').forEach((el) => el.onclick = () => open(el.dataset.s));
  const dr = await api('/api/drafts');
  $('draftsHead').hidden = !dr.length;
  $('drafts').innerHTML = dr.map((d) => `<div class="item" data-d="${d.slug}">${d.name}<small>${d.status === 'ready' ? 'ready to review' : 'drafting… ' + d.progress}</small></div>`).join('');
  document.querySelectorAll('.item[data-d]').forEach((el) => el.onclick = () => openDraft(el.dataset.d));
  const cfg = await api('/api/config');
  $('status').textContent = cfg.pending_jobs
    ? `${cfg.pending_jobs} interview job(s) waiting on Agent Manager (oldest ${mmss(cfg.oldest_pending_seconds || 0)})` + (cfg.oldest_pending_seconds > 180 ? ' - is the characterforge plugin active in AM?' : '')
    : 'no interview jobs waiting';
}

function fill(c) {
  $('editor').hidden = false; $('empty').hidden = true;
  $('name').value = c.name || ''; $('keywords').value = c.keywords || ''; $('backstory').value = c.backstory || '';
  areas().forEach((t) => { t.value = (c.answers || {})[t.dataset.q] || ''; t.parentElement.classList.remove('drafted'); });
  $('default_outfit').value = (c.default_outfit || []).join(', '); $('negative_add').value = c.negative_add || '';
  $('weight').value = c.weight == null ? 1.0 : c.weight; $('autofill').checked = !!c.autofill;
  cur.extra = {imported_from: c.imported_from, source_note: c.source_note, sheet: c.sheet};   // the form has no sheet fields: carry it or a save wipes it
  $('printSheet').hidden = !(c.sheet && c.slug); if (c.sheet && c.slug) $('printSheet').href = '/sheet/' + encodeURIComponent(c.slug);
  const gen = c.kind === 'variant';
  $('kind').value = gen ? 'character' : (c.kind || 'character'); $('status_f').value = c.status || '';
  for (const f of ['species', 'faction', 'role', 'project']) $(f).value = c[f] || '';
  $('tags').value = (c.tags || []).join(', ');
  $('archbox').hidden = $('kind').value !== 'archetype';
  fillGroup(c);
  document.querySelectorAll('#formBoxes input').forEach((b) => { b.checked = (c.forms || []).includes(b.value); });
  $('conditions').value = (c.conditions || []).map((r) => [r.id, r.name, r.keywords || '', r.negative || ''].join(' | ')).join('\n');
  if (gen) cur.extra = {...cur.extra, kind: 'variant', archetype: c.archetype, form: c.form, generated: true};
  $('save').disabled = gen;
  $('badge').hidden = !(c.sample || c.draft || gen); $('badge').textContent = gen ? 'generated variant: edit its archetype (' + (c.archetype || '?') + ') instead' : c.draft ? 'auto-draft: review, edit, then Save to accept' : 'sample: saving makes your own copy';
  $('del').hidden = !c.slug || c.sample || !!c.draft; $('dismiss').hidden = !c.draft;
}
async function openDraft(slug) {
  const d = await api('/api/drafts/' + slug);
  if (d.status !== 'ready') return alert('This draft is still being generated by Agent Manager.');
  // Auto mode only proposes fills for BLANKS: overlay them on the existing character (if any)
  // and highlight what's new. Nothing is saved until you press Save.
  let c = {name: d.name, answers: {}, keywords: '', backstory: ''};
  try { c = await api('/api/characters/' + slug); } catch (e) { /* draft for a since-deleted character: show the draft alone */ }
  cur = {slug: c.slug || '', sample: false, draft: slug};
  const merged = {...c, answers: {...(c.answers || {})}, draft: true};
  const fresh = [];
  for (const [q, v] of Object.entries(d.answers || {})) if (!String(merged.answers[q] || '').trim()) { merged.answers[q] = v; fresh.push(q); }
  if (!String(merged.keywords || '').trim() && d.keywords) { merged.keywords = d.keywords; fresh.push('keywords'); }
  if (!String(merged.backstory || '').trim() && d.backstory) { merged.backstory = d.backstory; fresh.push('backstory'); }
  fill(merged); $('seed').value = '';
  fresh.forEach((q) => { const t = q === 'keywords' || q === 'backstory' ? $(q) : document.querySelector(`textarea[data-q="${q}"]`); if (t) t.parentElement.classList.add('drafted'); });
}

// ---- neutral reference image: what to expect from this character at a glance ----
async function showImage(c) {
  const box = $('imgbox'), slug = c.slug;
  box.hidden = !slug || !!c.draft;
  showLinked(box.hidden || c.kind === 'archetype' ? null : c);
  if (box.hidden) return;
  const isArch = c.kind === 'archetype';
  const has = !isArch && !!c.image;
  $('imgmain').innerHTML = isArch ? '<div class="ph">Archetypes are species-neutral: see each form\'s image on the right</div>'
    : has ? `<img class="main" src="/api/characters/${encodeURIComponent(slug)}/image?v=${Date.now()}">` : '<div class="ph">No neutral image yet</div>';
  $('imgGen').hidden = isArch || c.kind === 'group' || c.sample; $('imgUp').hidden = isArch || c.sample; $('imgDel').hidden = !has || c.sample;
  $('imgGen').textContent = has ? 'Regenerate neutral image' : 'Generate neutral image';
  $('imgProfile').textContent = c.render_profile_error ? 'Render profile problem: ' + c.render_profile_error : c.render_profile_effective ? 'Render profile: ' + c.render_profile_effective : '';
  $('imginfo').textContent = isArch ? 'Generated variants' : has ? 'Neutral reference (flat expression, plain background)' : (c.sample ? 'Samples are read-only: save a copy to add an image.' : 'Standing, facing the viewer, flat expression, plain background.');
  $('imgVariants').innerHTML = '';
  if (isArch) {
    const vs = (await api('/api/characters?variants=1&kind=variant')).filter((v) => v.archetype === slug);
    $('imgVariants').innerHTML = vs.map((v) => `<figure data-s="${esc(v.slug)}">${v.image ? `<img src="/api/characters/${encodeURIComponent(v.slug)}/image?v=${v.image}">` : '<span class="ph2"></span>'}${esc(v.form)}</figure>`).join('');
    document.querySelectorAll('#imgVariants figure').forEach((f) => f.onclick = () => { $('showVariants').checked = true; open(f.dataset.s); });
  }
}
async function pollImageJob(jid, btn) {
  for (;;) {
    const j = await api('/api/image-jobs/' + jid);
    if (j.status === 'done' || j.status === 'error') return j;
    if (btn) btn.textContent = `rendering… ${Math.round(Date.now() / 1000 - (j.started || Date.now() / 1000))}s`;
    await sleep(3000);
  }
}
$('imgGen').onclick = async () => {
  if (!cur || !cur.slug) return;
  const b = $('imgGen'), old = b.textContent; b.disabled = true; b.textContent = 'queued…';
  try {
    const {job_id} = await api(`/api/characters/${encodeURIComponent(cur.slug)}/image/generate`, {body: {}});
    const j = await pollImageJob(job_id, b);
    if (j.status === 'error') throw new Error(j.error);
  } catch (e) { alert('Image failed: ' + e.message + '\n(PromptForge and ComfyUI must be running.)'); }
  b.disabled = false; b.textContent = old;
  const c = await api('/api/characters/' + cur.slug); await showImage(c); refresh(false);
};
$('imgUp').onclick = () => $('imgFile').click();
$('imgFile').onchange = async (e) => {
  const f = e.target.files[0]; e.target.value = '';
  if (!f || !cur || !cur.slug) return;
  try { await api(`/api/characters/${encodeURIComponent(cur.slug)}/image`, {body: f}); } catch (err) { return alert('Upload failed: ' + err.message); }
  await showImage(await api('/api/characters/' + cur.slug)); refresh(false);
};
$('imgDel').onclick = async () => {
  if (!cur || !cur.slug || !confirm('Remove this reference image?')) return;
  await api(`/api/characters/${encodeURIComponent(cur.slug)}/image`, {method: 'DELETE'});
  await showImage(await api('/api/characters/' + cur.slug)); refresh(false);
};
$('genMissing').onclick = async () => {
  const b = $('genMissing'), old = b.textContent; b.disabled = true;
  try {
    const {job_id, queued} = await api('/api/images/generate-missing', {body: {}});
    if (!queued.length) { alert('Every character already has an image.'); return; }
    for (;;) {
      const j = await api('/api/image-jobs/' + job_id);
      b.textContent = `rendering ${j.done.length + Object.keys(j.failed).length}/${queued.length}…`;
      if (j.status === 'done') { const bad = Object.keys(j.failed).length; if (bad) alert(`${bad} failed. First: ${Object.values(j.failed)[0]}`); break; }
      refresh(false); await sleep(5000);
    }
  } catch (e) { alert('Failed: ' + e.message); } finally { b.disabled = false; b.textContent = old; refresh(false); }
};
$('imgFilter').onchange = () => refresh(false);

async function open(slug) { const c = await api('/api/characters/' + slug); cur = {slug: c.slug, sample: c.sample}; fill(c); showImage(c); refresh(); }



// Interview drafts run as Agent Manager tasks (CharacterForge never calls a model): file a
// job, then poll its result. Queue latency is minutes, not seconds, so the button shows
// "queued" and the UI stays usable meanwhile.
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function runJob(start, onWait) {
  const {job_id} = await start();
  if (!job_id) return null; // nothing left to draft
  const t0 = Date.now();
  for (;;) {
    if (onWait) onWait(Math.round((Date.now() - t0) / 1000));
    const st = await api('/api/interview/job/' + job_id);
    if (st.status === 'done') return st;
    if (st.status === 'error') throw new Error(st.error || 'job failed');
    await sleep(4000);
  }
}
const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
async function withBusy(btn, label, fn) {
  const old = btn.textContent; btn.disabled = true; btn.textContent = label;
  const wait = (s) => { btn.textContent = `queued ${mmss(s)}`; };
  try { return await fn(wait); } catch (e) { alert('Draft failed: ' + e.message); } finally { btn.disabled = false; btn.textContent = old; }
}

async function draft(sectionId, btn) {
  const seed = $('seed').value.trim() || `${$('name').value} ${answers().hook || ''}`.trim();
  if (!seed) return alert('Add a seed idea or a name first.');
  await withBusy(btn, 'queued…', async (wait) => {
    const st = await runJob(() => api('/api/interview/section', {body: {seed, section: sectionId, answers: answers(), priority: priority()}}), wait);
    if (!st) return;
    for (const [q, v] of Object.entries(st.drafts)) {
      const t = document.querySelector(`textarea[data-q="${q}"]`);
      if (t && !t.value.trim()) { t.value = v; t.parentElement.classList.add('drafted'); }
    }
    if (st.drafts.name && !$('name').value) $('name').value = st.drafts.name;
  });
}

async function gen(kind, btn) {
  await withBusy(btn, 'queued…', async (wait) => {
    const st = await runJob(() => api('/api/interview/text', {body: {kind, name: $('name').value, answers: answers(), priority: priority()}}), wait);
    if (st) $(kind).value = st.text;
  });
}

$('import').onclick = async () => {
  const b = $('import'); b.disabled = true;
  try {
    const r = await api('/api/import', {body: {}});
    const errs = r.report.filter((x) => x.action === 'error').length;
    alert(`Imported ${r.created} new character(s).` + (errs ? ` ${errs} error(s), see server log.` : '') + '\nExisting characters were left untouched.');
    refresh();
  } catch (e) { alert('Import failed: ' + e.message); } finally { b.disabled = false; }
};
$('new').onclick = () => { cur = {slug: '', sample: false}; fill({answers: {}}); $('seed').value = ''; $('imgbox').hidden = true; };
$('draftAll').onclick = async () => {
  // Independent queued tasks: file every section at once (each sees the seed + current
  // answers), rather than serializing minutes of queue latency eleven times over.
  const b = $('draftAll'); b.disabled = true;
  await Promise.all(QS.filter((s) => !s.optional).map((s) => draft(s.id, document.querySelector(`button[data-sec="${s.id}"]`))));
  b.disabled = false;
};
$('genKw').onclick = (e) => gen('keywords', e.target);
$('genBs').onclick = (e) => gen('backstory', e.target);
// ---- groups: a generic entry (Goblin) that named characters (Gobs) may link to; a link only, nothing is inherited ----
function showGroupBoxes() {
  const isGroup = $('kind').value === 'group';
  $('groupbox').hidden = isGroup; $('membersbox').hidden = !isGroup || !(cur && cur.slug);
}
async function fillGroup(c) {
  const groups = (await api('/api/characters?kind=group')).filter((g) => g.slug !== c.slug);
  $('group_f').innerHTML = '<option value="">-</option>' + groups.map((g) => `<option value="${esc(g.slug)}">${esc(g.name)}</option>`).join('');
  $('group_f').value = c.group || '';
  showGroupBoxes();
  $('members').innerHTML = '';
  if (c.kind === 'group' && c.slug) {
    const m = (await api('/api/groups/' + encodeURIComponent(c.slug) + '/members')).members;
    $('members').innerHTML = m.length ? m.map((x) => `<a href="#" data-s="${esc(x.slug)}">${esc(x.name)}</a>`).join(', ') : 'No characters link to this group yet.';
    document.querySelectorAll('#members a').forEach((a) => a.onclick = (e) => { e.preventDefault(); open(a.dataset.s); });
  }
}
function classification() {
  const out = {kind: $('kind').value, group: $('kind').value === 'group' ? '' : $('group_f').value, status: $('status_f').value, tags: $('tags').value.split(',').map((x) => x.trim().toLowerCase()).filter(Boolean)};
  for (const f of ['species', 'faction', 'role', 'project']) out[f] = $(f).value.trim().toLowerCase();
  if (out.kind === 'archetype') {
    out.forms = [...document.querySelectorAll('#formBoxes input:checked')].map((b) => b.value);
    out.conditions = $('conditions').value.split('\n').map((l) => l.split('|').map((x) => x.trim())).filter((p) => p[0])
      .map(([id, name, keywords, negative]) => ({id: id.toLowerCase(), name: name || id, keywords: keywords || '', negative: negative || ''}));
  }
  return out;
}
$('kind').onchange = () => { $('archbox').hidden = $('kind').value !== 'archetype'; showGroupBoxes(); };
$('q').oninput = () => { clearTimeout($('q')._t); $('q')._t = setTimeout(() => refresh(false), 200); };
$('sort').onchange = () => refresh(false);
$('showVariants').onchange = () => refresh(true);
$('order').onclick = () => { orderDir = orderDir === 'asc' ? 'desc' : 'asc'; $('order').textContent = orderDir === 'asc' ? '↑' : '↓'; refresh(false); };
$('save').onclick = async () => {
  const a = answers(); const name = $('name').value.trim() || a.name;
  if (!name) return alert('Name is required.');
  a.name = a.name || name;
  const {slug} = await api('/api/characters', {body: {name, slug: cur && !cur.sample ? cur.slug : '', answers: a, keywords: $('keywords').value, backstory: $('backstory').value,
    default_outfit: $('default_outfit').value.split(',').map((x) => x.trim()).filter(Boolean), negative_add: $('negative_add').value,
    weight: parseFloat($('weight').value) || 1.0, autofill: $('autofill').checked, ...classification(), ...((cur && cur.extra) || {})}});
  if (cur && cur.draft) await api('/api/drafts/' + cur.draft + '/accept', {body: {}});
  await open(slug);
};
$('dismiss').onclick = async () => {
  if (!cur || !cur.draft || !confirm('Dismiss this auto-draft? It will not be regenerated.')) return;
  await api('/api/drafts/' + cur.draft + '/dismiss', {body: {}});
  cur = null; $('editor').hidden = true; $('empty').hidden = false; refresh();
};
$('del').onclick = async () => {
  if (!cur || !cur.slug || cur.sample || !confirm('Delete this character?')) return;
  await api('/api/characters/' + cur.slug, {method: 'DELETE'});
  cur = null; $('editor').hidden = true; $('empty').hidden = false; refresh();
};
Promise.all([api('/api/questions'), api('/api/forms')]).then(([q, f]) => {
  QS = q; FORMS = f; buildForm();
  $('formBoxes').innerHTML = f.map((x) => `<label><input type="checkbox" value="${esc(x.id)}"> ${esc(x.name)}</label>`).join('');
  refresh();
});

// ---- linked images: extra pictures attached to this entry (other forges, other roles) ----
let linkMeta = null, linkRecs = [];
async function linkTarget() { return linkMeta || (linkMeta = await api('/api/link-target')); }
function linkBase() { return `/api/characters/${encodeURIComponent(cur.slug)}/images`; }
async function showLinked(c) {
  const box = $('linkbox');
  const reopen = $('linkform').hidden ? null : $('linkform').dataset.id;   // the open picture, put back after the rebuild
  $('linkformHome').appendChild($('linkform'));                              // the form must leave linkstrip before its innerHTML is rebuilt
  $('linkform').hidden = true;
  box.hidden = !c;
  if (!c) return;
  const slug = c.slug;
  let recs;
  try { recs = (await api(`/api/characters/${encodeURIComponent(slug)}/images`)).images; } catch (e) { box.hidden = true; return; }
  if (!cur || cur.slug !== slug) return;  // another entry was opened while this loaded
  linkRecs = recs;
  const t = await linkTarget(), ro = !!c.sample;
  $('linkinfo').textContent = recs.length ? `(${recs.length})` : '(none yet - add a file to a role below, or use Assign to... in another forge)';
  const rankable = !!t.rankable && !ro;
  const fig = (r, full, pos, numbered) => `<figure data-id="${esc(r.id)}" title="${esc(r.note)}"${rankable ? ' tabindex="0"' : ''}${numbered && pos === 1 ? ' class="best"' : ''}>${rankable ? '<button type="button" class="grip" aria-label="Drag to rank" title="Drag to rank (or Alt+Left / Alt+Right on the picture)">⋮⋮</button>' : ''}${numbered ? `<span class="rnum" title="Rank ${pos}${pos === 1 ? ' (best)' : ''}">${pos}</span>` : ''}<img src="${linkBase()}/${esc(r.id)}/file" alt="">${r.primary ? '<span class="pmark">face</span>' : ''}${r.tag ? esc(r.tag) + '<br>' : ''}<span class="vbadge ${esc(r.verdict)}">${esc(r.verdict)}</span>${ro ? '' : `<br><button type="button" class="small star" data-star="${esc(r.id)}" data-on="${r.star ? 1 : 0}" title="${r.star ? 'Unstar this picture' : 'Star this picture'}">${r.star ? '★' : '☆'} star</button><button type="button" class="small face" data-face="${esc(r.id)}" data-on="${r.primary ? 1 : 0}" title="${r.primary ? 'This is the face picture (sidebar thumbnail)' : 'Use as the face picture (sidebar thumbnail)'}">${r.primary ? '◉' : '○'} face</button>${full ? `<button type="button" class="small" data-replace="${esc(r.id)}" title="Swap this one for a new file; the old one goes to the trash and is deleted after 1 day">Replace</button>` : ''}`}</figure>`;
  $('linkstrip').innerHTML = buildSections(t.categories || t.roles.map((id) => ({id, label: id})), recs, t.max_per_role || 10).map((s) =>
    `<details class="lsec" data-role="${esc(s.id)}"${openRoles.has(s.id) ? ' open' : ''}><summary>${esc(headerText(s))}${s.full ? ' <span class="pmark">full - replace one</span>' : ''}</summary><div class="lstrip">${s.recs.map((r, i) => fig(r, s.full, i + 1, s.ranked)).join('') || (ro || !s.missing ? '<span class="muted">none yet</span>' : '')}${ro || !s.missing ? '' : `<button type="button" class="plusCard" data-plus="${esc(s.id)}" aria-label="Add a picture for ${esc(s.label)}: open PromptForge with matching keywords" title="${s.missing} empty slot${s.missing === 1 ? '' : 's'}: open PromptForge with the prompts filled in for ${esc(s.label)}"><svg class="plusCircle" viewBox="0 0 36 36" width="36" height="36" aria-hidden="true"><circle cx="18" cy="18" r="16" fill="none" stroke="currentColor" stroke-width="2"/><path d="M18 10v16M10 18h16" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg><span class="muted">${s.missing} empty</span></button>`}</div>${ro ? '' : s.full ? '<div class="muted">At 10/10: use Replace on a picture; the old file goes to history, nothing is deleted.</div>' : `<button type="button" class="small" data-add="${esc(s.id)}">Add file to ${esc(s.label)}</button>`}</details>`).join('');
  document.querySelectorAll('#linkstrip details').forEach((d) => d.addEventListener('toggle', () => { d.open ? openRoles.add(d.dataset.role) : openRoles.delete(d.dataset.role); }));
  document.querySelectorAll('#linkstrip figure').forEach((f) => f.onclick = (e) => { if (!e.target.closest('button')) openLinked(f.dataset.id); });
  if (rankable) wireRanking();
  document.querySelectorAll('#linkstrip [data-star]').forEach((b) => b.onclick = () => starLinked(b.dataset.star, b.dataset.on !== '1'));
  document.querySelectorAll('#linkstrip [data-face]').forEach((b) => b.onclick = () => setFace(b.dataset.face));
  document.querySelectorAll('#linkstrip [data-plus]').forEach((b) => b.onclick = () => sendToPromptForge(`${cur ? '/api/characters/' + encodeURIComponent(cur.slug) : ''}/slots/${encodeURIComponent(b.dataset.plus)}/send-to-promptforge`));
  document.querySelectorAll('#linkstrip [data-add]').forEach((b) => b.onclick = () => pickFile(b.dataset.add, null));
  document.querySelectorAll('#linkstrip [data-replace]').forEach((b) => b.onclick = () => pickFile(b.closest('details').dataset.role, b.dataset.replace));
  if (reopen && recs.some((r) => r.id === reopen)) await openLinked(reopen);   // a save or a star keeps the panel open on the same picture
}
const openRoles = new Set([DEFAULT_OPEN_ROLE]);

// ---- send to PromptForge: the server posts the hand-off (picture + prompt, or an empty slot), the browser then goes to PromptForge ----
async function sendToPromptForge(path) {
  if (!cur || !cur.slug) return;
  $('linkmsg').textContent = 'Sending to PromptForge...';
  let res;
  try { res = await api(path, {method: 'POST', body: {}}); } catch (err) { $('linkmsg').textContent = 'Could not send to PromptForge: ' + err.message; return; }
  const framed = window.parent !== window, go = handoffTarget(res, framed, location.hostname);
  if (!go) { $('linkmsg').textContent = 'PromptForge answered without a usable hand-off id.'; return; }
  $('linkmsg').textContent = 'Opening PromptForge...';
  if (go.kind === 'message') window.parent.postMessage(go.message, '*'); else location.href = go.url;
}

// ---- ranking: drag a picture (by its grip) to another slot of its own category; the order, left to right, is best to worst ----
const DRAG_START_PX = 6, DRAG_CANCEL_MARGIN = 24;
async function saveOrder(role, ids, focusId) {
  try { await api(`${linkBase()}/order`, {method: 'PUT', body: {role, ids}}); $('linkmsg').textContent = 'Order saved (left = best).'; }
  catch (err) {
    console.error('saveOrder failed', { role, ids, focusId }, err);
    $('linkmsg').textContent = 'Could not save the order: ' + err.message;
    // no rethrow: it would skip showLinked(cur) below, which redraws the strip from the server
  }
  await showLinked(cur);                                    // always show what the server holds (also restores the old order on an error)
  const f = focusId && document.querySelector(`#linkstrip figure[data-id="${focusId}"]`);
  if (f) f.focus();
}
function wireRanking() {
  document.querySelectorAll('#linkstrip .grip').forEach((g) => {
    g.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      const fig = g.closest('figure'), strip = fig.closest('.lstrip');
      const figs = [...strip.querySelectorAll('figure')], from = figs.indexOf(fig);
      const start = {x: e.clientX, y: e.clientY};
      let dragging = false, slot = from, mark = null;
      g.setPointerCapture(e.pointerId);
      const rects = () => figs.map((f) => { const r = f.getBoundingClientRect(); return {left: r.left, top: r.top, width: r.width, height: r.height}; });
      const inside = (x, y) => { const r = strip.getBoundingClientRect(); return x >= r.left - DRAG_CANCEL_MARGIN && x <= r.right + DRAG_CANCEL_MARGIN && y >= r.top - DRAG_CANCEL_MARGIN && y <= r.bottom + DRAG_CANCEL_MARGIN; };
      const drawMark = () => {
        mark = mark || Object.assign(document.createElement('div'), {className: 'dropmark'});
        const rs = rects(), sr = strip.getBoundingClientRect(), t = rs[Math.min(slot, rs.length - 1)];
        mark.style.left = ((slot >= rs.length ? t.left + t.width : t.left) - sr.left - 3) + 'px'; mark.style.top = (t.top - sr.top) + 'px'; mark.style.height = t.height + 'px';
        if (!mark.parentNode) strip.append(mark);
      };
      const move = (ev) => {
        if (!dragging && Math.hypot(ev.clientX - start.x, ev.clientY - start.y) < DRAG_START_PX) return;
        dragging = true; fig.classList.add('dragging');
        if (!inside(ev.clientX, ev.clientY)) { slot = null; if (mark) mark.remove(); return; }
        slot = insertSlot(rects(), ev.clientX, ev.clientY); drawMark();
      };
      const finish = async (ev) => {
        g.removeEventListener('pointermove', move); g.removeEventListener('pointerup', finish); g.removeEventListener('pointercancel', cancel);
        fig.classList.remove('dragging'); if (mark) mark.remove();
        if (!dragging || slot === null || ev.type === 'pointercancel') return;
        const ids = figs.map((f) => f.dataset.id), to = finalIndex(from, slot);
        if (to === from) return;
        await saveOrder(strip.closest('details').dataset.role, moveItem(ids, from, to), fig.dataset.id);
      };
      const cancel = (ev) => finish(ev);
      g.addEventListener('pointermove', move); g.addEventListener('pointerup', finish); g.addEventListener('pointercancel', cancel);
      e.preventDefault();
    });
  });
  document.querySelectorAll('#linkstrip .lstrip figure[tabindex]').forEach((fig) => fig.addEventListener('keydown', async (e) => {
    if (!e.altKey || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
    e.preventDefault();
    const strip = fig.closest('.lstrip'), ids = [...strip.querySelectorAll('figure')].map((f) => f.dataset.id), from = ids.indexOf(fig.dataset.id);
    const to = from + (e.key === 'ArrowLeft' ? -1 : 1);
    if (to < 0 || to >= ids.length) return;
    await saveOrder(strip.closest('details').dataset.role, moveItem(ids, from, to), fig.dataset.id);
  }));
}
// Star is a per-picture flag (record.star). It does not choose the face picture.
async function starLinked(id, on) {
  if (!cur || !cur.slug || cur.sample) return;
  try { await api(`${linkBase()}/${id}`, {method: 'PATCH', body: {star: on}}); $('linkmsg').textContent = on ? 'Starred.' : 'Unstarred.'; }
  catch (err) { console.error('starLinked failed', { id, on }, err); $('linkmsg').textContent = 'Could not change the star: ' + err.message; }
  await showLinked(cur); refresh(false);  // a failed PATCH still redraws from the server, so the strip shows the real star
}
// Face is the single picture per entry that the sidebar thumbnail follows (record.primary).
async function setFace(id) {
  if (!cur || !cur.slug || cur.sample) return;
  try { await api(`${linkBase()}/${id}`, {method: 'PATCH', body: {primary: true}}); $('linkmsg').textContent = 'Face picture set.'; }
  catch (err) { console.error('setFace failed', { id }, err); $('linkmsg').textContent = 'Could not set the face picture: ' + err.message; }
  await showLinked(cur); refresh(false);  // redraw from the server; the sidebar thumbnail follows primaryImage
}
let pending = null;  // {role, replace}: what the next chosen file is for
function pickFile(role, replaceId) { pending = {role, replace: replaceId}; $('linkFile').value = ''; $('linkFile').click(); }
$('linkFile').onchange = async () => {
  const f = $('linkFile').files[0];
  if (!f || !pending || !cur || !cur.slug || cur.sample) return;
  const {role, replace} = pending, old = linkRecs.find((r) => r.id === replace);
  const fd = new FormData();
  fd.append('image', f);
  for (const [k, v] of uploadFields(role, replace)) fd.append(k, v);
  let j;
  try { j = await api(linkBase(), {body: fd}); } catch (err) { $('linkmsg').textContent = /full/.test(err.message) ? `${role} is full (10/10): use Replace on one of its pictures.` : 'Upload failed: ' + err.message; return; }
  openRoles.add(role);
  $('linkmsg').textContent = old ? replaceMessage(old, j) : `Added ${j.file}.`;
  await showLinked(cur); refresh(false);
};
async function openLinked(id) {
  const r = linkRecs.find((x) => x.id === id), t = await linkTarget(), ro = !!(cur && cur.sample);
  if (!r) return;
  document.querySelectorAll('#linkstrip figure').forEach((f) => f.classList.toggle('on', f.dataset.id === id));
  const opts = (list, v) => list.map((x) => `<option${x === v ? ' selected' : ''}>${esc(x)}</option>`).join('');
  $('linkRole').innerHTML = opts(t.roles, r.role); $('linkVerdict').innerHTML = opts(t.verdicts, r.verdict);
  $('linkTag').value = r.tag || ''; $('linkNote').value = r.note || '';
  $('linkbig').src = `${linkBase()}/${r.id}/file`;
  $('linkSource').textContent = r.source && r.source.file ? `from ${r.source.forge || 'a forge'}: ${r.source.file}` : '';
  ['linkRole', 'linkVerdict', 'linkTag', 'linkNote'].forEach((k) => { $(k).disabled = ro; });
  $('linkSave').hidden = ro; $('linkDel').hidden = ro; $('linkSend').hidden = false;   // samples can be sent too: nothing is written here
  $('linkform').dataset.id = id;
  const role = panelSlot(linkRecs, id), strip = role && document.querySelector(`#linkstrip details[data-role="${CSS.escape(role)}"]`);
  document.querySelectorAll('#linkstrip details.haspanel').forEach((d) => d.classList.remove('haspanel'));
  if (strip) { strip.open = true; strip.classList.add('haspanel'); openRoles.add(role); strip.querySelector('.lstrip').after($('linkform')); }   // directly under the picture's own category; haspanel gives that section the full row
  $('linkform').hidden = false;
  $('linkform').scrollIntoView({block: 'nearest'});
}
$('linkform').onsubmit = async (e) => {
  e.preventDefault();
  if (!cur || !cur.slug || cur.sample) return;
  try { await api(`${linkBase()}/${$('linkform').dataset.id}`, {method: 'PATCH', body: {role: $('linkRole').value, tag: $('linkTag').value, note: $('linkNote').value, verdict: $('linkVerdict').value}}); } catch (err) { return alert('Save failed: ' + err.message); }
  await showLinked(cur);
  $('linkmsg').textContent = 'Saved.';
};
$('linkSend').onclick = () => { if (cur && cur.slug && $('linkform').dataset.id) sendToPromptForge(`/api/characters/${encodeURIComponent(cur.slug)}/images/${encodeURIComponent($('linkform').dataset.id)}/send-to-promptforge`); };
$('linkDel').onclick = async () => {
  if (!cur || !cur.slug || cur.sample || !confirm('Remove this picture? It is deleted after 1 day. The neutral image and the source picture are not touched.')) return;
  try { await api(`${linkBase()}/${$('linkform').dataset.id}`, {method: 'DELETE'}); } catch (err) { return alert('Remove failed: ' + err.message); }
  $('linkform').hidden = true;   // a removed picture's panel closes; showLinked below must not reopen it
  await showLinked(cur);
};
const linkZoom = $('linkzoom'), linkZoomImg = linkZoom.querySelector('img');
$('linkbig').onclick = () => { linkZoomImg.src = $('linkbig').src; linkZoom.dataset.mode = 'fit'; linkZoom.hidden = false; linkZoom.scrollTop = 0; linkZoom.scrollLeft = 0; };   // the same file, enlarged: the panel picture is only a window onto it
linkZoomImg.onclick = () => { linkZoom.dataset.mode = nextZoom(linkZoom.dataset.mode); };
linkZoom.onclick = (e) => { if (e.target === linkZoom) linkZoom.hidden = true; };
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !linkZoom.hidden) linkZoom.hidden = true; });
$('linkClose').onclick = () => { $('linkform').hidden = true; document.querySelectorAll('#linkstrip details.haspanel').forEach((d) => d.classList.remove('haspanel')); document.querySelectorAll('#linkstrip figure').forEach((f) => f.classList.remove('on')); };
