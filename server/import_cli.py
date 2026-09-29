"""Command-line import, used by the vault-watch systemd unit (deploy/).

    python server/import_cli.py [--sources promptforge,secondbrain]

Runs the same idempotent, non-destructive import as the UI button / POST /api/import and
prints one line per created character plus a summary. Exits 0 unless a source directory could
not be read at all, so a transient vault problem shows up as a failed unit run, not silence.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import importer  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sources", default="promptforge,secondbrain")
    args = ap.parse_args(argv)
    sources = [s for s in args.sources.split(",") if s in ("promptforge", "secondbrain")]
    report = importer.import_all(sources)
    for r in report:
        if r["action"] == "created":
            print(f"created {r['slug']} (from {r['source']}: {r['file']})")
        elif r["action"] == "error":
            print(f"ERROR {r['source']} {r['file']}: {r.get('reason')}", file=sys.stderr)
    created = sum(r["action"] == "created" for r in report)
    print(f"import: {created} created, {sum(r['action'] == 'skipped' for r in report)} skipped, "
          f"{sum(r['action'] == 'error' for r in report)} errors")
    return 1 if any(r["action"] == "error" for r in report) else 0


if __name__ == "__main__":
    sys.exit(main())
