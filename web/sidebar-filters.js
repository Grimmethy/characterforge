'use strict';

// Pure helpers for the sidebar's Filters block (no DOM, so node tests can run them).
// The filter dropdowns, sort, image filter and tools sit behind one "Filters" toggle so the
// character list gets the sidebar height; the search box stays outside it.

const SHORT_WINDOW = 800;  // windows shorter than this start collapsed
const STORE_KEY = 'characterforge.filtersOpen';

// Open or closed on load: a remembered choice ('1' open, '0' closed) wins, otherwise open on tall windows only.
function initialOpen(innerHeight, stored) {
  if (stored === '1') return true;
  if (stored === '0') return false;
  return innerHeight >= SHORT_WINDOW;
}

// How many filters are narrowing the list: facet dropdowns with a value, the image filter, and shown variants.
function activeCount({ facetValues = [], image = '', variants = false }) {
  return facetValues.filter(Boolean).length + (image ? 1 : 0) + (variants ? 1 : 0);
}

function summaryText(n) { return n ? `Filters (${n} active)` : 'Filters'; }

if (typeof module !== 'undefined' && module.exports) module.exports = { initialOpen, activeCount, summaryText, SHORT_WINDOW, STORE_KEY };
