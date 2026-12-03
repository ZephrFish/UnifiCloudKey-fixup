#!/bin/sh
# Gitea backup: database, repos and config. Keeps the last 7.
set -eu
BACKUP_DIR="${BACKUP_DIR:-/volume/backups/gitea}"
DATA="${GITEA_DATA:-/volume/gitea/data}"
DEST="$BACKUP_DIR/$(date +%Y%m%d-%H%M)"
WORK="$BACKUP_DIR/.inprogress"   # renamed when complete so a half-done backup is never kept

rm -rf "$WORK" && mkdir -p "$WORK"
sqlite3 "$DATA/gitea/gitea.db" ".backup '$WORK/gitea.db'"   # safe while Gitea is running
[ "$(sqlite3 "$WORK/gitea.db" 'PRAGMA integrity_check;')" = ok ] || { echo "DB copy failed integrity check" >&2; exit 1; }
tar czf "$WORK/repositories.tar.gz" -C "$DATA/git" repositories
cp "$DATA/gitea/conf/app.ini" "$WORK/"
mv "$WORK" "$DEST"

ls -dt "$BACKUP_DIR"/2* | tail -n +8 | xargs -r rm -rf
