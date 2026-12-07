"""Account-scoped storage (feature: CharacterForge for the WorldForge sim, FF-1/1a).

The account comes from each request's X-Account-Id header; a missing header is the OWNER account. The owner keeps the existing folders unchanged
(store.USER_DIR = characters/, images.IMAGES_DIR = images/). Every other account gets its own library:

    libraries/<account-id>/characters/
    libraries/<account-id>/images/

created lazily on first write (the store and image code already create folders on write). The libraries root is <repo>/libraries, overridable with
CHARACTERFORGE_LIBRARIES_DIR; it is git-ignored. An account id must fully match [a-z0-9_-]{1,64}; anything else (dots, slashes, '..', upper case,
empty) is rejected with InvalidAccount -> HTTP 400, so an id can never name a folder outside the libraries root.

The current account is a ContextVar set per request (server/app.py before_request), so store, images and linked_images read their folders through
user_dir() / images_dir() at call time without an extra argument on every function. No timer or poll is involved.
"""
import os
import re
from contextvars import ContextVar

ACCOUNT_ID_RE = re.compile(r"[a-z0-9_-]{1,64}")
HEADER = "X-Account-Id"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_current = ContextVar("characterforge_account", default=None)   # None = the owner account


class InvalidAccount(ValueError):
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
