'use strict';
const $ = (id) => document.getElementById(id);
let QS = [], cur = null; // cur = {slug, sample}
const api = async (path, opts) => {
  const r = await fetch(path, opts && opts.body ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(opts.body), ...opts} : opts);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
};
const areas = () => [...document.querySelectorAll('#sections textarea')];
const answers = () => Object.fromEntries(areas().map((t) => [t.dataset.q, t.value.trim()]).filter(([, v]) => v));

function buildForm() {
  $('sections').innerHTML = QS.map((s) => `<details class="section" ${s.core ? 'open' : ''}><summary>${s.title}${s.optional ? ' <span class="muted">(optional)</span>' : ''}
    <button class="small" data-sec="${s.id}">Draft</button></summary>${s.questions.map((q) =>
    `<div class="q"><label>${q.prompt}</label><textarea rows="2" data-q="${q.id}"></textarea></div>`).join('')}</details>`).join('');
  document.querySelectorAll('button[data-sec]').forEach((b) => b.onclick = (e) => { e.preventDefault(); draft(b.dataset.sec, b); });
}

async function refresh() {
  const list = await api('/api/characters');
  $('list').innerHTML = list.map((c) => `<div class="item ${cur && cur.slug === c.slug ? 'on' : ''}" data-s="${c.slug}">${c.name}${c.sample ? ' ·sample' : ''}<small>${c.hook || ''}</small></div>`).join('');
  document.querySelectorAll('.item').forEach((el) => el.onclick = () => open(el.dataset.s));
  const cfg = await api('/api/config');
  $('status').textContent = `${cfg.pending_jobs} interview job(s) queued in Agent Manager`;
}

function fill(c) {
  $('editor').hidden = false; $('empty').hidden = true;
  $('name').value = c.name || ''; $('keywords').value = c.keywords || ''; $('backstory').value = c.backstory || '';
  areas().forEach((t) => { t.value = (c.answers || {})[t.dataset.q] || ''; t.parentElement.classList.remove('drafted'); });
  $('badge').hidden = !c.sample; $('del').hidden = !c.slug || c.sample;
}
async function open(slug) { const c = await api('/api/characters/' + slug); cur = {slug: c.slug, sample: c.sample}; fill(c); refresh(); }

// Interview drafts run as Agent Manager tasks (CharacterForge never calls a model): file a
// job, then poll its result. Queue latency is minutes, not seconds, so the button shows
// "queued" and the UI stays usable meanwhile.
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function runJob(start) {
  const {job_id} = await start();
  if (!job_id) return null; // nothing left to draft
  for (;;) {
    const st = await api('/api/interview/job/' + job_id);
    if (st.status === 'done') return st;
    if (st.status === 'error') throw new Error(st.error || 'job failed');
    await sleep(4000);
  }
}
async function withBusy(btn, label, fn) {
  const old = btn.textContent; btn.disabled = true; btn.textContent = label;
  try { return await fn(); } catch (e) { alert('Draft failed: ' + e.message); } finally { btn.disabled = false; btn.textContent = old; }
}

async function draft(sectionId, btn) {
  const seed = $('seed').value.trim() || `${$('name').value} ${answers().hook || ''}`.trim();
  if (!seed) return alert('Add a seed idea or a name first.');
  await withBusy(btn, 'queued…', async () => {
    const st = await runJob(() => api('/api/interview/section', {body: {seed, section: sectionId, answers: answers()}}));
    if (!st) return;
    for (const [q, v] of Object.entries(st.drafts)) {
      const t = document.querySelector(`textarea[data-q="${q}"]`);
      if (t && !t.value.trim()) { t.value = v; t.parentElement.classList.add('drafted'); }
    }
    if (st.drafts.name && !$('name').value) $('name').value = st.drafts.name;
  });
}

async function gen(kind, btn) {
  await withBusy(btn, 'queued…', async () => {
    const st = await runJob(() => api('/api/interview/text', {body: {kind, name: $('name').value, answers: answers()}}));
    if (st) $(kind).value = st.text;
  });
}

$('new').onclick = () => { cur = {slug: '', sample: false}; fill({answers: {}}); $('seed').value = ''; };
$('draftAll').onclick = async () => {
  // Independent queued tasks: file every section at once (each sees the seed + current
  // answers), rather than serializing minutes of queue latency eleven times over.
  const b = $('draftAll'); b.disabled = true;
  await Promise.all(QS.filter((s) => !s.optional).map((s) => draft(s.id, document.querySelector(`button[data-sec="${s.id}"]`))));
  b.disabled = false;
};
$('genKw').onclick = (e) => gen('keywords', e.target);
$('genBs').onclick = (e) => gen('backstory', e.target);
$('save').onclick = async () => {
  const a = answers(); const name = $('name').value.trim() || a.name;
  if (!name) return alert('Name is required.');
  a.name = a.name || name;
  const {slug} = await api('/api/characters', {body: {name, slug: cur && !cur.sample ? cur.slug : '', answers: a, keywords: $('keywords').value, backstory: $('backstory').value}});
  await open(slug);
};
$('del').onclick = async () => {
  if (!cur || !cur.slug || cur.sample || !confirm('Delete this character?')) return;
  await api('/api/characters/' + cur.slug, {method: 'DELETE'});
  cur = null; $('editor').hidden = true; $('empty').hidden = false; refresh();
};
api('/api/questions').then((q) => { QS = q; buildForm(); refresh(); });
