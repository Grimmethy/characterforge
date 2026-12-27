"""Fold pre-existing characters into CharacterForge.

CharacterForge is the canonical character store and an EARLIER step in the design process
than PromptForge, so the characters that already exist elsewhere are imported once and
edited here from then on:

  promptforge  PromptForge's YAML presets (data/characters/*.yaml): the keyword `base`
               becomes `## Keywords`; `weight`, `default_outfit`, `negative_add` carry over.
  secondbrain  Character sketches in the vault (Characters/*.md): a `## Keywords` block
               and/or a "Character concept" note. Non-character notes (design docs, task
               notes) are recognized and skipped.

Deterministic, no model call. IDEMPOTENT and NON-DESTRUCTIVE: a character whose slug already
exists (user or sample) is skipped, and neither source is ever modified or deleted.
Imported characters are flagged `autofill: true`, which opts them in to the
`character_autofill` Agent Manager source (it fills their BLANK sections as a proposal a
human accepts); hand-authored characters are not auto-filled unless you turn that on.
"""

import logging
import os
import re

import yaml

from . import store

logger = logging.getLogger(__name__)

# The other repos are looked for beside this one; the environment variables override that.
SIBLINGS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PF_DIR = os.environ.get("PROMPTFORGE_CHARACTERS_DIR") or os.path.join(
    os.environ.get("PROMPTFORGE_DATA_DIR") or next(
        (p for p in (os.path.join(SIBLINGS, "promptforge-manual", "data"),) if os.path.isdir(p)), os.path.join(SIBLINGS, "promptforge", "data")), "characters")
SB_DIR = os.path.join(os.environ.get("SECOND_BRAIN_DIR") or os.path.join(SIBLINGS, "SecondBrain"), "Characters")

MAX_NOTE_CHARS = 6000  # bigger vault notes are documents, not character sketches


def _norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def looks_like_character_note(text):
    """A `## Keywords` heading (the PromptForge sheet shape) or the brain-dump sorter's
    "Character concept" label. Kept in sync with am/character-autofill.js."""
    return bool(re.search(r"^#{1,6}\s*keywords?\s*$", text, re.I | re.M) or re.search(r"character concept", text, re.I))


def _from_pf(path):
    with open(path, encoding="utf-8") as fh:
        d = yaml.safe_load(fh) or {}
    if not isinstance(d, dict) or not d.get("base"):
        return None
    name = str(d.get("name") or os.path.splitext(os.path.basename(path))[0]).strip()
    outfit = d.get("default_outfit")
    return {"name": name, "keywords": _norm(d["base"]), "weight": d.get("weight", 1.0),
            "default_outfit": outfit if isinstance(outfit, list) else None,
            "negative_add": _norm(d.get("negative_add")), "answers": {"name": name},
            "imported_from": "promptforge", "autofill": True}


def _first_paragraph(body):
    """First prose paragraph of a vault note (bullet/date/label decoration stripped)."""
    for block in re.split(r"\n\s*\n", body):
        text = block.strip()
        if not text or text.startswith("#"):
            continue
        text = re.sub(r"^[-*]\s+", "", text)
        text = re.sub(r"^\*{0,2}\d{4}-\d{2}-\d{2}\*{0,2}\s*", "", text)   # leading date
        text = re.sub(r"^Character concept\.?\s*", "", text, flags=re.I)
        text = _norm(re.sub(r"[*_`]", "", text))
        if text:
            return text[:600]
    return ""


def _from_sb(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if len(text) > MAX_NOTE_CHARS or not looks_like_character_note(text):
        return None
    title = re.search(r"^#\s+(.+)$", text, re.M)
    base = os.path.splitext(os.path.basename(path))[0]
    name = (title.group(1) if title else base.replace("_", " ")).strip()
    kw = re.search(r"^#{1,6}\s*keywords?\s*$(.*?)(?=^#{1,6}\s|\Z)", text, re.I | re.M | re.S)
    body = re.sub(r"^#{1,6}\s*keywords?\s*$.*", "", text, flags=re.I | re.M | re.S)
    answers = {"name": name}
    hook = _first_paragraph(body)
    if hook:
        answers["hook"] = hook
    return {"name": name, "keywords": _norm(kw.group(1)) if kw else "", "answers": answers,
            "imported_from": "secondbrain", "source_note": path, "autofill": True}


def import_all(sources=("promptforge", "secondbrain")):
    """Import from the requested sources. Returns [{source, file, slug, action, reason?}]."""
    plan = []
    if "promptforge" in sources:
        plan.append(("promptforge", PF_DIR, (".yaml", ".yml"), _from_pf))
    if "secondbrain" in sources:
        plan.append(("secondbrain", SB_DIR, (".md",), _from_sb))
    report = []
    for source, d, exts, parse in plan:
        try:
            files = sorted(f for f in os.listdir(d) if f.endswith(exts) and not f.startswith("_"))
        except OSError as e:
            logger.error("import: cannot read directory %s (source=%s): %s", d, source, e)
            report.append({"source": source, "file": d, "action": "error", "reason": f"cannot read directory: {e}"})
            continue
        for fn in files:
            path = os.path.join(d, fn)
            try:
                c = parse(path)
            except (OSError, yaml.YAMLError, UnicodeDecodeError) as e:
                logger.error("import: failed to parse %s (source=%s, file=%s): %s", path, source, fn, e)
                report.append({"source": source, "file": fn, "action": "error", "reason": str(e)})
                continue
            if not c:
                report.append({"source": source, "file": fn, "action": "skipped", "reason": "not a character sketch"})
                continue
            slug = store.slugify(c["name"])
            if store.get(slug):
                report.append({"source": source, "file": fn, "slug": slug, "action": "skipped", "reason": "already exists"})
                continue
            store.save(dict(c, slug=slug))
            report.append({"source": source, "file": fn, "slug": slug, "action": "created"})
    return report
