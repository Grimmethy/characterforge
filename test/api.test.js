'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { makeApi } = require('../web/api.js');

// A fake fetch that records the init the browser would receive, and answers from a table.
function fake(status, json) {
  const calls = [];
  const fetchFn = async (url, init) => { calls.push({ url, init }); return { ok: status < 400, status, statusText: 'ST', json: async () => { if (json === undefined) throw new Error('not json'); return json; } }; };
  return { calls, api: makeApi(fetchFn) };
}

test('POST body goes out as a JSON STRING with a JSON content type (the "[object Object]" regression)', async () => {
  const { calls, api } = fake(200, { job_id: 'x' });
  await api('/api/interview/section', { body: { seed: 's', section: 'identity', answers: { name: 'Cindy' }, priority: 'low' } });
  const { init } = calls[0];
  assert.strictEqual(typeof init.body, 'string');
  assert.deepStrictEqual(JSON.parse(init.body), { seed: 's', section: 'identity', answers: { name: 'Cindy' }, priority: 'low' });
  assert.strictEqual(init.method, 'POST');
  assert.strictEqual(init.headers['Content-Type'], 'application/json');
});

test('an empty-object body is still sent (accept/dismiss/import post {})', async () => {
  const { calls, api } = fake(200, {});
  await api('/api/import', { body: {} });
  assert.strictEqual(calls[0].init.body, '{}');
  assert.strictEqual(calls[0].init.method, 'POST');
});

test('a File/Blob body is sent raw with its own content type, not JSON-encoded (image upload)', async () => {
  const { calls, api } = fake(200, {});
  const blob = new Blob(['abc'], { type: 'image/png' });
  await api('/api/characters/x/image', { body: blob });
  assert.strictEqual(calls[0].init.body, blob);
  assert.strictEqual(calls[0].init.method, 'PUT');
  assert.strictEqual(calls[0].init.headers['Content-Type'], 'image/png');
});

test('requests without a body pass through untouched (GET, DELETE)', async () => {
  const { calls, api } = fake(200, {});
  await api('/api/characters');
  await api('/api/characters/x', { method: 'DELETE' });
  assert.strictEqual(calls[0].init.body, undefined);
  assert.strictEqual(calls[0].init.method, undefined);
  assert.strictEqual(calls[1].init.method, 'DELETE');
  assert.strictEqual(calls[1].init.body, undefined);
});

test('errors surface the server message, falling back to status text for non-JSON replies', async () => {
  await assert.rejects(fake(400, { error: 'unknown section' }).api('/x', { body: {} }), /unknown section/);
  await assert.rejects(fake(502, undefined).api('/x'), /ST/);
});

test('app.js never calls fetch directly: every request goes through the tested helper', () => {
  const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'app.js'), 'utf8');
  const direct = src.split('\n').filter((l) => /\bfetch\s*\(/.test(l) && !l.includes('makeApi(fetch)'));
  assert.deepStrictEqual(direct, []);
});

test('a FormData body is sent as multipart: POST, no JSON header, the form passed through untouched', async () => {
  const { calls, api } = fake(201, { file: 'pose-01.png' });
  const fd = new FormData();
  fd.append('role', 'pose');
  const out = await api('/api/characters/x/images', { body: fd });
  assert.deepStrictEqual(out, { file: 'pose-01.png' });
  assert.strictEqual(calls[0].init.method, 'POST');
  assert.strictEqual(calls[0].init.body, fd);
  assert.strictEqual(calls[0].init.headers, undefined);
});
