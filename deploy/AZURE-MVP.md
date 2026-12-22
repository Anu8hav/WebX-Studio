# Azure VM deployment and recovery

The initial deployment is running on site-studio-prod (4.240.106.106), release
`~/webx/releases/webx-demo-20261222-01/Webx-Studio`. PostgreSQL is initialized;
never repeat initialization or applied migrations. These fresh-install commands
are templates only, not instructions to reinitialize the existing VM.
Do not use the local `compose.yaml` for Azure: its PostgreSQL uses tmpfs.
Use the separate `compose.azure.yaml`, which requires explicit external persistent
volumes and exposes only the frontend on VM loopback. Internal services have no
published ports. Access the UI through SSH; no public ingress/DNS change is needed.

## Prepared source and commits

Run `backend/workspace-service/.venv/Scripts/python.exe deploy/prepare-deployment.py`
to prepare a current snapshot. It does not stage, commit or transfer anything.
`deploy/.artifacts/LATEST.json` names the archive/manifest and its SHA256.
The archive has exactly these sibling roots:

```text
Webx-Studio/
Temp_Push/AI_Web/
```

Git candidates and every archive entry are checked against known local private
credential values and the demo preview capability without printing them. Private
environments, runtime databases, checkpoints, demo credentials, preview capabilities,
Git metadata and dependency/build caches are excluded. The versioned QuickNotes
package.json is included despite the AI repository's historical ignore rule.
Exact proposed commit paths are in `docs/DEPLOYMENT_COMMIT_INVENTORY.md`.
Do not use `git add .` or commit until the inventories are authorized.

## PowerShell: review and read-only remote preflight (after authorization)

Use your existing SSH alias and known host key. Do not disable host-key checking.

```powershell
Set-Location D:\projects\Webx-Studio
$vm = 'YOUR_EXISTING_VM_SSH_ALIAS'
$artifactDir = Join-Path (Get-Location) 'deploy/.artifacts'
$prepared = Get-Content -LiteralPath (Join-Path $artifactDir 'LATEST.json') -Raw | ConvertFrom-Json
$archive = Join-Path $artifactDir $prepared.archive
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLower() -ne $prepared.sha256) { throw 'Archive hash mismatch' }
ssh $vm 'docker compose version; docker ps -a; docker volume ls'
```

Before transfer, identify any existing WebX project, PostgreSQL container and its
actual storage mount, AI state volume, Build state volume, and private environment
location. Inspect mount metadata only, never `docker inspect`'s full environment:

```sh
docker inspect --format '{{range .Mounts}}{{.Type}} {{.Name}} {{.Destination}}{{println}}{{end}}' EXISTING_POSTGRES_CONTAINER
```

**If existing PostgreSQL uses tmpfs, stop here.** Never recreate it to attach a
volume: that loses its data. A separately authorized backup/restore or migration
plan is required. Do not change existing credentials or initialize over a database.
If an existing deployment has a different project name/storage layout, stop and
adapt the prepared plan to its observed configuration before proceeding.

## PowerShell: private source transfer (after preflight approval)

The release ID below must be new; change it if already used. These commands create
an incoming directory only after authorization. No source archive contains secrets.

```powershell
$release = 'webx-demo-20261222-01'
ssh $vm "umask 077; mkdir -p ~/webx/incoming/$release"
scp $archive (Join-Path $artifactDir $prepared.manifest) "${vm}:webx/incoming/$release/"
ssh $vm "cd ~/webx/incoming/$release; printf '%s  %s\n' '$($prepared.sha256)' '$($prepared.archive)' | sha256sum -c -"
```

For a **confirmed fresh VM deployment only**, deliver exactly four secret files to
a private temporary directory. Never transfer `.env.mvp.demo-state`, local databases,
AI checkpoints or local Build state. For an existing deployment, skip secret transfer
and reuse its verified remote private configuration; never overwrite it with local env.

```powershell
ssh $vm "umask 077; mkdir -p ~/webx/incoming/$release/secrets"
scp .env.mvp.postgres .env.mvp.workspace .env.mvp.ai .env.mvp.build "${vm}:webx/incoming/$release/secrets/"
```

## VM: unpack into a new release (after authorization)

Use Bash. Set the actual archive filename printed by preparation. Existing release
directories are never overwritten. Files use owner-only permissions.

```sh
set -eu
umask 077
release=webx-demo-20261222-01
archive=SET_EXACT_PREPARED_ARCHIVE_FILENAME
target="$HOME/webx/releases/$release"
test ! -e "$target" || { echo 'Release already exists; choose a new ID'; exit 1; }
mkdir -p "$target"
tar --no-same-owner -xzf "$HOME/webx/incoming/$release/$archive" -C "$target"
test -f "$target/Webx-Studio/compose.azure.yaml"
test -f "$target/Temp_Push/AI_Web/app/demo_quicknotes/frontend/package.json"
chmod -R go-rwx "$target"
# Bind-mounted initialization source must be readable by the postgres container user.
# This changes only public source permissions, never shared secrets or volumes.
bash "$target/Webx-Studio/deploy/prepare-release-permissions.sh" "$target/Webx-Studio"
```

## VM: fresh storage only (never run against an existing WebX database)

Run only after the preflight confirms there is no existing WebX deployment/data to
adopt. The guards reject existing project containers, shared configuration or any
target volume. Existing unrelated VM data is not touched.

```sh
shared="$HOME/webx/shared"
for project in webx-azure webx-mvp; do
  test -z "$(docker ps -aq --filter label=com.docker.compose.project="$project")" || { echo 'Existing WebX containers; use upgrade path'; exit 1; }
done
test ! -e "$shared" || { echo 'Existing shared configuration; inspect before adoption'; exit 1; }
for volume in webx-azure-postgres-data webx-azure-ai-state webx-azure-build-state; do
  if docker volume inspect "$volume" >/dev/null 2>&1; then echo 'Existing volume; inspect before adoption'; exit 1; fi
done
mkdir -m 700 "$shared"
for service in postgres workspace ai build; do
  install -m 600 "$HOME/webx/incoming/$release/secrets/.env.mvp.$service" "$shared/.env.mvp.$service"
done
printf '%s\n' 'AZURE_POSTGRES_VOLUME=webx-azure-postgres-data' 'AZURE_AI_VOLUME=webx-azure-ai-state' 'AZURE_BUILD_VOLUME=webx-azure-build-state' > "$shared/.env.azure"
chmod 600 "$shared/.env.azure"
for volume in webx-azure-postgres-data webx-azure-ai-state webx-azure-build-state; do docker volume create "$volume" >/dev/null; done
```

This creates new persistent volumes only. Database initialization/migrations run
only on the new empty PostgreSQL volume. Existing databases are never migrated by
this preparation. Remove the temporary secret copies once installed, using only
the four exact authorized paths; retain the protected shared configuration.

## VM: link private configuration and start a fresh deployment

For an existing compatible deployment, reuse its already-verified `$shared`
configuration and volume names, then follow the upgrade section instead of startup.
Check privately that active provider settings remain unchanged and Build has
`DAYTONA_PREVIEW_DOMAIN=daytonaproxy01.net` for the account verified locally.
Never print environment values or run `docker compose config` without `--quiet`.

```sh
cd "$target/Webx-Studio"
shared="$HOME/webx/shared"
for name in .env.mvp.postgres .env.mvp.workspace .env.mvp.ai .env.mvp.build .env.azure; do
  test -f "$shared/$name"
  ln -s "$shared/$name" "$name"
done
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure config --quiet
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure build workspace ai build frontend
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure up -d
```

## VM: upgrade an existing compatible persistent deployment

Require the original `webx-azure` PostgreSQL container to be running and mounted to
the exact PostgreSQL volume selected in the existing shared `.env.azure` file.
Confirm AI/Build use their original volumes. Do not create volumes, copy local env,
recreate PostgreSQL, or apply migrations. New source needs schema through 0011.

```sh
test "$(docker inspect --format '{{.State.Running}}' webx-azure-postgres-1)" = true
docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Type}} {{.Name}}{{end}}{{end}}' webx-azure-postgres-1
# Verify the printed persistent volume matches the existing shared .env.azure selection.
active=$(docker exec webx-azure-postgres-1 psql -U postgres -d webx_mvp -Atqc "SELECT count(*) FROM orchestration.agent_runs WHERE status IN ('pending','running','awaiting_user_approval')")
test "$active" = 0 || { echo 'Active runs; defer upgrade'; exit 1; }
test "$(docker exec webx-azure-postgres-1 psql -U postgres -d webx_mvp -Atqc "SELECT to_regclass('orchestration.integration_commands') IS NOT NULL")" = t
docker exec webx-azure-ai-1 python -c "import sqlite3; c=sqlite3.connect('file:/state/orchestrator.sqlite3?mode=ro',uri=True); n=c.execute(\"select count(*) from runs where status not in ('approved','rejected','failed','cancelled')\").fetchone()[0]; assert n==0, 'Active AI runs; defer upgrade'"
docker exec webx-azure-build-1 python -c "import sqlite3; c=sqlite3.connect('file:/state/build-operations.sqlite3?mode=ro',uri=True); n=c.execute(\"select count(*) from operations where status in ('queued','starting') or (kind='build' and status='running')\").fetchone()[0]; assert n==0, 'Active Build work; defer upgrade'"
# Run in the new release with the same shared env links and verified volume names.
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure config --quiet
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure build workspace ai build frontend
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure up -d --no-deps workspace ai build frontend
```

## Health and access (no inference, no test suite)

```sh
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure ps
docker compose --env-file .env.azure -f compose.azure.yaml -p webx-azure exec -T workspace python -c "import httpx; urls=['http://workspace:8000/ready','http://ai:8001/health','http://build:8002/health','http://frontend:3000/']; results=[httpx.get(u,timeout=15).status_code for u in urls]; print(results); assert results==[200,200,200,200]"
```

From PowerShell: `ssh -N -L 13001:127.0.0.1:13000 azureuser@4.240.106.106`, then open
http://localhost:13001 and select explicitly labelled Demo Mode. Port 13000 remains
the local laptop application. Do not initiate
generation as part of deployment health checks. No rollback of database state is
implied; retain previous release/source and shared volumes if startup needs recovery.
Never use `docker compose down`, `down -v`, volume removal or prune for deployment.

Local PostgreSQL must remain untouched in its running tmpfs container.
For repeatable cloud readiness run `bash deploy/cloud-health.sh "$PWD"` on the VM.
It checks internal HTTP and frontend proxy readiness and prints only mount/role
metadata. A healthy PostgreSQL process alone does not prove schema readiness.

## Initialization permission failure

Recursive `chmod -R go-rwx` made the bind-mounted script and migrations unreadable
to the PostgreSQL container user. Run the source-only permission helper after
extraction. Script and SQL files must be 0644; migration directories 0755. Shared
environment files remain 0600 inside a 0700 directory. For an already initialized
database, fixing source permissions does **not** authorize replaying initialization.
The existing VM was recovered previously; never run `init-db.sh` manually again.
