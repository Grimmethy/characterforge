"""Interview jobs: file-based request/result exchange with Agent Manager.

CharacterForge never calls a model itself. An interview draft is a REQUEST file the app
writes to `jobs/requests/<id>.json`; the `character_interview` task source (am/) turns
each unanswered request into an Agent Manager task, so the pipeline's workers, GPU
arbitration and pinned context run the model call. When the task is applied, am/ writes
`jobs/results/<id>.json`, which the UI polls.

    request: {id, kind: section|keywords|backstory, priority: low|premium, seed, name, section, section_title,
              questions: [{id, prompt}], known: {qid: answer}, created}
    result : {id, status: done|error, drafts|text, error?, finished}
"""

import json
import os
import time
import uuid

from . import questions

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JOBS_DIR = os.environ.get("CHARACTERFORGE_JOBS_DIR") or os.path.join(ROOT, "jobs")
REQ_DIR = os.path.join(JOBS_DIR, "requests")
RES_DIR = os.path.join(JOBS_DIR, "results")
# Death-account jobs live OUTSIDE requests/ so the interview source (which lists only
# <JOBS_DIR>/requests, non-recursively) and pending_count() never see them.
DEATH_DIR = os.path.join(JOBS_DIR, "death_account")
DEATH_REQ_DIR = os.path.join(DEATH_DIR, "requests")
DEATH_DONE_DIR = os.path.join(DEATH_DIR, "done")

_KEYWORD_KEYS = ("name", "species", "age", "pronouns", "hook", "silhouette", "build",
                 "clothing", "palette", "iconography", "species_traits")
_MECHANICS_KEYS = {"dnd_class", "alignment", "abilities_scores", "proficiencies",
                   "equipment", "spells", "combat_stats"}


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _read(path):
    """None only when the file does not exist; a file that exists but is unreadable or
    does not parse (e.g. a partial write) raises ValueError naming the path."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise ValueError("corrupt or unreadable job file %s: %s" % (path, exc)) from exc


def _tier(priority):
    return "premium" if priority == "premium" else "low"


def submit_section(seed, section_id, answers, priority="low"):
    """Request drafts for a section's blank questions. Returns job id, or None if the
    section has nothing left to draft."""
    sec = questions.SECTION_BY_ID[section_id]
    todo = [{"id": q[0], "prompt": q[1]} for q in sec["questions"]
            if not str(answers.get(q[0], "")).strip()]
    if not todo:
        return None
    return _submit({"kind": "section", "priority": _tier(priority), "seed": seed, "section": section_id,
                    "section_title": sec["title"], "questions": todo,
                    "known": {k: v for k, v in answers.items() if str(v).strip()}})


def submit_text(kind, name, answers, priority="low"):
    keys = (_KEYWORD_KEYS if kind == "keywords"
            else tuple(a for a in answers if a not in _MECHANICS_KEYS))
    return _submit({"kind": kind, "priority": _tier(priority), "name": name,
                    "known": {k: answers[k] for k in keys if str(answers.get(k, "")).strip()}})


def _submit(body):
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    _write(os.path.join(REQ_DIR, jid + ".json"),
           dict(body, id=jid, created=time.strftime("%Y-%m-%dT%H:%M:%S")))
    return jid


def _check_death_event_id(death_event_id):
    """Reject anything that is not a plain alphanumeric id before it becomes a path."""
    if not isinstance(death_event_id, str) or not death_event_id or not death_event_id.replace("-", "").isalnum():
        raise ValueError("invalid death_event_id: %r" % (death_event_id,))


def submit_death_account(slug, death_event_id):
    """Write a death-account request to death_account/requests/<death_event_id>.json.
    Returns the written record {id, slug, death_event_id, created}."""
    _check_death_event_id(death_event_id)
    if not isinstance(slug, str) or not slug:
        raise ValueError("invalid slug: %r" % (slug,))
    rec = {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6],
           "slug": slug,
           "death_event_id": death_event_id,
           "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    _write(os.path.join(DEATH_REQ_DIR, death_event_id + ".json"), rec)
    return rec


def finish_death_account(death_event_id):
    """Move a death-account request to death_account/done/. Returns the done path.
    Finishing an already-finished id returns the same path; an unknown id raises
    FileNotFoundError."""
    _check_death_event_id(death_event_id)
    src = os.path.join(DEATH_REQ_DIR, death_event_id + ".json")
    dst = os.path.join(DEATH_DONE_DIR, death_event_id + ".json")
    if not os.path.isfile(src):
        if os.path.isfile(dst):
            return dst
        raise FileNotFoundError("no death-account request for %s" % death_event_id)
    os.makedirs(DEATH_DONE_DIR, exist_ok=True)
    os.replace(src, dst)
    return dst


def status(jid):
    if not jid.replace("-", "").isalnum():
        return None
    try:
        res = _read(os.path.join(RES_DIR, jid + ".json"))
    except ValueError as exc:
        return {"id": jid, "status": "error", "error": str(exc)}
    if res:
        return res
    if os.path.isfile(os.path.join(REQ_DIR, jid + ".json")):
        return {"id": jid, "status": "pending"}
    return None


def _names(directory):
    """*.json file names in a directory; a directory that does not exist yet (results/ is only
    created by the first applied result) is simply empty, not an error."""
    try:
        return {f for f in os.listdir(directory) if f.endswith(".json")}
    except FileNotFoundError:
        return set()


def pending_count():
    return len(_names(REQ_DIR) - _names(RES_DIR))


def oldest_pending_seconds():
    """Age of the oldest request with no result yet (0 if none), so the UI can flag a queue
    that Agent Manager is not draining."""
    ages = [time.time() - os.path.getmtime(os.path.join(REQ_DIR, f)) for f in _names(REQ_DIR) - _names(RES_DIR)]
    return int(max(ages)) if ages else 0
