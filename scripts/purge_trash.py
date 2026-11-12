#!/usr/bin/env python3
"""Delete linked pictures that have been in a .trash folder for more than a day (what the server also does at start and after a remove).

    python3 scripts/purge_trash.py [--max-age-s 86400] [--dry-run]

Run it from anywhere; CHARACTERFORGE_DIR and the images folder come from the same settings as the server. Standard library only.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import linked_images  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age-s", type=int, default=linked_images.TRASH_MAX_AGE_S)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.dry_run:
        items = linked_images.list_trash()
        old = [i for i in items if i["age_s"] > a.max_age_s]
        print("%d in the trash, %d older than %d s would be deleted" % (len(items), len(old), a.max_age_s))
        return 0
    gone = linked_images.purge_trash(a.max_age_s)
    print("deleted %d files, %d bytes" % (len(gone), sum(g["bytes"] for g in gone)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
