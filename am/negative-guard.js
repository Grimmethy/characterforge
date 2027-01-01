// Pure negative-tag guard, shared by the regeneration prompt writer. No model call, no filesystem, no imports.
// A negative tag that names something the description mentions removes that thing from the redraw, and the image generator
// cannot read "no X" or "without X", so both kinds of tag are dropped here.

// Words that carry no meaning on their own and are ignored when comparing tags with a description.
const STOP_WORDS = ['a', 'an', 'the', 'of', 'and', 'with', 'in', 'on', 'to', 'its', 'no', 'without', 'very', 'too'];
const STOP = new Set(STOP_WORDS);

// Art-style and medium words. A style named in the description is appended to the positive prompt when it is missing.
const STYLE_WORDS = ['watercolor', 'watercolour', 'gouache', 'painterly', 'brushwork', 'sketch', 'sketchy', 'ink', 'pencil', 'illustration'];

// Lowercased content words of a text: parentheses and ":weight" suffixes removed, split on non-alphanumerics, STOP_WORDS removed.
function contentWords(text) {
  if (text == null) return [];
  return String(text).toLowerCase()
    .replace(/[()]/g, ' ')
    .replace(/:[0-9.]+/g, ' ')
    .split(/[^a-z0-9]+/)
    .filter((w) => w && !STOP.has(w));
}

// Drops every negative tag that shares a content word with the description. Tags whose words do not appear in the
// description are kept. Returns a new array; the input is not mutated.
function dropDescriptionNegatives(negatives, description) {
  if (!Array.isArray(negatives)) throw new TypeError('negatives must be an array');
  const descWords = new Set(contentWords(description));
  return negatives.filter((tag) => !contentWords(tag).some((w) => descWords.has(w)));
}

// Drops tags that begin with the word "no" or "without". Whole-word match: "north light" and "nothing" are kept.
function dropNegationTags(negatives) {
  if (!Array.isArray(negatives)) throw new TypeError('negatives must be an array');
  return negatives.filter((tag) => !/^(no|without)\b/i.test(String(tag).trim()));
}

// Appends each style word named in the description that the positive prompt does not already contain.
// Returns the positive prompt unchanged when nothing is missing.
function ensureStyleWords(positive, description) {
  const base = String(positive == null ? '' : positive);
  const have = new Set(contentWords(base));
  const descWords = contentWords(description);
  const missing = [];
  for (const w of descWords) {
    if (STYLE_WORDS.includes(w) && !have.has(w) && !missing.includes(w)) missing.push(w);
  }
  if (!missing.length) return base;
  return [base.trim(), ...missing].filter(Boolean).join(', ');
}

module.exports = { STOP_WORDS, dropDescriptionNegatives, dropNegationTags, ensureStyleWords };
