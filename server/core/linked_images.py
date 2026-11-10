"""Linked images per entry: extra pictures attached to a character, kept apart from its neutral reference image.

Storage (inside images.IMAGES_DIR, resolved at call time):
  images/<slug>/linked/<id>.<ext>   the picture
  images/<slug>/linked/<id>.json    its record

A record is {id, file, role, tag, note, verdict, provenance, source {forge, file}, linkedAt}; id is
12 lowercase hex chars. Nothing here reads, writes or deletes the neutral reference files, and no
function deletes anything it did not create: remove() deletes exactly the one picture and record it
is asked for. Routes and the link-target descriptor are built on top of this module elsewhere.
"""

import json
import os
import re
import time
import uuid

from . import images, store

ROLES = ("neutral-reference", "outfit", "cameo-variant", "storyboard-still", "expression", "other")
VERDICTS = ("approved", "rejected", "needs-work")
EDITABLE = ("role", "tag", "note", "verdict")
_ID_RE = re.compile(r"^[0-9a-f]{12}$")


class ValidationError(ValueError):
    """Bad input (unknown role or verdict, unsupported or oversized image, malformed id/slug)."""


class NotFound(LookupError):
    """Unknown character, or no linked image with that id."""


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
    root = os.path.realpath(images.IMAGES_DIR)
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


def _read(d, image_id):
    try:
        with open(os.path.join(d, image_id + ".json"), encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        return None
    name = str(rec.get("file", "")) if isinstance(rec, dict) else ""
    if not name or os.path.basename(name) != name or not os.path.isfile(os.path.join(d, name)):
        return None
    return rec


def _write(d, rec):
    with open(os.path.join(d, rec["id"] + ".json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)


def list_images(slug):
    """All linked records for slug, newest first; an entry with none (or no folder yet) gives []."""
    _entry(slug)
    d = _dir(slug)
    if not os.path.isdir(d):
        return []
    recs = []
    for name in os.listdir(d):
        if name.endswith(".json") and _ID_RE.match(name[:-5]):
            rec = _read(d, name[:-5])
            if rec:
                recs.append(rec)
    recs.sort(key=lambda r: (r.get("linkedAt") or 0, r["id"]), reverse=True)
    return recs


def add(slug, data_bytes, ext, role, tag="", note="", verdict="needs-work", provenance=None, source=None):
    """Store one picture and its record; returns the record. Raises ValidationError, NotFound, ReadOnlyEntry."""
    _entry(slug, write=True)
    ext = (ext or "").lower()
    if ext not in images.EXTS:
        raise ValidationError("unsupported image type (png, jpg, jpeg, webp)")
    if not data_bytes or len(data_bytes) > images.MAX_BYTES:
        raise ValidationError("image is empty or larger than %d MB" % (images.MAX_BYTES // 1048576))
    _check_choice(role, ROLES, "role")
    _check_choice(verdict, VERDICTS, "verdict")
    if provenance is not None and not isinstance(provenance, dict):
        raise ValidationError("provenance must be an object")
    if source is not None and not isinstance(source, dict):
        raise ValidationError("source must be an object")
    d = _dir(slug)
    os.makedirs(d, exist_ok=True)
    image_id = uuid.uuid4().hex[:12]
    rec = {"id": image_id, "file": image_id + ext, "role": role, "tag": _text(tag, "tag"), "note": _text(note, "note"),
           "verdict": verdict, "provenance": provenance or {},
           "source": {"forge": str((source or {}).get("forge", "")), "file": str((source or {}).get("file", ""))},
           "linkedAt": time.time()}
    with open(os.path.join(d, rec["file"]), "wb") as fh:
        fh.write(data_bytes)
    _write(d, rec)
    return rec


def update(slug, image_id, **fields):
    """Change role, tag, note and/or verdict of one record (nothing else is editable); returns the record."""
    _entry(slug, write=True)
    unknown = sorted(set(fields) - set(EDITABLE))
    if unknown:
        raise ValidationError("not editable: %s" % ", ".join(unknown))
    d = _dir(slug)
    rec = _read(d, _check_id(image_id))
    if not rec:
        raise NotFound("no such linked image")
    if "role" in fields:
        _check_choice(fields["role"], ROLES, "role")
    if "verdict" in fields:
        _check_choice(fields["verdict"], VERDICTS, "verdict")
    for k in ("tag", "note"):
        if k in fields:
            fields[k] = _text(fields[k], k)
    rec.update(fields)
    _write(d, rec)
    return rec


def remove(slug, image_id):
    """Delete exactly this linked picture and its record; returns the id. Nothing else is touched."""
    _entry(slug, write=True)
    d = _dir(slug)
    rec = _read(d, _check_id(image_id))
    if not rec:
        raise NotFound("no such linked image")
    os.remove(os.path.join(d, rec["file"]))
    os.remove(os.path.join(d, image_id + ".json"))
    return image_id


def file_path(slug, image_id):
    """Absolute path of the picture for image_id (readable even for samples), or NotFound."""
    _entry(slug)
    d = _dir(slug)
    rec = _read(d, _check_id(image_id))
    if not rec:
        raise NotFound("no such linked image")
    return os.path.join(d, rec["file"])
