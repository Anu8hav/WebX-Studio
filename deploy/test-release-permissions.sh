#!/usr/bin/env bash
set -euo pipefail
helper=$(realpath "$(dirname "$0")/prepare-release-permissions.sh")
testroot=$(mktemp -d)
trap 'rm -rf -- "$testroot"' EXIT
mkdir -p "$testroot/deploy" "$testroot/backend/db/migrations/nested"
touch "$testroot/compose.azure.yaml" "$testroot/deploy/init-db.sh" "$testroot/.env.private"
touch "$testroot/backend/db/migrations/nested/0001.sql"
chmod -R go-rwx "$testroot"
bash "$helper" "$testroot"
test "$(stat -c %a "$testroot/deploy/init-db.sh")" = 644
test "$(stat -c %a "$testroot/backend/db/migrations/nested")" = 755
test "$(stat -c %a "$testroot/backend/db/migrations/nested/0001.sql")" = 644
test "$(stat -c %a "$testroot/.env.private")" = 600
ln -s "$testroot/.env.private" "$testroot/backend/db/migrations/leak.sql"
if bash "$helper" "$testroot"; then echo 'Unsafe symlink accepted'; exit 1; fi
echo 'PASS: readable init source, traversable migrations, private secrets, symlink rejection'
