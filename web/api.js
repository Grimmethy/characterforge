'use strict';

// The UI's one fetch helper, kept in its own file (no DOM) so node tests can exercise it with
// a fake fetch. A `body` option is sent as JSON with POST by default; anything else (GET,
// DELETE with no body) is passed through untouched.
//
// History: this once spread `...opts` AFTER building the JSON body, which overwrote the
// stringified body with the raw object, so the browser sent "[object Object]" and every POST
// failed server-side validation ("unknown section", "name is required"). Tests missed it because
// they called the Flask routes directly; test/api.test.js now pins the wire format.
function makeApi(fetchFn) {
  return async function api(path, opts = {}) {
    const init = { ...opts };
    if (typeof Blob !== 'undefined' && opts.body instanceof Blob) {
      // A file upload: send the bytes as they are, typed by the file (never JSON-encode a Blob).
      init.method = opts.method || 'PUT';
      init.headers = { 'Content-Type': opts.body.type || 'application/octet-stream', ...(opts.headers || {}) };
    } else if (typeof FormData !== 'undefined' && opts.body instanceof FormData) {
      // A multipart form (a file plus fields): the browser sets the boundary header itself, so none is added.
      init.method = opts.method || 'POST';
    } else if (opts.body !== undefined) {
      init.method = opts.method || 'POST';
      init.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
      init.body = JSON.stringify(opts.body);
    }
    const r = await fetchFn(path, init);
    let j = null;
    try { j = await r.json(); } catch (e) { /* non-JSON error page: fall through to statusText */ }
    if (!r.ok) throw new Error((j && j.error) || r.statusText || `HTTP ${r.status}`);
    return j;
  };
}

if (typeof module !== 'undefined' && module.exports) module.exports = { makeApi };
