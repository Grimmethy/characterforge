"""Linked images per entry: extra pictures attached to a character, kept apart from its neutral reference image.

Storage (inside images.IMAGES_DIR, resolved at call time):
  images/<slug>/linked/<role>-<NN>.<ext>   the picture (NN = lowest free 01..10 for that role)
  images/<slug>/linked/<role>-<NN>.json     its record (older records are <id>.<ext> / <id>.json and keep working)
  images/<slug>/linked/.trash/              pictures and records that were removed or replaced, named <stamp>-<file> (the stamp is the
                                            millisecond time they were trashed); purge_trash() deletes them after one day
  images/<slug>/linked/.history/            older replaced pictures from before the trash existed (no longer written, never touched)

A record is {id, file, role, tag, note, verdict, provenance, source {forge, file}, linkedAt, primary, star, parts, rank?}; star is a per-picture boolean (default false) that only update(star=...) sets, independent of primary; rank (1 = best) is
set only by reorder() and the add/replace/role-change rules below, never by update(); id is
12 lowercase hex chars and lives inside the record. Roles come from data/image-categories.json (at most
MAX_PER_ROLE linked images per role). parts is reserved for the future character creator and stored verbatim. Nothing here reads, writes or deletes the neutral reference files, and no
function deletes anything it did not create: remove() moves exactly the one picture and record it
is asked for into .trash, and only purge_trash() deletes (files in a .trash folder older than a day). Routes and the link-target descriptor are built on top of this module elsewhere.
"""

import json
import os
import random
import re
import shutil
import time
import uuid

from . import images, store

CATEGORIES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "image-categories.json")
VERDICTS = ("approved", "rejected", "needs-work")
EDITABLE = ("role", "tag", "note", "verdict", "primary", "star", "parts")
MAX_PER_ROLE = 10
HISTORY = ".history"
TRASH = ".trash"
TRASH_MAX_AGE_S = 86400          # one day: trashed pictures are deleted after this
_TRASH_NAME = re.compile(r"^(\d{13})-([A-Za-z0-9_.-]+)$")
_ID_RE = re.compile(r"^[0-9a-f]{12}$")


def categories():
    """[{id, label, order}] from data/image-categories.json, ordered; read at call time so a new role needs no code change."""
    with open(CATEGORIES_PATH, encoding="utf-8") as fh:
        cats = json.load(fh)
    return sorted(cats, key=lambda c: (c.get("order", 0), c["id"]))


def roles():
    return tuple(c["id"] for c in categories())


class ValidationError(ValueError):
    """Bad input (unknown role or verdict, unsupported or oversized image, malformed id/slug)."""


class NotFound(LookupError):
    """Unknown character, or no linked image with that id."""


class RoleFull(ValidationError):
    """The role already holds MAX_PER_ROLE linked images; entries lists them so one can be replaced."""

    def __init__(self, role, entries):
        super().__init__("role full: %s already has %d linked images" % (role, len(entries)))
        self.role, self.entries = role, entries


class ReadOnlyEntry(PermissionError):
    """The entry is a shipped sample; samples are read-only from the API."""


def _entry(slug, write=False):
    """The store entry for slug, or NotFound; a sample is refused when write is True."""
    c = store.get(slug) if isinstance(slug, str) and slug.strip() else None
    if not c:
        raise NotFound("unknown character")
    if write and c.get("sample"):
        raise ReadOnlyEntry("sample characters are read-only")
    return c


def _dir(slug):
    """images/<slug>/linked, with the slug normalised by the store and checked to stay inside IMAGES_DIR."""
    root = os.path.realpath(images.images_root())
    d = os.path.realpath(os.path.join(root, store.slugify(slug), "linked"))
    if not d.startswith(root + os.sep):
        raise ValidationError("slug escapes the images directory")
    return d


def _check_id(image_id):
    if not isinstance(image_id, str) or not _ID_RE.match(image_id):
        raise ValidationError("image id must be 12 lowercase hex characters")
    return image_id


def _check_choice(value, allowed, name):
    if value not in allowed:
        raise ValidationError("%s must be one of: %s" % (name, ", ".join(allowed)))
    return value


def _text(value, name):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError("%s must be text" % name)
    return value


def _load(d, jname):
    try:
        with open(os.path.join(d, jname), encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        return None
    name = str(rec.get("file", "")) if isinstance(rec, dict) else ""
    if not name or os.path.basename(name) != name or not os.path.isfile(os.path.join(d, name)):
        return None
    if not _ID_RE.match(str(rec.get("id", ""))):
        return None
    rec.setdefault("primary", False)
    rec.setdefault("star", False)
    rec.setdefault("parts", [])
    return rec


def _scan(d):
    """[(json file name, record)] for every readable record directly in d (not .history)."""
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d)):
        if name.endswith(".json"):
            rec = _load(d, name)
            if rec:
                out.append((name, rec))
    return out


def _read(d, image_id):
    for _, rec in _scan(d):
        if rec["id"] == image_id:
            return rec
    return None


def _jname(rec):
    return os.path.splitext(rec["file"])[0] + ".json"


def _write(d, rec):
    with open(os.path.join(d, _jname(rec)), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)


def list_images(slug):
    """All linked records for slug, newest first; an entry with none (or no folder yet) gives []."""
    _entry(slug)
    recs = [r for _, r in _scan(_dir(slug))]
    recs.sort(key=lambda r: (r.get("linkedAt") or 0, r["id"]), reverse=True)
    return _rank_order(recs)


def _rank_order(recs):
    """Within each role: ranked records by rank ascending, then the unranked ones in the order they already have (newest first).

    Every record of a role keeps the list positions that role already occupied, so a list nobody has ranked comes back exactly as before."""
    out = list(recs)
    for role in {r.get("role") for r in recs}:
        slots = [i for i, r in enumerate(out) if r.get("role") == role]
        mine = [out[i] for i in slots]
        ranked = sorted((r for r in mine if isinstance(r.get("rank"), int)), key=lambda r: (r["rank"], r["id"]))
        for i, r in zip(slots, ranked + [r for r in mine if not isinstance(r.get("rank"), int)]):
            out[i] = r
    return out


def _next_rank(d, role, skip_id=None):
    """rank for a record joining a role: highest rank there + 1 when any record of the role is ranked, else None (the role stays unranked)."""
    ranks = [r["rank"] for _, r in _scan(d) if r.get("role") == role and r.get("id") != skip_id and isinstance(r.get("rank"), int)]
    return max(ranks) + 1 if ranks else None


def _free_name(d, role, ext):
    used = {os.path.splitext(r["file"])[0] for _, r in _scan(d)}
    for n in range(1, MAX_PER_ROLE + 1):
        if "%s-%02d" % (role, n) not in used:
            return "%s-%02d" % (role, n)
    raise ValidationError("no free number left for %s" % role)


def _to_trash(d, rec):
    """Move a record's picture and record file into .trash/ with a stamp prefix; purge_trash() deletes them a day later."""
    h = os.path.join(d, TRASH)
    os.makedirs(h, exist_ok=True)
    stamp = "%d" % int(time.time() * 1000)
    shutil.move(os.path.join(d, rec["file"]), os.path.join(h, stamp + "-" + rec["file"]))
    shutil.move(os.path.join(d, _jname(rec)), os.path.join(h, stamp + "-" + _jname(rec)))


def _parts(value):
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError("parts must be a list")
    return value


_PRIMARY_CACHE = {}          # slug -> (key, primary_image result); see primary_image


# Freshness is guaranteed by _invalidate(), which every writer in this module (add, update, reorder, remove,
# restore_trash) calls after writing. The (mtime_ns, .json count) key is only a secondary guard, so a lagging
# folder mtime (filesystem caching, permissions) cannot make primary_image serve stale data.
def _primary_key(slug):
    """(mtime_ns of the linked folder, number of record files in it); (0, 0) while the folder does not exist."""
    d = _dir(slug)
    try:
        mtime = os.stat(d).st_mtime_ns
    except OSError:
        return (0, 0)
    return (mtime, sum(1 for n in os.listdir(d) if n.endswith(".json")))


def _invalidate(slug):
    """Drop the cached primary_image of slug; every writer in this module calls it after writing."""
    _PRIMARY_CACHE.pop(store.slugify(slug), None)


def primary_image(slug):
    """URL of the entry's primary picture, memoised per slug: reused while the linked folder's (mtime_ns, record-file count) is unchanged."""
    k = store.slugify(slug)
    key = _primary_key(slug)
    hit = _PRIMARY_CACHE.get(k)
    if hit and hit[0] == key:
        return hit[1]
    result = _primary_image_uncached(slug)
    _PRIMARY_CACHE[k] = (key, result)
    return result


def _primary_image_uncached(slug):
    """URL of the entry's primary picture: starred linked record, else neutral.png, else the oldest linked one, else None."""
    base = "/api/characters/%s" % store.slugify(slug)
    recs = [r for _, r in _scan(_dir(slug))]
    for r in recs:
        if r.get("primary"):
            return "%s/images/%s/file" % (base, r["id"])
    if images.path(slug):
        return base + "/image"
    if recs:
        first = min(recs, key=lambda r: (r.get("linkedAt") or 0, r["id"]))
        return "%s/images/%s/file" % (base, first["id"])
    return None


def add(slug, data_bytes, ext, role, tag="", note="", verdict="needs-work", provenance=None, source=None, replace=None, parts=None):
    """Store one picture and its record; returns the record.

    Raises ValidationError, NotFound, ReadOnlyEntry, and RoleFull when the role already holds MAX_PER_ROLE pictures and
    replace (the id of one of them) was not given; with replace that one record moves to .trash/ and the new one takes its place."""
    _entry(slug, write=True)
    ext = (ext or "").lower()
    if ext not in images.EXTS:
        raise ValidationError("unsupported image type (png, jpg, jpeg, webp)")
    if not data_bytes or len(data_bytes) > images.MAX_BYTES:
        raise ValidationError("image is empty or larger than %d MB" % (images.MAX_BYTES // 1048576))
    _check_choice(role, roles(), "role")
    _check_choice(verdict, VERDICTS, "verdict")
    if provenance is not None and not isinstance(provenance, dict):
        raise ValidationError("provenance must be an object")
    if source is not None and not isinstance(source, dict):
        raise ValidationError("source must be an object")
    parts = _parts(parts)
    d = _dir(slug)
    os.makedirs(d, exist_ok=True)
    same = [r for _, r in _scan(d) if r.get("role") == role]
    if replace:
        old = next((r for r in same if r["id"] == _check_id(replace)), None)
        if not old:
            raise NotFound("no linked image with that id in role %s" % role)
        _to_trash(d, old)
        _invalidate(slug)
    elif len(same) >= MAX_PER_ROLE:
        raise RoleFull(role, sorted(same, key=lambda r: r["file"]))
    rank = None
    if replace:
        rank = old.get("rank") if isinstance(old.get("rank"), int) else None     # the new picture takes the old one's place in the order
    else:
        rank = _next_rank(d, role)
    image_id = uuid.uuid4().hex[:12]
    stem = _free_name(d, role, ext)
    rec = {"id": image_id, "file": stem + ext, "role": role, "tag": _text(tag, "tag"), "note": _text(note, "note"),
           "verdict": verdict, "provenance": provenance or {},
           "source": {"forge": str((source or {}).get("forge", "")), "file": str((source or {}).get("file", ""))},
           "linkedAt": time.time(), "primary": False, "parts": parts}
    if rank is not None:
        rec["rank"] = rank
    with open(os.path.join(d, rec["file"]), "wb") as fh:
        fh.write(data_bytes)
    _write(d, rec)
    _invalidate(slug)
    return rec


def update(slug, image_id, **fields):
    """Change role, tag, note, verdict, primary and/or parts of one record (nothing else is editable); returns the record.

    primary=True clears the flag on the entry's other records; star only sets this one record's flag. A role change keeps the file name; the cap still applies."""
    _entry(slug, write=True)
    unknown = sorted(set(fields) - set(EDITABLE))
    if unknown:
        raise ValidationError("not editable: %s" % ", ".join(unknown))
    d = _dir(slug)
    rec = _read(d, _check_id(image_id))
    if not rec:
        raise NotFound("no such linked image")
    if "role" in fields:
        _check_choice(fields["role"], roles(), "role")
        others = [r for _, r in _scan(d) if r.get("role") == fields["role"] and r["id"] != rec["id"]]
        if fields["role"] != rec.get("role") and len(others) >= MAX_PER_ROLE:
            raise RoleFull(fields["role"], others)
    if "verdict" in fields:
        _check_choice(fields["verdict"], VERDICTS, "verdict")
    for k in ("tag", "note"):
        if k in fields:
            fields[k] = _text(fields[k], k)
    if "parts" in fields:
        fields["parts"] = _parts(fields["parts"])
    if "star" in fields and not isinstance(fields["star"], bool):
        raise ValidationError("star must be true or false")
    if "primary" in fields:
        if not isinstance(fields["primary"], bool):
            raise ValidationError("primary must be true or false")
        if fields["primary"]:
            for _, other in _scan(d):
                if other["id"] != rec["id"] and other.get("primary"):
                    other["primary"] = False
                    _write(d, other)
    if "role" in fields and fields["role"] != rec.get("role"):
        rank = _next_rank(d, fields["role"], skip_id=rec["id"])               # joins the end of the new role's order
        rec.pop("rank", None)
        if rank is not None:
            rec["rank"] = rank
    rec.update(fields)
    _write(d, rec)
    _invalidate(slug)
    return rec


def reorder(slug, role, ids):
    """Set the order of one role's pictures: ids must be exactly the ids currently in that role (no missing, extra or repeated one).

    Writes rank 1..n in that order and returns the role's records in the new order. All or nothing: nothing is written when the check
    fails, and if a write fails part way the records already written are put back. Files, ids and other roles are never touched."""
    _entry(slug, write=True)
    _check_choice(role, roles(), "role")
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ValidationError("ids must be a list of image ids")
    d = _dir(slug)
    mine = {r["id"]: r for _, r in _scan(d) if r.get("role") == role}
    wanted = [_check_id(i) for i in ids]
    if len(set(wanted)) != len(wanted) or set(wanted) != set(mine):
        raise ValidationError("ids must be exactly the %d pictures currently in %s, each once" % (len(mine), role))
    before = {i: dict(mine[i]) for i in wanted}
    done = []
    try:
        for n, i in enumerate(wanted, 1):
            rec = dict(mine[i])
            rec["rank"] = n
            _write(d, rec)
            done.append(i)
    except OSError:
        for i in done:
            _write(d, before[i])
        raise
    _invalidate(slug)
    return [dict(mine[i], rank=n) for n, i in enumerate(wanted, 1)]


def remove(slug, image_id):
    """Remove exactly this linked picture and its record (into .trash, deleted after a day); returns the id. Nothing else is touched."""
    _entry(slug, write=True)
    d = _dir(slug)
    rec = _read(d, _check_id(image_id))
    if not rec:
        raise NotFound("no such linked image")
    _to_trash(d, rec)
    _invalidate(slug)
    return image_id


def _trash_dirs():
    """[(slug, path of its linked/.trash folder)] for every entry folder that has one."""
    root = images.images_root()
    out = []
    if os.path.isdir(root):
        for slug in sorted(os.listdir(root)):
            t = os.path.join(root, slug, "linked", TRASH)
            if os.path.isdir(t):
                out.append((slug, t))
    return out


def purge_trash(max_age_s=TRASH_MAX_AGE_S, now=None):
    """Delete every file in a .trash folder whose stamp prefix is older than max_age_s; returns [{slug, file, bytes}] for what it deleted.

    The age comes from the stamp in the name, never from the file time. Only files directly inside a linked/.trash folder
    whose name has a stamp prefix are ever touched: nothing else (pictures, records, neutral.png, .history) is."""
    now_ms = (time.time() if now is None else now) * 1000
    gone = []
    for slug, t in _trash_dirs():
        for name in sorted(os.listdir(t)):
            m = _TRASH_NAME.match(name)
            path = os.path.join(t, name)
            if not m or not os.path.isfile(path):
                continue
            if now_ms - int(m.group(1)) > max_age_s * 1000:
                size = os.path.getsize(path)
                os.remove(path)
                gone.append({"slug": slug, "file": name, "bytes": size})
    return gone


def list_trash(now=None):
    """Trashed pictures, newest first: [{slug, name, role, tag, size, age_s}] (a picture without its record still lists, with role None)."""
    now_s = time.time() if now is None else now
    out = []
    for slug, t in _trash_dirs():
        for name in sorted(os.listdir(t)):
            m = _TRASH_NAME.match(name)
            if not m or os.path.splitext(name)[1].lower() not in images.EXTS:
                continue
            rec = {}
            try:
                with open(os.path.join(t, os.path.splitext(name)[0] + ".json"), encoding="utf-8") as fh:
                    rec = json.load(fh)
            except (OSError, ValueError):
                pass
            out.append({"slug": slug, "name": name, "role": rec.get("role"), "tag": rec.get("tag", ""),
                        "size": os.path.getsize(os.path.join(t, name)), "age_s": max(0, int(now_s - int(m.group(1)) / 1000))})
    out.sort(key=lambda r: r["age_s"])
    return out


def restore_trash(slug, name):
    """Put one trashed picture (its file name in .trash, stamp included) back into its role; returns the restored record.

    NotFound when it is not there (already purged), RoleFull when its role holds MAX_PER_ROLE pictures again, ReadOnlyEntry for a sample.
    If its old file name was reused meanwhile it gets the lowest free number."""
    _entry(slug, write=True)
    m = _TRASH_NAME.match(name or "")
    if not m or os.path.splitext(name)[1].lower() not in images.EXTS:
        raise ValidationError("not a trashed picture name")
    d = _dir(slug)
    t = os.path.join(d, TRASH)
    pic, jpath = os.path.join(t, name), os.path.join(t, os.path.splitext(name)[0] + ".json")
    if not os.path.isfile(pic) or not os.path.isfile(jpath):
        raise NotFound("that picture is no longer in the trash")
    with open(jpath, encoding="utf-8") as fh:
        rec = json.load(fh)
    same = [r for _, r in _scan(d) if r.get("role") == rec.get("role")]
    if len(same) >= MAX_PER_ROLE:
        raise RoleFull(rec.get("role"), sorted(same, key=lambda r: r["file"]))
    ext = os.path.splitext(rec["file"])[1]
    stem = os.path.splitext(rec["file"])[0]
    if os.path.exists(os.path.join(d, stem + ext)) or os.path.exists(os.path.join(d, stem + ".json")):
        stem = _free_name(d, rec["role"], ext)
    rec["file"] = stem + ext
    os.makedirs(d, exist_ok=True)
    shutil.move(pic, os.path.join(d, rec["file"]))
    _write(d, rec)
    os.remove(jpath)
    _invalidate(slug)
    return rec


def random_image(group_slug, role=None, seed=None):
    """One linked image of a group entry's role (default neutral-reference), chosen at random (seed makes it repeatable).

    Returns the record plus its picture URL. NotFound when the entry is not a group or has none of that role."""
    c = _entry(group_slug)
    if c.get("kind") != "group":
        raise NotFound("not a group")
    role = _check_choice(role or "neutral-reference", roles(), "role")
    pool = sorted((r for _, r in _scan(_dir(group_slug)) if r.get("role") == role), key=lambda r: r["file"])
    if not pool:
        raise NotFound("no images")
    rec = dict(random.Random(seed).choice(pool))
    rec["url"] = "/api/characters/%s/images/%s/file" % (store.slugify(group_slug), rec["id"])
    return rec


def group_fallback(c, seed=None):
    """For a character with a group link: a random neutral-reference image of that group as {group, url, id}, else None."""
    link = c.get("group")
    if not link:
        return None
    try:
        rec = random_image(link, None, seed)
    except (NotFound, ValidationError):
        return None
    return {"group": store.slugify(link), "url": rec["url"], "id": rec["id"]}


def file_path(slug, image_id):
    """Absolute path of the picture for image_id (readable even for samples), or NotFound."""
    _entry(slug)
    d = _dir(slug)
    rec = _read(d, _check_id(image_id))
    if not rec:
        raise NotFound("no such linked image")
    return os.path.join(d, rec["file"])
