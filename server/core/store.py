"""Character storage.

A character is one Markdown note. The frontmatter is a JSON object (valid YAML, so
PromptForge's frontmatter stripper and yaml.safe_load both read it, and the Agent Manager
source can parse it in Node with no YAML dependency): `name`, structured `answers` (keyed by
question id), and the PromptForge render fields `weight`, `default_outfit` ([gender, genre,
subgenre, key]) and `negative_add`; plus bookkeeping (`autofill`, `imported_from`,
`source_note`). The body holds `## Keywords` (Danbooru-style, the block PromptForge reads)
and `## Backstory`. `## Keywords` is always present.

CharacterForge is the canonical character store; PromptForge reads this directory.

  characters/  user-authored, git-ignored
  samples/     shipped example characters, read-only from the API
"""

import json
import os
import re

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
USER_DIR = os.environ.get("CHARACTERFORGE_DIR") or os.path.join(ROOT, "characters")
SAMPLE_DIR = os.path.join(ROOT, "samples")


def slugify(name):
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(name or "")).strip("_")
    return s[:60]


def _path(slug, sample=False):
    return os.path.join(SAMPLE_DIR if sample else USER_DIR, slugify(slug) + ".md")


def _split(text):
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return yaml.safe_load(text[3:end]) or {}, text[end + 4:].lstrip("\n")
    return {}, text


def _section(body, title):
    m = re.search(r"^##\s*" + re.escape(title) + r"\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S | re.I)
    return m.group(1).strip() if m else ""


def _parse(slug, text, sample):
    meta, body = _split(text)
    return {"slug": slug, "sample": sample, "name": meta.get("name") or slug.replace("_", " "),
            "answers": meta.get("answers") or {}, "keywords": _section(body, "Keywords"),
            "backstory": _section(body, "Backstory"),
            "weight": meta.get("weight", 1.0), "default_outfit": meta.get("default_outfit"),
            "negative_add": meta.get("negative_add") or "",
            "autofill": bool(meta.get("autofill", False)),
            "imported_from": meta.get("imported_from"), "source_note": meta.get("source_note")}


def list_all():
    out = []
    for d, sample in ((SAMPLE_DIR, True), (USER_DIR, False)):
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".md"):
                slug = fn[:-3]
                with open(os.path.join(d, fn), encoding="utf-8") as fh:
                    c = _parse(slug, fh.read(), sample)
                out.append({"slug": slug, "name": c["name"], "sample": sample,
                            "hook": (c["answers"].get("hook") or ""), "autofill": c["autofill"]})
    return out


def get(slug):
    for sample in (False, True):
        p = _path(slug, sample)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                return _parse(slugify(slug), fh.read(), sample)
    return None


def _weight(v):
    try:
        return float(v) if v not in (None, "") else 1.0
    except (TypeError, ValueError):
        return 1.0


def render(c):
    meta = {"name": c["name"], "answers": c.get("answers") or {},
            "weight": _weight(c.get("weight")), "default_outfit": c.get("default_outfit") or None,
            "negative_add": (c.get("negative_add") or "").strip(),
            "autofill": bool(c.get("autofill", False))}
    for k in ("imported_from", "source_note"):
        if c.get(k):
            meta[k] = c[k]
    front = json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    a = c.get("answers") or {}
    lead = a.get("hook") or ""
    return (f"---\n{front}---\n# {c['name']}\n\n{lead}\n\n"
            f"## Keywords\n\n{(c.get('keywords') or '').strip()}\n\n"
            f"## Backstory\n\n{(c.get('backstory') or '').strip()}\n")


def save(c):
    """Write a user character. Samples are read-only; saving one forks it by slug."""
    name = (c.get("name") or (c.get("answers") or {}).get("name") or "").strip()
    slug = slugify(c.get("slug") or name)
    if not slug:
        raise ValueError("name is required")
    c = dict(c, name=name or slug)
    os.makedirs(USER_DIR, exist_ok=True)
    with open(_path(slug), "w", encoding="utf-8") as fh:
        fh.write(render(c))
    return slug


def delete(slug):
    p = _path(slug)
    if os.path.isfile(p):
        os.remove(p)
        return True
    return False
