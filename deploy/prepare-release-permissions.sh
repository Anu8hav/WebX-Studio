#!/usr/bin/env bash
# Fix only public initialization source. Never touch secrets or database volumes.
set -euo pipefail
root=$(realpath "${1:?Pass the extracted Webx-Studio release directory}")
test -f "$root/compose.azure.yaml"
test -f "$root/deploy/init-db.sh"
test -d "$root/backend/db/migrations"
test ! -L "$root/deploy/init-db.sh"
test ! -L "$root/backend/db/migrations"
test -z "$(find "$root/backend/db/migrations" -type l -print -quit)"
chmod 644 "$root/deploy/init-db.sh"
find "$root/backend/db/migrations" -type d -exec chmod 755 {} +
find "$root/backend/db/migrations" -type f -name '*.sql' -exec chmod 644 {} +
echo 'Initialization source permissions prepared; database untouched.'
