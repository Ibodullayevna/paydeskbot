#!/bin/sh
# Daily database dump and copy of uploaded files. "once" as the first argument makes one backup and exits.
set -eu
umask 077

backup() {
    stamp=$(date -u +%Y%m%d-%H%M%S)
    # Written under a temporary name first, so an interrupted dump is never mistaken for a good one.
    pg_dump --format=custom --file="/backups/.db-$stamp.tmp"
    pg_restore --list "/backups/.db-$stamp.tmp" > /dev/null
    mv "/backups/.db-$stamp.tmp" "/backups/db-$stamp.dump"
    tar -C /media -czf "/backups/.media-$stamp.tmp" .
    mv "/backups/.media-$stamp.tmp" "/backups/media-$stamp.tar.gz"
    find /backups -type f \( -name 'db-*.dump' -o -name 'media-*.tar.gz' -o -name '.*.tmp' \) \
        -mtime "+$KEEP_DAYS" -delete
    echo "Backup $stamp finished"
}

if [ "${1:-}" = "once" ]; then
    backup
    exit
fi
while true; do
    backup || echo "Backup FAILED" >&2
    sleep 86400
done
