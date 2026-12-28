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

from . import accounts, rulesets

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
USER_DIR = os.environ.get("CHARACTERFORGE_DIR") or os.path.join(ROOT, "characters")
SAMPLE_DIR = os.path.join(ROOT, "samples")


def user_dir():
    """The characters folder of the current account (server/core/accounts.py); USER_DIR for the owner."""
    return accounts.user_dir(USER_DIR)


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
#   sheet       {ruleset, data}: a printable character sheet for one game ruleset (see core/rulesets.py); checked on save
#   group       on a character, the slug of a kind "group" entry it belongs to (a link only, nothing is inherited);
#               kind "group" is a generic entry for a type (Goblin, Skeleton) with its own linked images, never rendered
#   neutral_text / neutral_negative  extra keywords / negatives used ONLY for this character's neutral
#               reference image (e.g. to keep a scavenger's rags fully covering)
META_KEYS = ("kind", "species", "faction", "role", "project", "tags", "status", "archetype", "form",
             "forms", "conditions", "generated", "neutral_text", "neutral_negative", "members", "group", "sheet", "render_profile", "favourite")

# Body words that identify a species when none is set explicitly (first match wins, so the
# specific animals are checked before the generic human fallbacks below).
SPECIES_WORDS = (("goat", "goat"), ("caprine", "goat"), ("pig", "pig"), ("boar", "pig"), ("goblin", "goblin"),
                 ("gnome", "gnome"), ("dwarf", "dwarf"), ("elf", "elf"), ("orc", "orc"), ("human", "human"),
                 ("1girl", "human"), ("1boy", "human"), ("2girls", "human"), ("2boys", "human"))


def slugify(name):
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(name or "")).strip("_")
    return s[:60]


def _path(slug, sample=False):
    return os.path.join(SAMPLE_DIR if sample else user_dir(), slugify(slug) + ".md")


def _split(text):
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return yaml.safe_load(text[3:end]) or {}, text[end + 4:].lstrip("\n")
    return {}, text


def _section(body, title):
    m = re.search(r"^##\s*" + re.escape(title) + r"\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S | re.I)
    return m.group(1).strip() if m else ""


def _protected(v):
    """The stored `protected` flag; a missing (or null) key reads as True, so an unlabelled character cannot be deleted by mistake."""
    return True if v is None else bool(v)


def _parse(slug, text, sample):
    meta, body = _split(text)
    return {"slug": slug, "sample": sample, "name": meta.get("name") or slug.replace("_", " "),
            "answers": meta.get("answers") or {}, "keywords": _section(body, "Keywords") or _section(body, "Base Keywords"),
            "backstory": _section(body, "Backstory"),
            "weight": meta.get("weight", 1.0), "default_outfit": meta.get("default_outfit"),
            "negative_add": meta.get("negative_add") or "",
            "autofill": bool(meta.get("autofill", False)),
            "imported_from": meta.get("imported_from"), "source_note": meta.get("source_note"),
            "protected": _protected(meta.get("protected")),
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


def _primary_image(slug):
    """URL of the entry's primary picture or None; lazy import: linked_images imports this module."""
    from . import linked_images
    return linked_images.primary_image(slug)


def _summary(slug, c, sample, path):
    kind = c.get("kind") or "character"
    return {"slug": slug, "name": c["name"], "sample": sample, "hook": (c["answers"].get("hook") or ""),
            "autofill": c["autofill"], "kind": kind,
            "species": (c.get("species") or infer_species(c["keywords"])).lower(),
            "faction": str(c.get("faction") or "").lower(), "role": str(c.get("role") or "").lower(),
            "project": str(c.get("project") or "").lower(), "status": str(c.get("status") or "").lower(),
            "tags": _tags(c.get("tags")), "form": c.get("form") or "", "archetype": c.get("archetype") or "", "group": str(c.get("group") or ""),
            "generated": bool(c.get("generated")), "updated": int(os.path.getmtime(path)),
            "image": _image_stamp(slug), "primaryImage": _primary_image(slug),
            "_text": " ".join([c["name"], c["answers"].get("hook") or "", c["keywords"],
                               str(c.get("role") or ""), str(c.get("faction") or "")]).lower()}


def list_all(include_text=False):
    out = []
    # get() prefers a user file over a sample of the same slug, so the list must too: a shadowed sample is skipped
    udir = user_dir()
    user_files = set(os.listdir(udir)) if os.path.isdir(udir) else set()
    for d, sample in ((SAMPLE_DIR, True), (udir, False)):
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".md"):
                if sample and fn in user_files:
                    continue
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


def _name_tier(name, terms):
    """0 = the name starts with the whole query, 1 = every term is somewhere in the name, 2 = the match is in another field."""
    n = (name or "").lower()
    if n.startswith(" ".join(terms)):
        return 0
    return 1 if all(t in n for t in terms) else 2


def search(q="", filters=None, tags=(), sort="name", order="asc", variants=False, image=""):
    """Filtered, sorted character summaries. `q` is a case-insensitive AND-match over name, hook,
    keywords, role and faction; `filters` maps a FILTER_FIELDS name to a set of accepted values;
    `tags` must ALL be present. Generated variants are hidden unless `variants`. A text query on the default name sort ranks
    name matches first (name starts with the query, then every term inside the name, then matches in other fields), by name
    inside each tier; an empty query or any other sort is unchanged."""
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
    if terms and key == "name":
        rows.sort(key=lambda r: _name_tier(r["name"], terms))  # stable: the name order (or its reverse) holds inside a tier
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


def _meta_of(c):
    """The frontmatter dict for a character dict: the modelled keys only."""
    meta = {"name": c["name"], "answers": c.get("answers") or {},
            "weight": _weight(c.get("weight")), "default_outfit": c.get("default_outfit") or None,
            "negative_add": (c.get("negative_add") or "").strip(),
            "autofill": bool(c.get("autofill", False))}
    meta["protected"] = _protected(c.get("protected"))
    for k in ("imported_from", "source_note") + META_KEYS:
        if c.get(k) not in (None, "", []):
            meta[k] = c[k]
    return meta


MODELLED_META = {"name", "answers", "weight", "default_outfit", "negative_add", "autofill", "imported_from", "source_note", "protected", *META_KEYS}


# What a save may leave out of its request and still keep (row 2722): every field the store models except the identity.
PARTIAL_KEYS = (MODELLED_META | {"keywords", "backstory"}) - {"name"}


def _kw_head(c):
    # An archetype's keywords are species-neutral and not renderable on their own, so they sit
    # under a heading PromptForge's `## Keywords` reader doesn't match: PF lists only variants.
    return "Base Keywords" if c.get("kind") == "archetype" else "Keywords"


def render(c):
    front = json.dumps(_meta_of(c), indent=2, ensure_ascii=False) + "\n"
    lead = (c.get("answers") or {}).get("hook") or ""
    return (f"---\n{front}---\n# {c['name']}\n\n{lead}\n\n"
            f"## {_kw_head(c)}\n\n{(c.get('keywords') or '').strip()}\n\n"
            f"## Backstory\n\n{(c.get('backstory') or '').strip()}\n")


_HEADING = re.compile(r"^##(?!#)[ \t]*(.*?)[ \t]*$", re.M)
_KEYWORD_TITLES = ("keywords", "base keywords")


def _front_split(text):
    """(raw frontmatter incl. both fences or '', frontmatter dict, raw body)."""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[:end + 4], yaml.safe_load(text[3:end]) or {}, text[end + 4:]
    return "", {}, text


def _chunks(body):
    """Split a raw body at its '## ' headings: (preamble, [(title, raw chunk incl. its heading line)])."""
    marks = list(_HEADING.finditer(body))
    if not marks:
        return body, []
    return body[:marks[0].start()], [(m.group(1), body[m.start():(marks[i + 1].start() if i + 1 < len(marks) else len(body))])
                                     for i, m in enumerate(marks)]


def _merge(old_text, c, slug):
    """The new file text for character dict `c` merged INTO the existing file text, plus what changed and what was carried through."""
    front_raw, old_meta, body = _front_split(old_text)
    old = _parse(slug, old_text, False)
    changed, preserved = [], []
    new_meta = _meta_of(c)
    if _meta_of(dict(old, name=old["name"])) == new_meta:
        front = front_raw
    else:
        changed.append("frontmatter")
        extras = {k: v for k, v in old_meta.items() if k not in MODELLED_META}
        front = "---\n" + json.dumps({**new_meta, **extras}, indent=2, ensure_ascii=False) + "\n---"
    preserved += ["frontmatter." + k for k in old_meta if k not in MODELLED_META]
    pre, chunks = _chunks(body)
    if c["name"] != old["name"]:
        changed.append("name")
        pre = re.sub(r"^# .*$", lambda m: "# " + c["name"], pre, count=1, flags=re.M)
    old_hook = (old["answers"].get("hook") or "").strip()
    new_hook = ((c.get("answers") or {}).get("hook") or "").strip()
    nm = re.search(r"^# .*$", pre, re.M)
    old_lead = pre[nm.end():].strip() if nm else ""
    if old_lead and old_lead != old_hook:
        preserved.append("lead")                  # a hand-written description: never replaced by the short hook
    elif new_hook != old_hook and nm:
        changed.append("lead")
        pre = pre[:nm.end()] + "\n\n" + new_hook + "\n\n"
    want = {"backstory": (c.get("backstory") or "").strip(), "keywords": (c.get("keywords") or "").strip()}
    seen, out = set(), []
    for i, (title, raw) in enumerate(chunks):
        t = title.lower()
        key = "keywords" if t in _KEYWORD_TITLES else "backstory" if t == "backstory" else None
        last = i == len(chunks) - 1
        if t == "death notes":
            continue                              # regenerated from history.jsonl below, never carried through
        if key is None:
            preserved.append(title)
            out.append(raw)
            continue
        seen.add(key)
        head = _kw_head(c) if key == "keywords" else "Backstory"
        if _section(raw, title) == want[key] and title == head:
            out.append(raw)
            continue
        changed.append(key)
        out.append(f"## {head}\n\n{want[key]}\n" + ("" if last else "\n"))
    tail = ""
    for key in ("keywords", "backstory"):
        if key not in seen and (key == "keywords" or want[key]):
            changed.append(key)
            head = _kw_head(c) if key == "keywords" else "Backstory"
            tail += f"## {head}\n\n{want[key]}\n\n"
    text = front + pre + "".join(out)
    if tail:
        text = text.rstrip("\n") + "\n\n" + tail.rstrip("\n") + "\n"
    dn = _death_section(slug)
    if dn:
        text = text.rstrip("\n") + "\n\n" + dn
    return text, changed, preserved


def _death_section(slug):
    """The '## Death notes' markdown derived from the history log (the log is the single source), or ''."""
    from core import death, history  # lazy: death -> history -> store would be circular at import time
    events, _ = history.read_events(slug)
    recs = death.derive_death_notes(events)
    if not recs:
        return ""
    lines = ["## Death notes", ""]
    for r in recs:
        p = r["payload"]
        present = (", present: " + ", ".join(p["present"])) if p["present"] else ""
        lines.append(f"- {p['sim_date']}, age {p['age']}: {p['cause']} at {p['place']}{present}")
        if r["reversed_by"] is not None:
            lines.append(f"  - reversed by {death.REVERSER} on {r['reversed_by']}")
    return "\n".join(lines) + "\n"


HISTORY_KEEP = 20


def _history(slug, old_text):
    """Copy the file text about to be overwritten into characters/.history/ and keep the newest HISTORY_KEEP per slug."""
    import datetime
    d = os.path.join(user_dir(), ".history")
    os.makedirs(d, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with open(os.path.join(d, f"{slug}.{stamp}.md"), "w", encoding="utf-8") as fh:
        fh.write(old_text)
    mine = re.compile("^" + re.escape(slug) + r"\.\d{8}T\d{12}Z\.md$")
    for fn in sorted(f for f in os.listdir(d) if mine.match(f))[:-HISTORY_KEEP]:
        os.remove(os.path.join(d, fn))


def validate_squad(c):
    """Validate squad members: 2-6 distinct members, counts 1-9, member slugs exist, no squad members, no duplicate slugs."""
    members = c.get("members") or []
    if len(members) < 2:
        raise ValueError("squad validation failed: must have 2-6 members")
    if len(members) > 6:
        raise ValueError("squad validation failed: must have 2-6 members")
    
    seen_slugs = set()
    for member in members:
        slug = member.get("slug")
        count = member.get("count")
        
        if not slug:
            raise ValueError("squad validation failed: member missing slug")
        if slug in seen_slugs:
            raise ValueError("squad validation failed: duplicate member slug '%s'" % slug)
        seen_slugs.add(slug)
        
        if not isinstance(count, int) or count < 1 or count > 9:
            raise ValueError("squad validation failed: member '%s' count must be 1-9" % slug)
        
        # Check if member exists (call get directly since we're in the same module)
        member_char = get(slug)
        if not member_char:
            raise ValueError("squad validation failed: member '%s' does not exist" % slug)
        
        # Check if member is itself a squad
        if member_char.get("kind") == "squad":
            raise ValueError("squad validation failed: member '%s' is itself a squad" % slug)


def validate_sheet(c):
    """A character's `sheet` must be {ruleset: <known id>, data: {...}}; ValueError otherwise (the routes answer 400). Absent is fine."""
    sh = c.get("sheet")
    if sh in (None, ""):
        return
    if not isinstance(sh, dict) or not isinstance(sh.get("data"), dict):
        raise ValueError("sheet must be an object {ruleset, data}")
    try:
        rulesets.load(sh.get("ruleset"))
    except rulesets.RulesetError as e:
        raise ValueError(str(e))


def validate_group_link(c):
    """A character's optional `group` must be the slug of an existing kind "group" entry; a group cannot itself link to one."""
    link = c.get("group")
    if not link:
        return
    if c.get("kind") == "group":
        raise ValueError("group validation failed: a group cannot belong to a group")
    target = get(link) if isinstance(link, str) else None
    if not target:
        raise ValueError("group validation failed: group '%s' does not exist" % link)
    if target.get("kind") != "group":
        raise ValueError("group validation failed: '%s' is not a group" % link)


def members_of(group_slug):
    """[{slug, name, image}] of the characters whose `group` link is group_slug, by name."""
    want = slugify(group_slug)
    rows = [r for r in list_all() if r["group"] and slugify(r["group"]) == want]
    return [{"slug": r["slug"], "name": r["name"], "image": r["image"]} for r in sorted(rows, key=lambda r: r["name"].lower())]


def save_detail(c):
    """Write a user character and say what happened: {slug, changed, preserved}. An existing file is MERGED into (sections and
    frontmatter keys this store does not model are carried through verbatim, the old file is copied to .history/ first) and a save
    that changes nothing does not touch the file. Samples are read-only; saving one forks it by slug. Squads are validated."""
    name = (c.get("name") or (c.get("answers") or {}).get("name") or "").strip()
    slug = slugify(c.get("slug") or name)
    if not slug:
        raise ValueError("name is required")
    path = _path(slug)
    if os.path.isfile(path):
        # A field the request does not send keeps its stored value; only a field that is sent (even an empty one) changes.
        with open(path, encoding="utf-8") as fh:
            stored = _parse(slug, fh.read(), False)
        c = {**{k: v for k, v in stored.items() if k in PARTIAL_KEYS and k not in c}, **c}
        name = name or stored["name"]
        if "favourite" not in c and "favourite" in stored:
            c["favourite"] = stored["favourite"]  # a partial save keeps the stored favourite
        c["protected"] = stored["protected"]  # server-owned: a save never changes it, whatever the body says
    c = dict(c, name=name or slug)
    if not os.path.isfile(path):
        # create: the body's `protected` is ignored. An absent origin is protected (fails safe); 'sim' is unprotected;
        # any other origin is rejected (the route layer maps this ValueError to HTTP 400).
        origin = c.get("origin")
        if origin is None:
            c["protected"] = True
        elif origin == "sim":
            c["protected"] = False
        else:
            raise ValueError("origin must be 'sim' or absent, got %r" % (origin,))
    if "favourite" in c and not isinstance(c["favourite"], bool):
        raise ValueError("favourite must be true or false, got %r" % (c["favourite"],))
    if c.get("kind") == "squad":
        validate_squad(c)
    validate_group_link(c)
    validate_sheet(c)
    os.makedirs(user_dir(), exist_ok=True)
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            old_text = fh.read()
        text, changed, preserved = _merge(old_text, c, slug)
        if text == old_text:
            return {"slug": slug, "changed": [], "preserved": preserved}
        _history(slug, old_text)
    else:
        text, changed, preserved = render(c), ["new"], []
        dn = _death_section(slug)
        if dn:
            text = text.rstrip("\n") + "\n\n" + dn
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return {"slug": slug, "changed": changed, "preserved": preserved}


def save(c):
    return save_detail(c)["slug"]


def delete(slug):
    p = _path(slug)
    if os.path.isfile(p):
        os.remove(p)
        return True
    return False
