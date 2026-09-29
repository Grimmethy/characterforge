"""Character storage.

A character is one Markdown note: YAML frontmatter holds the structured `answers`
(keyed by question id), the body holds `## Keywords` (Danbooru-style, the block
PromptForge's Second Brain reader prefers) and `## Backstory`. Keeping PromptForge's
read path working unchanged is a hard constraint: `## Keywords` is always present.

  characters/  user-authored, git-ignored
  samples/     shipped example characters, read-only from the API
"""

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
            "backstory": _section(body, "Backstory")}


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
                            "hook": (c["answers"].get("hook") or "")})
    return out


def get(slug):
    for sample in (False, True):
        p = _path(slug, sample)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                return _parse(slugify(slug), fh.read(), sample)
    return None


def render(c):
    front = yaml.safe_dump({"name": c["name"], "answers": c.get("answers") or {}},
                           sort_keys=False, allow_unicode=True, width=100)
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
