'use strict';
// The dashboard tab script must ask agent-manager to start the CharacterForge process
// before embedding it; otherwise a cold :7433 shows a blank iframe (found 2026-10-12).
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

function loadRenderer(fetchImpl) {
  let renderer;
  const main = { innerHTML: '', querySelector: () => null };
  const sandbox = {
    registerPluginTabRenderer: (key, fn) => { assert.strictEqual(key, 'characterforge'); renderer = fn; },
    document: { getElementById: () => main },
    location: { hostname: 'localhost' },
    escapeAttr: (s) => s,
    fetch: fetchImpl,
  };
  const src = fs.readFileSync(path.join(__dirname, '..', 'ui', 'characterforge-tab.js'), 'utf8');
  new Function(...Object.keys(sandbox), src)(...Object.values(sandbox));
  return { renderer, main };
}

test('tab POSTs ensure-started before embedding the iframe', async () => {
  const calls = [];
  const { renderer, main } = loadRenderer(async (url, opts) => { calls.push([url, opts && opts.method]); return {}; });
  await renderer();
  assert.deepStrictEqual(calls, [['/api/plugins/characterforge/ensure-started', 'POST']]);
  assert.match(main.innerHTML, /iframe[^>]*src="http:\/\/localhost:7433\/"/);
});

test('tab still embeds the iframe when the dashboard core route is unreachable', async () => {
  const { renderer, main } = loadRenderer(async () => { throw new Error('down'); });
  await renderer();
  assert.match(main.innerHTML, /characterforge-frame/);
});
