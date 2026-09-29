#!/usr/bin/env bash
# Install (or --uninstall) a systemd USER path unit that runs the CharacterForge import
# whenever a file in the Second Brain's Characters/ directory is created or written, plus a
# 30-minute safety-net timer.
#
#   ./deploy/install-vault-trigger.sh [--vault DIR] [--characters-dir DIR] [--name NAME]   install + enable
#   ./deploy/install-vault-trigger.sh --uninstall [--name NAME]       remove
#
# Event-driven and independent of Agent Manager and of the CharacterForge app (no model, no
# GPU): the import is deterministic and idempotent. Runs as your user; no root needed.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
VAULT="${SECOND_BRAIN_DIR:-<repos>/SecondBrain}/Characters"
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

if [ "$UNINSTALL" = 1 ]; then
  systemctl --user disable --now "$NAME.path" "$NAME.timer" 2>/dev/null || true
  rm -f "$DIR/$NAME.path" "$DIR/$NAME.timer" "$DIR/$NAME.service"
  systemctl --user daemon-reload
  echo "removed $NAME"; exit 0
fi

[ -d "$VAULT" ] || { echo "vault directory not found: $VAULT" >&2; exit 1; }
[ -x "$REPO/.venv/bin/python" ] || { echo "run ./run.sh once first to create .venv" >&2; exit 1; }
mkdir -p "$DIR"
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
# Debounce: a brain-dump sort can write a few files in quick succession.
ExecStartPre=/usr/bin/sleep 5
ExecStart=$REPO/.venv/bin/python $REPO/server/import_cli.py --sources secondbrain
UNIT
# Safety net: systemd does not re-fire a service that is already running, so a note written
# WHILE an import is mid-run could otherwise wait for the next change. The import is
# idempotent and cheap, so also run it on boot and every 30 minutes.
cat > "$DIR/$NAME.timer" <<UNIT
[Unit]
Description=Periodic CharacterForge vault import (catches events missed mid-run)

[Timer]
OnBootSec=2min
OnUnitActiveSec=30min
Unit=$NAME.service

[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now "$NAME.path" "$NAME.timer"
echo "installed $NAME watching $VAULT (+ 30-minute safety-net timer)"
echo "logs: journalctl --user -u $NAME.service"
