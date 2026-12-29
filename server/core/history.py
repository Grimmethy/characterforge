"""Append-only per-character event log (FF-3/3a).

Each character keeps `<slug>.history.jsonl` next to its file. Every line is an opaque sim-core event
wrapped in an envelope {event_id, sim_date, type, payload, version}. Only the envelope is validated;
`payload` passes through untouched. Lines are never rewritten, truncated or deleted.

Nothing here polls or runs on a timer: a write happens only when a caller (the sim's POST, or
record_protected_change) calls in.
"""
import json
import os
import threading
import uuid

from core import store

ENVELOPE_VERSION = 1
ENVELOPE_FIELDS = ("event_id", "sim_date", "type", "payload", "version")
PROTECTED_CHANGED = "protected_changed"
# FF-3/3d: history events kept in the life summary of a compacted record. The sim posts converted/captured/released;
# compacted is posted only through compact_history (POST /api/characters/<slug>/history/compact), never raw.
CONVERTED = "converted"
CAPTURED = "captured"
RELEASED = "released"
COMPACTED = "compacted"
LIFE_TYPES = frozenset((CONVERTED, CAPTURED, RELEASED))

# FF-10/10a: body state events. The sim posts these when a body changes; nothing here polls or
# runs on a timer. Payload schema is opaque to history.py -- only the envelope is validated.
# `forms/<form>.json` and `data/body-parts.json` (MechanicsForge) are the source of part lists.
BODY_PART_ADDED = "body_part_added"
INJURED = "injured"
HEALED = "healed"
PART_REPLACED = "part_replaced"
BODY_TYPES = frozenset((BODY_PART_ADDED, INJURED, HEALED, PART_REPLACED))

_locks = {}
_locks_guard = threading.Lock()


class InvalidEnvelope(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


class DuplicateEvent(Exception):
    def __init__(self, event_id):
        super().__init__("duplicate event_id: " + str(event_id))
        self.event_id = event_id


def validate_envelope(obj):
    """Return a list of envelope errors (empty when valid). Payload contents are not inspected."""
    if not isinstance(obj, dict):
        return ["envelope must be a JSON object"]
    errors = []
    for k in ENVELOPE_FIELDS:
        if k not in obj:
            errors.append("missing field: " + k)
    for k in obj:
        if k not in ENVELOPE_FIELDS:
            errors.append("unknown field: " + str(k))
    if "event_id" in obj and not (isinstance(obj["event_id"], str) and obj["event_id"].strip()):
        errors.append("event_id must be a non-empty string")
    if "type" in obj and not (isinstance(obj["type"], str) and obj["type"].strip()):
        errors.append("type must be a non-empty string")
    if "sim_date" in obj and not isinstance(obj["sim_date"], str):
        errors.append("sim_date must be a string")
    if "version" in obj:
        v = obj["version"]
        if isinstance(v, bool) or not isinstance(v, int) or v != ENVELOPE_VERSION:
            errors.append("version must be " + str(ENVELOPE_VERSION))
    return errors


def history_path(slug):
    name = store.slugify(slug)
    if not name:
        raise ValueError("character slug is empty")
    return os.path.join(store.user_dir(), name + ".history.jsonl")


def _lock_for(path):
    with _locks_guard:
        return _locks.setdefault(path, threading.RLock())


def _ends_mid_line(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return False
    with open(path, "rb") as fh:
        fh.seek(-1, os.SEEK_END)
        return fh.read(1) != b"\n"


def read_events(slug):
    """Return (events, unreadable_line_numbers). A line that does not parse is reported, never dropped silently."""
    path = history_path(slug)
    events, unreadable = [], []
    if not os.path.exists(path):
        return events, unreadable
    with open(path, "r", encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                unreadable.append(n)
    return events, unreadable


def append_event(slug, envelope):
    """Validate and append one event. Raises InvalidEnvelope (400) or DuplicateEvent (409); writes nothing on either."""
    errors = validate_envelope(envelope)
    if errors:
        raise InvalidEnvelope(errors)
    path = history_path(slug)
    with _lock_for(path):
        events, _ = read_events(slug)
        seen = {e.get("event_id") for e in events if isinstance(e, dict)}
        if envelope["event_id"] in seen:
            raise DuplicateEvent(envelope["event_id"])
        line = json.dumps(envelope, ensure_ascii=False) + "\n"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if _ends_mid_line(path):
            # a crash left a partial last line: terminate it so the new event starts on its own line.
            # The partial line stays where it is and read_events keeps reporting it.
            line = "\n" + line
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
    return envelope


def record_protected_change(slug, old, new):
    """Append a protected_changed event. sim_date is empty: the change is recorded by CharacterForge, not the sim."""
    envelope = {"event_id": uuid.uuid4().hex, "sim_date": "", "type": PROTECTED_CHANGED,
                "payload": {"old": old, "new": new}, "version": ENVELOPE_VERSION}
    return append_event(slug, envelope)


class UnreadableHistory(Exception):
    def __init__(self, lines):
        super().__init__("unreadable history lines: " + ", ".join(str(n) for n in lines))
        self.lines = lines


def _kept_types():
    from core import death  # imported here: death depends on this module
    return LIFE_TYPES | {death.DEATH_TYPE, death.REVERSAL_TYPE}


def compact_history(slug, archive_link, sim_date=""):
    """FF-3/3d: append a 'compacted' record. Raw lines are never rewritten or deleted.

    archive_link is the path or URI of the archived raw log, supplied by the sim. life_summary keeps,
    in file order, every converted/captured/released event and every death or reversal event.
    Raises ValueError (bad archive_link), UnreadableHistory (an unparseable line: nothing is written).
    """
    if not isinstance(archive_link, str) or not archive_link.strip():
        raise ValueError("archive_link must be a non-empty string")
    path = history_path(slug)
    with _lock_for(path):
        events, unreadable = read_events(slug)
        if unreadable:
            raise UnreadableHistory(unreadable)
        kept_types = _kept_types()
        kept = [e for e in events if isinstance(e, dict) and e.get("type") in kept_types]
        life_summary = [{"type": e.get("type"), "event_id": e.get("event_id"), "sim_date": e.get("sim_date"),
                         "payload": e.get("payload")} for e in kept]
        envelope = {"event_id": uuid.uuid4().hex, "sim_date": sim_date, "type": COMPACTED,
                    "payload": {"archive_link": archive_link, "life_summary": life_summary,
                                "kept_count": len(kept), "kept_ids": [e.get("event_id") for e in kept]},
                    "version": ENVELOPE_VERSION}
        return append_event(slug, envelope)
