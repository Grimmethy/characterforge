"""Archetypes, forms and generated variants.

An ARCHETYPE is a species-neutral character (build, clothing, expression, pose, role, a
condition ladder) written once. A FORM (`forms/<id>.json`) is the body it is rendered in:
human, goat, pig... A VARIANT is `form keywords + archetype keywords`, written to
`characters/<archetype>_<form>.md` as an ordinary character so PromptForge (which only reads
`characters/*.md`) needs no change. Variants are generated: `sync()` rewrites them whenever an
archetype or a form changes, and removes the ones whose form was dropped.

A CONDITION is one rung of an archetype's ladder (`{id, name, keywords, negative}`); it is
applied at resolve time, not baked into the variants, so one archetype yields every
form x condition combination without a file for each.
"""

import json
import os

from . import store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FORMS_DIR = os.environ.get("CHARACTERFORGE_FORMS_DIR") or os.path.join(ROOT, "forms")


def _join(*parts):
    return ", ".join(p.strip().strip(",").strip() for p in parts if p and p.strip().strip(","))


def list_forms():
    out = []
    if os.path.isdir(FORMS_DIR):
        for fn in sorted(os.listdir(FORMS_DIR)):
            if fn.endswith(".json"):
                with open(os.path.join(FORMS_DIR, fn), encoding="utf-8") as fh:
                    f = json.load(fh)
                out.append({"id": fn[:-5], "name": f.get("name") or fn[:-5], "keywords": f.get("keywords", ""),
                            "negative_add": f.get("negative_add", ""), "species": f.get("species") or fn[:-5]})
    return out


def get_form(fid):
    return next((f for f in list_forms() if f["id"] == store.slugify(fid).lower() or f["id"] == fid), None)


def save_form(fid, data):
    fid = store.slugify(fid).lower()
    if not fid:
        raise ValueError("form id is required")
    os.makedirs(FORMS_DIR, exist_ok=True)
    body = {"name": data.get("name") or fid, "species": data.get("species") or fid,
            "keywords": (data.get("keywords") or "").strip(), "negative_add": (data.get("negative_add") or "").strip()}
    with open(os.path.join(FORMS_DIR, fid + ".json"), "w", encoding="utf-8") as fh:
        json.dump(body, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    sync_all()
    return fid


def resolve(slug, form, condition=None):
    """Keywords/negatives for archetype `slug` in `form` at ladder rung `condition` (id or name).
    None if the archetype or form is unknown; ValueError if the condition is."""
    a = store.get(slug)
    f = get_form(form) if form else None
    if not a or a.get("kind") != "archetype" or not f:
        return None
    cond = None
    if condition:
        want = str(condition).strip().lower()
        cond = next((c for c in a.get("conditions") or [] if want in (str(c.get("id", "")).lower(), str(c.get("name", "")).lower())), None)
        if not cond:
            raise ValueError("unknown condition %r for %s" % (condition, slug))
    return {"name": "%s (%s)" % (a["name"], f["name"]), "form": f["id"], "condition": (cond or {}).get("id"),
            "keywords": _join(f["keywords"], a["keywords"], (cond or {}).get("keywords")),
            "negative_add": _join(f["negative_add"], a["negative_add"], (cond or {}).get("negative")),
            "weight": a["weight"], "default_outfit": a.get("default_outfit")}


def variant_slug(slug, form):
    return store.slugify("%s %s" % (slug, form))


def sync(slug):
    """Regenerate the variants of one archetype; returns the variant slugs now present."""
    a = store.get(slug)
    keep = []
    if a and a.get("kind") == "archetype":
        for fid in a.get("forms") or []:
            r = resolve(slug, fid)
            if not r:
                continue
            v = variant_slug(slug, r["form"])
            store.save({"slug": v, "name": r["name"], "answers": {"name": r["name"], "hook": (a["answers"] or {}).get("hook", "")},
                        "keywords": r["keywords"], "backstory": a.get("backstory", ""), "weight": r["weight"],
                        "default_outfit": r["default_outfit"], "negative_add": r["negative_add"], "kind": "variant",
                        "archetype": slug, "form": r["form"], "generated": True, "species": store.infer_species(r["keywords"]) or r["form"],
                        "faction": a.get("faction"), "role": a.get("role"), "project": a.get("project"),
                        "tags": a.get("tags"), "status": a.get("status"),
                        # PromptForge reads the ladder off the variant it renders, so each carries a copy
                        "conditions": a.get("conditions")})
            keep.append(v)
    for c in store.list_all():
        if c["generated"] and c["archetype"] == slug and c["slug"] not in keep and not c["sample"]:
            store.delete(c["slug"])
    return keep


def sync_all():
    for c in store.list_all():
        if c["kind"] == "archetype" and not c["sample"]:
            sync(c["slug"])
