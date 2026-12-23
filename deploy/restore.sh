#!/bin/sh
# Replace the database (and optionally uploaded files) with a backup:
#   ./deploy/restore.sh backups/db-20261223-020000.dump [backups/media-20261223-020000.tar.gz]
set -eu
dump=${1:?Usage: restore.sh DB_DUMP [MEDIA_TAR]}
media=${2:-}
[ -f "$dump" ] || { echo "No such file: $dump" >&2; exit 1; }
[ -z "$media" ] || [ -f "$media" ] || { echo "No such file: $media" >&2; exit 1; }

printf 'This REPLACES all current data with %s. Type "restore" to continue: ' "$dump"
read -r answer
[ "$answer" = "restore" ] || { echo "Cancelled"; exit 1; }

docker compose stop web api worker beat bot
docker compose exec -T db sh -c \
    'dropdb --force -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c \
    'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$dump"
if [ -n "$media" ]; then
    docker compose run --rm -T --no-deps --user root --entrypoint sh api -c \
        'find /data/media -mindepth 1 -delete && tar -C /data/media -xzf - && chown -R app /data/media' < "$media"
fi
docker compose up -d
