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


# Organisation / archetype metadata kept in the frontmatter next to the PromptForge render fields.
#   kind        "character" (default, a standalone character), "archetype" (a species-neutral
#               role that morphs into one variant per form) or "variant" (generated from an
#               archetype + a form; rewritten on every sync, edit the archetype instead)
#   species     what the body is (human, goat, pig...); inferred from the keywords when blank
#   faction     the side or group they belong to (peasants, bourgeois, adventurers...)
#   role        what they do in a story (labourer, overseer, bard...)
#   project     which production they were made for
#   tags        free labels; status draft | ready | retired
#   archetype/form  on a variant, where it came from; `forms` on an archetype, which forms to generate
#   conditions  on an archetype, the ordered condition ladder [{id, name, keywords, negative}]
#   neutral_text / neutral_negative  extra keywords / negatives used ONLY for this character's neutral
#               reference image (e.g. to keep a scavenger's rags fully covering)
META_KEYS = ("kind", "species", "faction", "role", "project", "tags", "status", "archetype", "form",
             "forms", "conditions", "generated", "neutral_text", "neutral_negative")

# Body words that identify a species when none is set explicitly (first match wins, so the
# specific animals are checked before the generic human fallbacks below).
SPECIES_WORDS = (("goat", "goat"), ("caprine", "goat"), ("pig", "pig"), ("boar", "pig"), ("goblin", "goblin"),
                 ("gnome", "gnome"), ("dwarf", "dwarf"), ("elf", "elf"), ("orc", "orc"), ("human", "human"),
                 ("1girl", "human"), ("1boy", "human"), ("2girls", "human"), ("2boys", "human"))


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
            "answers": meta.get("answers") or {}, "keywords": _section(body, "Keywords") or _section(body, "Base Keywords"),
            "backstory": _section(body, "Backstory"),
            "weight": meta.get("weight", 1.0), "default_outfit": meta.get("default_outfit"),
            "negative_add": meta.get("negative_add") or "",
            "autofill": bool(meta.get("autofill", False)),
            "imported_from": meta.get("imported_from"), "source_note": meta.get("source_note"),
            **{k: meta.get(k) for k in META_KEYS if meta.get(k) not in (None, "", [])}}


def infer_species(keywords):
    words = set(re.findall(r"[a-z0-9]+", (keywords or "").lower()))
    for word, species in SPECIES_WORDS:
        if word in words:
            return species
    return ""


def _tags(v):
    if isinstance(v, str):
        v = v.split(",")
    return sorted({str(t).strip().lower() for t in (v or []) if str(t).strip()})


def _image_stamp(slug):
    """mtime of the neutral reference image (0 = none); lazy import: images imports this module."""
    from . import images
    return images.updated(slug)


def _summary(slug, c, sample, path):
    kind = c.get("kind") or "character"
    return {"slug": slug, "name": c["name"], "sample": sample, "hook": (c["answers"].get("hook") or ""),
            "autofill": c["autofill"], "kind": kind,
            "species": (c.get("species") or infer_species(c["keywords"])).lower(),
            "faction": str(c.get("faction") or "").lower(), "role": str(c.get("role") or "").lower(),
            "project": str(c.get("project") or "").lower(), "status": str(c.get("status") or "").lower(),
            "tags": _tags(c.get("tags")), "form": c.get("form") or "", "archetype": c.get("archetype") or "",
            "generated": bool(c.get("generated")), "updated": int(os.path.getmtime(path)),
            "image": _image_stamp(slug),
            "_text": " ".join([c["name"], c["answers"].get("hook") or "", c["keywords"],
                               str(c.get("role") or ""), str(c.get("faction") or "")]).lower()}


def list_all(include_text=False):
    out = []
    for d, sample in ((SAMPLE_DIR, True), (USER_DIR, False)):
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".md"):
                slug = fn[:-3]
                with open(os.path.join(d, fn), encoding="utf-8") as fh:
                    c = _parse(slug, fh.read(), sample)
                row = _summary(slug, c, sample, os.path.join(d, fn))
                if not include_text:
                    row.pop("_text")
                out.append(row)
    return out


FILTER_FIELDS = ("kind", "species", "faction", "role", "project", "status", "form")
IMAGE_FILTERS = ("with", "without")
SORTS = ("name", "updated", "species", "faction", "role")


def search(q="", filters=None, tags=(), sort="name", order="asc", variants=False, image=""):
    """Filtered, sorted character summaries. `q` is a case-insensitive AND-match over name, hook,
    keywords, role and faction; `filters` maps a FILTER_FIELDS name to a set of accepted values;
    `tags` must ALL be present. Generated variants are hidden unless `variants`."""
    terms = (q or "").lower().split()
    filters = {k: {x.lower() for x in v} for k, v in (filters or {}).items() if k in FILTER_FIELDS and v}
    want_tags = {t.lower() for t in tags if t}
    rows = []
    for r in list_all(include_text=True):
        if r["generated"] and not variants:
            continue
        if any(t not in r["_text"] for t in terms):
            continue
        if any(r[k] not in vals for k, vals in filters.items()):
            continue
        if want_tags and not want_tags <= set(r["tags"]):
            continue
        if image == "with" and not r["image"] or image == "without" and r["image"]:
            continue
        r.pop("_text")
        rows.append(r)
    key = sort if sort in SORTS else "name"
    # Blank values sort last whichever way the column runs, so unclassified rows don't lead.
    rows.sort(key=lambda r: str(r["name"]).lower())
    if key == "updated":
        rows.sort(key=lambda r: r["updated"], reverse=(order != "asc"))
    elif key != "name":
        filled = [r for r in rows if r[key]]
        blank = [r for r in rows if not r[key]]
        filled.sort(key=lambda r: r[key], reverse=(order == "desc"))
        rows = filled + blank
    elif order == "desc":
        rows.reverse()
    return rows


def facets(variants=False):
    """{field: {value: count}} over every character, for the filter UI."""
    out = {k: {} for k in FILTER_FIELDS + ("tags",)}
    for r in list_all():
        if r["generated"] and not variants:
            continue
        for k in FILTER_FIELDS:
            if r[k]:
                out[k][r[k]] = out[k].get(r[k], 0) + 1
        for t in r["tags"]:
            out["tags"][t] = out["tags"].get(t, 0) + 1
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
    for k in ("imported_from", "source_note") + META_KEYS:
        if c.get(k) not in (None, "", []):
            meta[k] = c[k]
    front = json.dumps(meta, indent=2, ensure_ascii=False) + "\n"
    a = c.get("answers") or {}
    lead = a.get("hook") or ""
    # An archetype's keywords are species-neutral and not renderable on their own, so they sit
    # under a heading PromptForge's `## Keywords` reader doesn't match: PF lists only variants.
    head = "Base Keywords" if c.get("kind") == "archetype" else "Keywords"
    return (f"---\n{front}---\n# {c['name']}\n\n{lead}\n\n"
            f"## {head}\n\n{(c.get('keywords') or '').strip()}\n\n"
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
