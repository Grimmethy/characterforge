"""FF-9/9a: the single compaction gate. A protected or favourite character is never compacted.

Both compaction routes (POST /api/characters/<slug>/compact and POST /api/characters/<slug>/history/compact)
go through compact_character, so there is one gate. Compaction only appends the 'compacted' event via
history.compact_history; it never deletes or rewrites the raw log.
"""
from core import history


class CompactionRefused(Exception):
    """Raised when a character may not be compacted. `reason` is 'protected' or 'favourite'."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def refusal_reason(character):
    """None if the character may be compacted, else the reason it may not. A missing or null `protected` reads as protected."""
    protected = character.get("protected")
    if protected is None or bool(protected):
        return "protected"
    if character.get("favourite") is True:
        return "favourite"
    return None


def is_compactable(character):
    return refusal_reason(character) is None


def compact_character(slug, character, archive_link, sim_date=""):
    """Gate first, then append the 'compacted' event. Raises CompactionRefused before any write."""
    reason = refusal_reason(character)
    if reason is not None:
        raise CompactionRefused(reason)
    return history.compact_history(slug, archive_link, sim_date)
