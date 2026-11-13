'use strict';

// The info panel shows the picture large, and clicking it opens a full-screen view with a click-to-zoom to the file's own size (web/index.html, web/style.css, web/app.js, web/linked-sections.js).
// nextZoom is pure; the handlers are run against a tiny fake DOM; the markup and the styles are checked as text. The real look is checked in a browser (see the task text).

const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { nextZoom } = require('../web/linked-sections.js');

const read = (f) => fs.readFileSync(path.join(__dirname, '..', 'web', f), 'utf8');

test('nextZoom toggles between fit and full, and anything else starts at full', () => {
  assert.strictEqual(nextZoom('fit'), 'full');
  assert.strictEqual(nextZoom('full'), 'fit');
  assert.strictEqual(nextZoom(undefined), 'full');
  assert.strictEqual(nextZoom(''), 'full');
});

test('index.html has the hidden #linkzoom overlay with one picture, outside the form so moving the panel never moves it', () => {
  const h = read('index.html');
  const form = h.indexOf('<form id="linkform"'), formEnd = h.indexOf('</form>', form), zoom = h.indexOf('id="linkzoom"');
  assert.ok(zoom > formEnd, 'the overlay comes after the form closes');
  const tag = h.slice(h.lastIndexOf('<div', zoom), h.indexOf('>', zoom) + 1);
  assert.match(tag, /data-mode="fit"/);
  assert.match(tag, /\bhidden\b/);
  assert.match(h.slice(zoom, zoom + 300), /<img /);
});

test('style.css: the panel picture is large and flexible, the fields column is fixed, the phone layout stacks them, and the overlay fits then goes full size', () => {
  const c = read('style.css');
  assert.match(c, /#linkbig,#linkstrip #linkbig\{flex:0 1 auto;min-width:0;width:auto;height:auto;max-width:calc\(100% - 280px\);max-height:78vh;object-fit:contain;/);   // '#linkstrip #linkbig' because '#linkstrip img' (a 96x124 cropped thumbnail) would otherwise win: the panel sits inside the strip
  assert.doesNotMatch(c, /#linkbig\{width:260px/);
  assert.match(c, /\.linkfields\{flex:0 0 260px\}/);
  assert.match(c, /@media \(max-width:860px\)\{#linkform\{flex-direction:column\}#linkbig,#linkstrip #linkbig\{flex:none;width:100%;max-width:100%\}\.linkfields\{flex:none\}\}/);
  assert.match(c, /#linkzoom\{position:fixed;inset:0;z-index:50;display:flex;overflow:auto;/);
  assert.match(c, /#linkzoom\[hidden\]\{display:none\}/);
  assert.match(c, /#linkzoom img\{margin:auto;max-width:96vw;max-height:96vh;/);
  assert.match(c, /#linkzoom\[data-mode="full"\] img\{max-width:none;max-height:none;/);
});

// run the zoom handlers of web/app.js against a fake DOM: the lines between the linkZoom setup and the linkClose handler
function zoomWorld() {
  const src = read('app.js');
  const a = src.indexOf("const linkZoom = $('linkzoom')"), b = src.indexOf("$('linkClose').onclick");
  assert.ok(a > 0 && b > a, 'the zoom handlers are in app.js');
  const mk = (extra = {}) => ({ hidden: true, dataset: {}, scrollTop: 9, scrollLeft: 9, src: '', onclick: null, ...extra });
  const img = mk(), zoom = mk({ querySelector: () => img }), big = mk({ src: '/api/characters/x/images/abc/file' });
  const keys = [];
  const doc = { addEventListener: (ev, fn) => keys.push([ev, fn]) };
  const ctx = vm.createContext({ $: (id) => ({ linkzoom: zoom, linkbig: big }[id]), document: doc, nextZoom });
  vm.runInContext(src.slice(a, b), ctx);
  return { zoom, img, big, press: (key) => keys.forEach(([ev, fn]) => ev === 'keydown' && fn({ key })) };
}

test('clicking the panel picture opens the overlay on the same file, fitted and scrolled to the top', () => {
  const w = zoomWorld();
  w.zoom.dataset.mode = 'full';
  w.big.onclick();
  assert.strictEqual(w.img.src, '/api/characters/x/images/abc/file');
  assert.strictEqual(w.zoom.hidden, false);
  assert.strictEqual(w.zoom.dataset.mode, 'fit');
  assert.deepStrictEqual([w.zoom.scrollTop, w.zoom.scrollLeft], [0, 0]);
});

test('clicking the enlarged picture toggles fit and full size; it does not close', () => {
  const w = zoomWorld();
  w.big.onclick();
  w.img.onclick();
  assert.strictEqual(w.zoom.dataset.mode, 'full');
  w.img.onclick();
  assert.strictEqual(w.zoom.dataset.mode, 'fit');
  assert.strictEqual(w.zoom.hidden, false);
});

test('clicking the dark backdrop closes it, clicking anything inside does not; Escape closes it only while open', () => {
  const w = zoomWorld();
  w.big.onclick();
  w.zoom.onclick({ target: w.img });
  assert.strictEqual(w.zoom.hidden, false);
  w.zoom.onclick({ target: w.zoom });
  assert.strictEqual(w.zoom.hidden, true);
  w.big.onclick();
  w.press('Enter');
  assert.strictEqual(w.zoom.hidden, false);
  w.press('Escape');
  assert.strictEqual(w.zoom.hidden, true);
  w.press('Escape');
  assert.strictEqual(w.zoom.hidden, true);
});
