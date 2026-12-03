#!/bin/bash
# Copies the Gitea backups to a NAS over SSH. Settings: /etc/default/offsite-backup
set -euo pipefail
. /etc/default/offsite-backup
SRC="${BACKUP_DIR:-/volume/backups/gitea}"
KEY="${NAS_KEY:-/root/.ssh/nas-backup_ed25519}"

# --delete mirrors the source, so never sync from an empty (unmounted) drive.
ls -d "$SRC"/2* >/dev/null 2>&1 || { echo "no backups in $SRC, not syncing" >&2; exit 1; }

rsync -a --delete --exclude='.inprogress' \
  -e "ssh -i $KEY -o BatchMode=yes -o UserKnownHostsFile=/root/.ssh/known_hosts_nas" \
  "$SRC/" "$NAS:$NAS_DEST/gitea/"
