"""Account-scoped storage and tier caps (features: FF-1/1a and FF-1/1b).

FF-1/1a: Account-scoped storage paths
--------------------------------------
The account comes from each request's X-Account-Id header; a missing header is the OWNER account. The owner keeps the existing folders unchanged
(store.USER_DIR = characters/, images.IMAGES_DIR = images/). Every other account gets its own library:

    libraries/<account-id>/characters/
    libraries/<account-id>/images/

created lazily on first write (the store and image code already create folders on write). The libraries root is <repo>/libraries, overridable with
CHARACTERFORGE_LIBRARIES_DIR; it is git-ignored. An account id must fully match [a-z0-9_-]{1,64}; anything else (dots, slashes, '..', upper case,
empty) is rejected with InvalidAccount -> HTTP 400, so an id can never name a folder outside the libraries root.

The current account is a ContextVar set per request (server/app.py before_request), so store, images and linked_images read their folders through
user_dir() / images_dir() at call time without an extra argument on every function. No timer or poll is involved.

FF-1/1b: Tier caps
------------------
A per-account character limit is configured in data/tiers.json, which maps tier name -> max characters. The file is shipped empty ({}). The owner is
unlimited. Any account not in data/tiers.json (i.e. the tiers file is configured and the account's tier is not listed, or the tiers file is empty and
the account is not the owner) gets 403 'account not configured'. When a configured account is at its cap, creation returns 409 with a clear message and
the library is byte-identical to before (nothing is written, nothing is deleted). The cap is checked at creation time only (prior is None); edits to
existing characters never trigger it. No polling or timer is involved: the check runs inline on the creation request.
"""
import json
import os
import re
from contextvars import ContextVar

ACCOUNT_ID_RE = re.compile(r"[a-z0-9_-]{1,64}")
HEADER = "X-Account-Id"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TIERS_PATH = os.path.join(ROOT, "data", "tiers.json")

_current = ContextVar("characterforge_account", default=None)   # None = the owner account


class InvalidAccount(ValueError):
    pass


class AccountNotConfigured(Exception):
    """Raised when a non-owner account is not listed in data/tiers.json."""
    pass


class CapReached(Exception):
    """Raised when a configured account is at its character limit."""
    pass


def libraries_root():
    return os.environ.get("CHARACTERFORGE_LIBRARIES_DIR") or os.path.join(ROOT, "libraries")


def resolve(header_value):
    """The account id from an X-Account-Id header value: None (owner) when missing or blank, else the validated id."""
    if header_value is None or str(header_value).strip() == "":
        return None
    value = str(header_value).strip()
    if not ACCOUNT_ID_RE.fullmatch(value):
        raise InvalidAccount(f"invalid account id {value!r}: use 1 to 64 of a-z, 0-9, _ and -")
    return value


def set_current(account):
    """Set the account for the rest of this request (or test); returns a token for reset()."""
    if account is not None and not ACCOUNT_ID_RE.fullmatch(account):
        raise InvalidAccount(f"invalid account id {account!r}")
    return _current.set(account)


def reset(token):
    _current.reset(token)


def current():
    return _current.get()


def is_owner():
    return _current.get() is None


def _library(kind):
    account = _current.get()
    root = os.path.realpath(libraries_root())
    path = os.path.realpath(os.path.join(root, account, kind))
    if not path.startswith(root + os.sep):   # belt and braces: the id rule already makes this impossible
        raise InvalidAccount("account library escapes the libraries folder")
    return path


def user_dir(owner_dir):
    """The characters folder of the current account: owner_dir (store.USER_DIR) for the owner."""
    return owner_dir if is_owner() else _library("characters")


def images_dir(owner_dir):
    """The images folder of the current account: owner_dir (images.IMAGES_DIR) for the owner."""
    return owner_dir if is_owner() else _library("images")


def _load_tiers():
    """Load data/tiers.json. Returns the parsed mapping (tier name -> max chars), or {} if the file is missing/empty/unparseable."""
    try:
        with open(TIERS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        return data
    except (OSError, json.JSONDecodeError):
        return {}


def check_creation_allowed():
    """Check whether the current account may create a new character.

    Rules:
      - The owner (no X-Account-Id) is always allowed.
      - If data/tiers.json is empty (shipped state), any non-owner account is rejected with AccountNotConfigured.
      - If the tiers file is configured and the current account's tier is not listed, the account is rejected with AccountNotConfigured.
      - If the current account's tier is listed and the account is at its cap, raise CapReached.
      - Otherwise, the account is allowed.

    The cap is checked at creation time only; this function is called from the POST /api/characters handler only when prior is None.
    No polling or timer is involved.
    """
    if is_owner():
        return

    account_id = current()
    tiers = _load_tiers()

    # Find the account's tier: look for a tier whose value (max chars) is >= 1 and whose tier name matches the account id.
    # The tiers file maps tier name -> max characters. The account id IS the tier name (each account is assigned one tier).
    # If the tiers file is empty, no account is configured (other than the owner).
    if not tiers:
        raise AccountNotConfigured(f"account not configured: {account_id!r} has no tier in data/tiers.json (shipped empty; the owner sets tier names and caps at launch)")

    # Find which tier this account belongs to: the tier name equals the account id.
    tier_name = account_id
    if tier_name not in tiers:
        raise AccountNotConfigured(f"account not configured: tier {tier_name!r} for {account_id!r} is not listed in data/tiers.json")

    max_chars = tiers[tier_name]
    if not isinstance(max_chars, int) or max_chars < 0:
        raise AccountNotConfigured(f"account {account_id!r} has an invalid cap in data/tiers.json: {max_chars!r}")

    # Count existing characters for this account.
    account_chars_dir = os.path.join(libraries_root(), account_id, "characters")
    count = 0
    if os.path.isdir(account_chars_dir):
        for entry in os.listdir(account_chars_dir):
            if entry.endswith(".md"):
                count += 1

    if count >= max_chars:
        raise CapReached(f"account {account_id!r} (tier {tier_name!r}) has reached its cap of {max_chars} characters")
