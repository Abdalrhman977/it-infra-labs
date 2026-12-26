#!/bin/bash
# Daily backup: dated .tar.gz, keeps the newest 7, writes a log.
set -euo pipefail
umask 077

DEST=/var/backups/lab
LOG=/var/log/lab-backup.log
KEEP=7
SOURCES=(srv/sales etc/nginx var/www/html)

FILE="$DEST/backup-$(date +%F_%H%M%S).tar.gz"
log() { echo "$(date '+%F %T') $*" >> "$LOG"; }
trap 'log "FAILED: backup not created"; rm -f "$FILE.tmp"' ERR

mkdir -p "$DEST"
tar -czf "$FILE.tmp" -C / "${SOURCES[@]}"
tar -tzf "$FILE.tmp" > /dev/null
mv "$FILE.tmp" "$FILE"

ls -1r "$DEST"/backup-*.tar.gz | tail -n +$((KEEP + 1)) | xargs -r rm --
log "OK: $(basename "$FILE") ($(du -h "$FILE" | cut -f1))"
