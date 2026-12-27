#!/usr/bin/env bash
# Install (or --uninstall) a systemd USER path unit that runs the CharacterForge import
# whenever a file in the Second Brain's Characters/ directory is created or written, and one
# import at every login (for changes made while the machine was off). There is no timer:
# a note written while an import is running is caught by deploy/vault-import-run.sh, which
# checks the directory again before it exits.
#
#   ./deploy/install-vault-trigger.sh [--vault DIR] [--characters-dir DIR] [--name NAME]   install + enable
#   ./deploy/install-vault-trigger.sh --uninstall [--name NAME]       remove
#
# Event-driven and independent of Agent Manager and of the CharacterForge app (no model, no
# GPU): the import is deterministic and idempotent. Runs as your user; no root needed.
# Installing again removes a 30-minute timer an earlier version left.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
VAULT="${SECOND_BRAIN_DIR:-$(dirname "$REPO")/SecondBrain}/Characters"
NAME="characterforge-vault-import"
CHARS=""   # default: the repo's own characters/ (set only for testing against a scratch directory)
UNINSTALL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --vault) VAULT="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    --characters-dir) CHARS="$2"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done
DIR="$HOME/.config/systemd/user"
OLD_TIMER="$DIR/$NAME.timer"

if [ "$UNINSTALL" = 1 ]; then
  systemctl --user disable --now "$NAME.path" "$NAME.timer" "$NAME.service" 2>/dev/null || true
  rm -f "$DIR/$NAME.path" "$OLD_TIMER" "$DIR/$NAME.service"
  systemctl --user daemon-reload
  echo "removed $NAME"; exit 0
fi

[ -d "$VAULT" ] || { echo "vault directory not found: $VAULT" >&2; exit 1; }
[ -x "$REPO/.venv/bin/python" ] || { echo "run ./run.sh once first to create .venv" >&2; exit 1; }
mkdir -p "$DIR"
# The retired 30-minute timer: stop and remove one an earlier install left.
systemctl --user disable --now "$NAME.timer" 2>/dev/null || true
rm -f "$OLD_TIMER"
cat > "$DIR/$NAME.path" <<UNIT
[Unit]
Description=Watch the Second Brain Characters/ directory for CharacterForge

[Path]
PathChanged=$VAULT
Unit=$NAME.service

[Install]
WantedBy=default.target
UNIT
cat > "$DIR/$NAME.service" <<UNIT
[Unit]
Description=Import new Second Brain character notes into CharacterForge

[Service]
Type=oneshot
WorkingDirectory=$REPO
Environment=SECOND_BRAIN_DIR=$(dirname "$VAULT")
$( [ -n "$CHARS" ] && echo "Environment=CHARACTERFORGE_DIR=$CHARS" )
Environment=CHARACTERFORGE_VAULT=$VAULT
Environment=CHARACTERFORGE_PYTHON=$REPO/.venv/bin/python
Environment=CHARACTERFORGE_IMPORT_CLI=$REPO/server/import_cli.py
# Debounce: a brain-dump sort can write a few files in quick succession.
ExecStartPre=/usr/bin/sleep 5
ExecStart=/bin/bash $REPO/deploy/vault-import-run.sh

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now "$NAME.path"
systemctl --user enable "$NAME.service"   # one import at every login
echo "installed $NAME watching $VAULT (+ one import at login, no timer)"
echo "logs: journalctl --user -u $NAME.service"
