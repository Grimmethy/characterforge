"""Death notes as history-log events (FF-3/3b).

A death is a history event of type 'death' with payload {sim_date, age, cause, place, present, account: null}.
A reversal appends a 'death_reversed' event {sim_date, by: 'God', note, death_event_id}. Neither edits or
deletes the original death line. Death notes are derived from the log on every render; nothing is stored twice.
"""
import uuid

from core import history

DEATH_TYPE = "death"
REVERSAL_TYPE = "death_reversed"
REVERSER = "God"


class InvalidDeath(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


class DeathNotFound(LookupError):
    pass


class AlreadyReversed(Exception):
    def __init__(self, event_id):
        super().__init__("death already reversed: " + str(event_id))
        self.event_id = event_id


class UnreadableLog(Exception):
    def __init__(self, lines):
        super().__init__("history.jsonl has unreadable lines: " + ", ".join(str(n) for n in lines))
        self.lines = lines


def validate_death_payload(payload):
    """Return a list of errors (empty when valid)."""
    if not isinstance(payload, dict):
        return ["death payload must be a JSON object"]
    errors = []
    required = ("sim_date", "age", "cause", "place", "present", "account")
    for k in required:
        if k not in payload:
            errors.append("missing field: " + k)
    for k in payload:
        if k not in required:
            errors.append("unknown field: " + str(k))
    if "sim_date" in payload and not isinstance(payload["sim_date"], str):
        errors.append("sim_date must be a string")
    if "age" in payload:
        a = payload["age"]
        if isinstance(a, bool) or not isinstance(a, int):
            errors.append("age must be an integer")
    for k in ("cause", "place"):
        if k in payload and not isinstance(payload[k], str):
            errors.append(k + " must be a string")
    if "present" in payload:
        p = payload["present"]
        if not isinstance(p, list) or not all(isinstance(s, str) and s.strip() for s in p):
            errors.append("present must be a list of slug strings")
    if "account" in payload and payload["account"] is not None:
        errors.append("account must be null")
    return errors


def record_death(slug, payload):
    """Validate and append a death event. Raises InvalidDeath (400) with nothing written."""
    errors = validate_death_payload(payload)
    if errors:
        raise InvalidDeath(errors)
    envelope = {"event_id": uuid.uuid4().hex, "sim_date": payload["sim_date"], "type": DEATH_TYPE,
                "payload": payload, "version": history.ENVELOPE_VERSION}
    history.append_event(slug, envelope)
    return envelope


def death_events(events):
    """The death events in file order; n (1-based) is the index into this list."""
    return [e for e in events if isinstance(e, dict) and e.get("type") == DEATH_TYPE]


def reverse_death(slug, n, sim_date, note=""):
    """Append a death_reversed event for the n-th death. Index lookup and append happen under one lock.

    Raises DeathNotFound (404), AlreadyReversed (409) or UnreadableLog (500); nothing is written on any of them.
    """
    if not isinstance(sim_date, str):
        raise InvalidDeath(["sim_date must be a string"])
    if not isinstance(note, str):
        raise InvalidDeath(["note must be a string"])
    path = history.history_path(slug)
    with history._lock_for(path):
        events, unreadable = history.read_events(slug)
        if unreadable:
            raise UnreadableLog(unreadable)
        deaths = death_events(events)
        if not isinstance(n, int) or n < 1 or n > len(deaths):
            raise DeathNotFound("no death #" + str(n))
        target = deaths[n - 1]["event_id"]
        for e in events:
            if isinstance(e, dict) and e.get("type") == REVERSAL_TYPE \
                    and e.get("payload", {}).get("death_event_id") == target:
                raise AlreadyReversed(target)
        envelope = {"event_id": uuid.uuid4().hex, "sim_date": sim_date, "type": REVERSAL_TYPE,
                    "payload": {"sim_date": sim_date, "by": REVERSER, "note": note,
                                "death_event_id": target},
                    "version": history.ENVELOPE_VERSION}
        history.append_event(slug, envelope)
    return envelope


def derive_death_notes(events):
    """Death records in file order, each with reversed_by (the reversal's sim_date) or None."""
    reversals = {}
    for e in events:
        if isinstance(e, dict) and e.get("type") == REVERSAL_TYPE:
            p = e.get("payload") or {}
            if "death_event_id" in p:
                reversals[p["death_event_id"]] = p.get("sim_date", e.get("sim_date"))
    out = []
    for d in death_events(events):
        out.append({"event_id": d["event_id"], "payload": d["payload"],
                    "reversed_by": reversals.get(d["event_id"])})
    return out
