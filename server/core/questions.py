"""The character design question set.

Source of truth is `data/questions.json`, shared with the Agent Manager task sources in
`am/` (which read the same file), so the section list can't drift between the app and the
pipeline. Sections are ordered; `core` sections are the fast-sketch minimum, `optional`
ones (D&D sheet, living-character hooks) are never auto-drafted. Origin:
SecondBrain/Characters/CharacterForge.md ("Comprehensive character design question list").
"""

import json
import os

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                     "data", "questions.json")

with open(_PATH, encoding="utf-8") as _fh:
    _RAW = json.load(_fh)

# Internal shape used by jobs.py / store: questions as (id, prompt) tuples.
SECTIONS = [{"id": s["id"], "title": s["title"], "core": s.get("core", False),
             "optional": s.get("optional", False),
             "questions": [(q["id"], q["prompt"]) for q in s["questions"]]} for s in _RAW]

SECTION_BY_ID = {s["id"]: s for s in SECTIONS}
QUESTION_IDS = {q[0] for s in SECTIONS for q in s["questions"]}


def as_json():
    return _RAW
