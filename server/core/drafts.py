"""Auto-mode proposals (drafts/<slug>.json), written by the `character_autofill` Agent
Manager source (am/character-autofill.js) from Second Brain character notes.

A draft is a PROPOSAL: nothing here touches characters/ or the vault. The UI opens a
`ready` draft in the normal editor; saving it creates a real character and `accept`s the
draft, `dismiss` retires it. Both statuses are terminal, so the source never re-drafts it.
"""

import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DRAFTS_DIR = os.environ.get("CHARACTERFORGE_DRAFTS_DIR") or os.path.join(ROOT, "drafts")


def _path(slug):
    safe = "".join(c for c in str(slug) if c.isalnum() or c in "_-")
    return os.path.join(DRAFTS_DIR, safe + ".json") if safe else None


def get(slug):
    p = _path(slug)
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, TypeError, ValueError):
        return None


def list_open():
    """Drafts still awaiting a human decision (drafting or ready), newest first."""
    out = []
    try:
        names = os.listdir(DRAFTS_DIR)
    except OSError:
        return out
    for fn in names:
        if not fn.endswith(".json"):
            continue
        d = get(fn[:-5])
        if d and d.get("status") in ("drafting", "ready"):
            out.append({"slug": d["slug"], "name": d.get("name") or d["slug"], "status": d["status"],
                        "progress": f"{len(d.get('done', []))} steps", "updated": d.get("updated", "")})
    return sorted(out, key=lambda d: d["updated"], reverse=True)


def resolve(slug, status):
    """Mark a draft accepted/dismissed. Only a ready draft can be accepted."""
    d = get(slug)
    if not d or (status == "accepted" and d.get("status") != "ready"):
        return None
    d["status"] = status
    d["resolved"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    tmp = _path(slug) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, _path(slug))
    return d
