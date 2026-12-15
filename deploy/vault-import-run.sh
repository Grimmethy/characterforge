#!/usr/bin/env bash
# Run the vault import, then check the vault directory again: a note written while the import was running
# would not re-fire the path unit (systemd does not start a service that is already running), so the import
# runs again until the directory has not changed during a run. Used by characterforge-vault-import.service
# in place of a safety-net timer.
set -euo pipefail
VAULT="${CHARACTERFORGE_VAULT:?CHARACTERFORGE_VAULT is not set}"
PY="${CHARACTERFORGE_PYTHON:?CHARACTERFORGE_PYTHON is not set}"
CLI="${CHARACTERFORGE_IMPORT_CLI:?CHARACTERFORGE_IMPORT_CLI is not set}"
stamp() { find "$VAULT" -maxdepth 1 -printf '%T@ %p\n' | sort | md5sum; }
while :; do
  before="$(stamp)"
  "$PY" "$CLI" --sources secondbrain
  [ "$(stamp)" = "$before" ] && break
done
