"""Draft Character Forge cards for inventory pieces.

make_card(piece) finds the card that already holds a product name (a stored entry tagged ref:<name>, matched without
regard to case) and adds the piece's inv:<code> tag to it, or creates one draft card for the piece. The product name is
kept only in the ref:<name> tag and in the private backstory line; it is in no public field.

No timer, watcher or wake-up: make_card is a direct function call from its caller.
"""
from . import store

PROJECT = "sgc-mascots"


def _field(piece, key):
    if isinstance(piece, dict):
        return piece.get(key)
    return getattr(piece, key, None)


def _required(piece, key):
    value = str(_field(piece, key) or "").strip()
    if not value:
        raise ValueError("%s is required" % key)
    return value


def _matches(name):
    """Character summaries carrying the ref:<name> tag, saved entries only (samples are read-only), smallest slug first."""
    rows = store.search(tags=("ref:" + name,))
    return sorted((r for r in rows if not r["sample"]), key=lambda r: r["slug"])


def make_card(piece):
    """Return {slug, created}. Raises ValueError naming `code` or `name` when either is missing or empty."""
    code = _required(piece, "code")
    name = _required(piece, "name")
    mini_count = _field(piece, "mini_count")
    mini_count = int(mini_count) if mini_count not in (None, "") else 1
    ref_tag = "ref:" + name
    inv_tag = "inv:" + code

    hits = _matches(name)
    if hits:
        hit = hits[0]
        tags = list(hit["tags"])
        if inv_tag.lower() not in tags:
            store.save_detail({"slug": hit["slug"], "tags": tags + [inv_tag]})
        return {"slug": hit["slug"], "created": False}

    card = {
        "name": "New piece " + code,
        "project": PROJECT,
        "status": "draft",
        "autofill": True,
        "tags": ["sgc", "from-inventory", ref_tag, inv_tag],
        "backstory": "Internal reference (never public): " + name,
    }
    if mini_count > 1:
        card["unit"] = mini_count
    saved = store.save_detail(card)
    return {"slug": saved["slug"], "created": True}
