'use strict';

// The info panel opens directly under the category of the clicked picture and survives a re-render (web/app.js, web/index.html).
// panelSlot is pure and tested directly; the DOM wiring is checked structurally here and in a real browser (see the task text).

const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { panelSlot } = require('../web/linked-sections.js');

const read = (f) => fs.readFileSync(path.join(__dirname, '..', 'web', f), 'utf8');
const recs = [{ id: 'aaaaaaaaaaa1', role: 'pose' }, { id: 'aaaaaaaaaaa2', role: 'outfit' }];

test('panelSlot names the role section the picture belongs to, or null', () => {
  assert.strictEqual(panelSlot(recs, 'aaaaaaaaaaa2'), 'outfit');
  assert.strictEqual(panelSlot(recs, 'aaaaaaaaaaa1'), 'pose');
  assert.strictEqual(panelSlot(recs, 'ffffffffffff'), null);
  assert.strictEqual(panelSlot([], 'aaaaaaaaaaa1'), null);
  assert.strictEqual(panelSlot(undefined, 'aaaaaaaaaaa1'), null);
});

test('index.html keeps the form inside a linkformHome holder placed after linkstrip', () => {
  const h = read('index.html');
  const strip = h.indexOf('id="linkstrip"'), home = h.indexOf('id="linkformHome"'), form = h.indexOf('id="linkform"');
  assert.ok(strip > 0 && home > strip && form > home);
  assert.ok(h.indexOf('</form>') < h.indexOf('</div>', h.indexOf('</form>')) && h.slice(form, h.indexOf('</form>')).indexOf('id="linkformHome"') < 0);
});

test('showLinked moves the form out of linkstrip before the rebuild and reopens the same picture after it', () => {
  const a = read('app.js');
  const start = a.indexOf('async function showLinked'), end = a.indexOf('const openRoles');
  const body = a.slice(start, end);
  const move = body.indexOf("$('linkformHome').appendChild($('linkform'))"), rebuild = body.indexOf("$('linkstrip').innerHTML =");
  assert.ok(move > 0 && rebuild > move, 'the form leaves linkstrip first');
  const remember = body.indexOf("const reopen = $('linkform').hidden ? null"), reopenCall = body.indexOf('await openLinked(reopen)');
  assert.ok(remember > 0 && remember < move, 'the open picture is remembered before the form is moved');
  assert.ok(reopenCall > rebuild, 'it is reopened after the strips exist');
  assert.match(body, /recs\.some\(\(r\) => r\.id === reopen\)/);
});

test('openLinked puts the form directly under the picture\'s own role strip and keeps that section open', () => {
  const a = read('app.js');
  const body = a.slice(a.indexOf('async function openLinked'), a.indexOf("$('linkform').onsubmit"));
  assert.match(body, /panelSlot\(linkRecs, id\)/);
  assert.match(body, /querySelector\('\.lstrip'\)\.after\(\$\('linkform'\)\)/);
  assert.match(body, /openRoles\.add\(role\)/);
  assert.match(body, /scrollIntoView\(\{block: 'nearest'\}\)/);
});

test('the section holding the panel takes the full row, and closing the panel gives it back', () => {
  const a = read('app.js'), c = read('style.css');
  const open = a.slice(a.indexOf('async function openLinked'), a.indexOf("$('linkform').onsubmit"));
  assert.match(open, /details\.haspanel'\)\.forEach\(\(d\) => d\.classList\.remove\('haspanel'\)\)/);
  assert.match(open, /strip\.classList\.add\('haspanel'\)/);
  assert.match(a.slice(a.indexOf("$('linkClose').onclick")), /^\$\('linkClose'\)\.onclick = \(\) => \{[^\n]*classList\.remove\('haspanel'\)/);
  assert.match(c, /\.lsec\.haspanel\{flex:1 1 100%;min-width:0\}/);
});

test('save keeps the panel open and says Saved; remove closes it before the re-render', () => {
  const a = read('app.js');
  const save = a.slice(a.indexOf("$('linkform').onsubmit"), a.indexOf("$('linkDel').onclick"));
  assert.match(save, /await showLinked\(cur\);\s*\n\s*\$\('linkmsg'\)\.textContent = 'Saved\.'/);
  assert.ok(save.indexOf('hidden = true') < 0, 'save does not hide the form');
  const del = a.slice(a.indexOf("$('linkDel').onclick"), a.indexOf("$('linkClose').onclick"));
  assert.ok(del.indexOf("$('linkform').hidden = true") > 0 && del.indexOf("$('linkform').hidden = true") < del.indexOf('await showLinked(cur)'));
});

test('the panel is full width on a phone', () => {
  const c = read('style.css');
  assert.match(c, /@media \(max-width:860px\)\{#linkform\{flex-direction:column\}#linkbig,#linkstrip #linkbig\{flex:none;width:100%;max-width:100%\}\.linkfields\{flex:none\}\}/);
  assert.match(c, /\.lsec #linkform\{/);
});
