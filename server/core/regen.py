"""Sprite -> regeneration prompt, run through Agent Manager in two steps (am/regen-prompt.js).

SceneForge sends a sprite; CharacterForge files a request and Agent Manager does the model work:
  1. `character_sprite_describe`  a vision model LOOKS at the picture and writes a neutral description
  2. `character_regen_prompt`     the writer model turns the description into a prompt for a redraw and
                                  decides which existing character this is (or none)
CharacterForge never calls a model. Files, all under jobs/regen/ (git-ignored):

    requests/<id>.json   {id, hint, name, image, roster, created}      what to describe
    images/<id>.<ext>    the picture
    describe/<id>.json   {id, status: done|error, description|error}   step 1 result
    results/<id>.json    {id, status: done|error, proposal|error}      step 2 result (or an early error)
    proposal: {match: slug|null, confidence 0-1, reason, name, species, species_phrase, outfit, prompt, negative}
"""

import json
import os
import time
import uuid

from . import jobs, store

REGEN_DIR = os.path.join(jobs.JOBS_DIR, "regen")
MAX_IMAGE = 10 * 1024 * 1024
_MAGIC = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"RIFF", "webp"))


def _dir(name):
    return os.path.join(REGEN_DIR, name)


def _ext(data):
    for magic, ext in _MAGIC:
        if data.startswith(magic):
            return ext
    return None


def roster():
    """What the writer may match against: every real character (not archetype skeletons), with the start of its keyword block."""
    out = []
    for row in store.list_all():
        if row["kind"] == "archetype":
            continue
        c = store.get(row["slug"]) or {}
        out.append({"slug": row["slug"], "name": row["name"], "species": row["species"], "hook": row["hook"][:140],
                    "keywords": str(c.get("keywords") or "")[:220]})
    return out


def submit(image_bytes, hint="", name=""):
    """File a request for one sprite picture. ValueError for something that is not a PNG/JPEG/WebP or is too big."""
    ext = _ext(image_bytes or b"")
    if not ext:
        raise ValueError("the image must be a PNG, JPEG or WebP")
    if len(image_bytes) > MAX_IMAGE:
        raise ValueError("the image is over 10 MB")
    rid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    os.makedirs(_dir("images"), exist_ok=True)
    img = os.path.join(_dir("images"), "%s.%s" % (rid, ext))
    with open(img, "wb") as fh:
        fh.write(image_bytes)
    jobs._write(os.path.join(_dir("requests"), rid + ".json"),
                {"id": rid, "hint": str(hint or "")[:500], "name": str(name or "")[:120], "image": img,
                 "roster": roster(), "created": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return rid


def status(rid):
    """pending (waiting for the vision step) | writing (described, waiting for the writer) | done | error."""
    if not str(rid).replace("-", "").isalnum():
        return None
    res = jobs._read(os.path.join(_dir("results"), rid + ".json"))
    if res:
        return res
    desc = jobs._read(os.path.join(_dir("describe"), rid + ".json"))
    if desc and desc.get("status") == "done":
        return {"id": rid, "status": "writing", "description": desc.get("description", "")}
    if os.path.isfile(os.path.join(_dir("requests"), rid + ".json")):
        return {"id": rid, "status": "describing"}
    return None
