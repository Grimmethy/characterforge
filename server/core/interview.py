"""The interview pass: seed idea in, drafted answers out, human edits before saving.

Same shape as ScriptForge's brief-to-treatment pass, broken into narrow turns: one call
per section, each seeing the seed plus answers already fixed (drafted earlier or
hand-written) so later sections stay consistent with earlier ones. Drafts are proposals;
nothing is saved here.
"""

import json

from . import llm
from .questions import SECTION_BY_ID

SYSTEM = ("You are a character designer helping an author flesh out a character from a short "
          "seed idea. Answer each question concisely (1-3 sentences), in the author's tone, "
          "consistent with everything already decided. Invent specifics rather than hedging. "
          "Reply with ONLY a JSON object mapping each question id to its answer string.")


def _known(answers):
    return "\n".join(f"- {k}: {v}" for k, v in answers.items() if str(v).strip()) or "(nothing yet)"


def draft_section(seed, section_id, answers):
    """Draft answers for one section. Returns {question_id: text}; never overwrites
    questions the caller already answered (they are passed back untouched by the UI)."""
    sec = SECTION_BY_ID[section_id]
    todo = [q for q in sec["questions"] if not str(answers.get(q[0], "")).strip()]
    if not todo:
        return {}
    qs = "\n".join(f"- {qid}: {prompt}" for qid, prompt in todo)
    user = (f"Seed idea: {seed}\n\nAlready decided:\n{_known(answers)}\n\n"
            f"Section: {sec['title']}\nQuestions:\n{qs}\n\nJSON only.")
    raw = llm.chat(SYSTEM, user, want_json=True)
    data = json.loads(raw)
    ids = {q[0] for q in todo}
    return {k: str(v).strip() for k, v in data.items() if k in ids and str(v).strip()}


def draft_text(kind, name, answers):
    """Derive `keywords` (Danbooru-style tag block) or `backstory` (prose) from answers."""
    if kind == "keywords":
        system = ("Convert a character's appearance notes into a comma-separated Danbooru-style "
                  "tag list for an image model: lead with count/species tags (e.g. 1girl, anthro), "
                  "then traits, clothing, props, palette. Use (tag:1.2) weights sparingly for the "
                  "defining features. Output ONLY the tag list.")
        keys = ("name", "species", "age", "pronouns", "hook", "silhouette", "build", "clothing",
                "palette", "iconography", "species_traits")
    else:
        system = ("Write a compelling 3-5 paragraph narrative backstory for this character, in "
                  "third person, weaving together their origin, formative event, relationships, "
                  "motivations, flaws and secrets. Stay consistent with the notes; do not add "
                  "contradicting facts. Output ONLY the prose.")
        keys = tuple(a for a in answers if a not in ("dnd_class", "alignment", "abilities_scores",
                                                     "proficiencies", "equipment", "spells",
                                                     "combat_stats"))
    notes = "\n".join(f"- {k}: {answers[k]}" for k in keys if str(answers.get(k, "")).strip())
    return llm.chat(system, f"Character: {name}\nNotes:\n{notes}").strip()
