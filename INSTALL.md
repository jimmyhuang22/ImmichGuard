# Install on a copy

Use an initialized Immich copy with an existing administrator. Initial administrator registration is outside this gateway. The first-login wizard is supported for existing accounts. Run `ig check` before switching. It starts a disposable gateway validation container with the actual service identity and configuration mount. If Caddy reports permission denied, grant its service user read access to the Caddyfile only. Keep credential files private. Use the Caddyfile from the same release as Guard.

This overlay is for a new Guard installation alongside an existing **test copy** of Immich. Never point a test instance at live originals, a live database or a live backup destination. Build the local image with the commands in [README](README.md). The host needs Linux AMD64, a local POSIX filesystem with atomic no-replace rename and ACLs, and a Compose CLI supporting `!override`.

## Check the image version

Run `python3 -IB tests/config.py` in the extracted directory before building. The image in `deploy/standalone.env.example` must match `VERSION`. Setup copies that value into the stack’s `guard.env`. Replacing the source directory alone will not update an existing installation. Keep your current image, configuration and verified backups until you have tested recovery on a copy. Never repeat first-install initialization on an existing ledger.

## Guided install

After the [build and smoke test](README.md), place the extracted project at `/opt/immichguard` or adjust the helper path below. Then use the helper for an **already running test copy** with a single standard Compose file, a sibling .env, an immich-server service and a local Docker daemon. Keep the same Compose project name and working directory. Review the code and trust the entire local stack before running as administrator. Do not use a remote Docker context or elevated access to untrusted projects.

Read the storage and credential requirements below first. Choose an existing read-only import path inside Immich. The existing host gallery must be the only entry in its dedicated parent. Do not point the parent at an entire home directory. Pre-mount a separate rescue filesystem. The assistant creates new paths only and leaves media permissions alone. UID 65432 needs access to originals and their containing directories. Use the correct Immich reader UID. The example assumes root and a host reverse proxy on the existing loopback port.

```sh
ig() { sudo python3 -IB /opt/immichguard/tools/guardctl.py "$@"; }
ig setup --prefix /external --reader-uid 0 --rescue /mnt/backup/guard-rescue
# Review the proposed paths. Continue only after checking your backup.
ig setup --prefix /external --reader-uid 0 --rescue /mnt/backup/guard-rescue --apply
ig check
# Disconnect clients and stop other writers before switching.
ig start --first-install
ig status
curl --fail http://127.0.0.1:2283/api/server/ping
```

Setup prompts privately for the recovery key. It creates the sibling hold directory, /srv/immichguard/{state,keys}, the new rescue directory and guard.env. Use --data for a different unused data path. For automation, --key-file accepts a private key file outside the source tree. No service is started by setup. Check runs container storage checks and asks Immich to verify the key permissions before the switch. Keep the existing test server running for this step.

The first start can take several minutes. If check rejects the key, replace only the recovery file with the two read permissions below, retaining its owner and mode. Do not run setup again. After successful initialization, use `ig start` without the first-install flag. Do not initialize twice. The helper uses local images only and waits for the server and Guard. Check the actual gateway URL separately. If startup fails after initialization, keep writes paused, inspect service logs and retry without initialization. See [operations](OPERATIONS.md) before resolving anything. Running only the base Compose file removes the gateway protection.

The following sections document the equivalent manual approach. Choose **one** installation method.

## 1. Map the storage

Example paths below assume a dedicated parent with no other private directories. Keep Immich's existing container path. Changing that path can create a second set of assets.

| Host example | Guard sees | Immich sees |
|---|---|---|
| `/srv/media/Photos` | `/store/Photos` | `/external` read-only |
| `/srv/media/hold` | `/store/hold` | Never mounted |
| `/srv/guard/state` | `/state` | Never mounted |
| `/mnt/backup/guard-rescue` | `/rescue` | Never mounted |
| `/srv/guard/keys` | `/keys` read-only | Never mounted |

Mount the **parent once** into Guard. Separate binds for Photos and hold prevent atomic moves, even on the same disk. No nested mounts, hard links, symlinks, hidden components or concurrent filesystem writers. Keep all other Immich imports, uploads and backups outside this parent. Use an independent rescue disk with room for **both sides** of every resolution. Confirm the disk is mounted before every start. A device check cannot prove physical independence.

For fresh dedicated directories only, after verifying the mount points, a host administrator can run the following. The example uses an unmapped Docker UID. Adapt permissions for your runtime. Do not recursively change ownership of existing media.

```sh
findmnt -T /srv/media/Photos
findmnt -T /mnt/backup
sudo install -d -m 0700 -o 65432 -g 65432 /srv/media/hold /srv/guard/state /srv/guard/keys /mnt/backup/guard-rescue
```

Give UID 65432 read access to source files and read/write/traverse access to the gallery and containing directories. Immich must be able to traverse those directories and read the originals. Keep state, hold and rescue private, writable only by Guard. Back up the database, media and all three directories independently.

## 2. Prepare credentials

Use an owner API key with exactly `asset.read` and `album.read` for `/srv/guard/keys/recovery`. Put the numeric Immich reader UID in `/srv/guard/keys/reader.uid`, for example `0` only if the server reads as real root. Both are single-line files owned by the Guard UID with mode 0600. Use a secret manager or a private editor. Never commit keys or pass them on the command line. Ensure UID mappings and ACLs work after restoring an example file.

Still images with no paired video require no database credentials. To discard videos, provision a dedicated non-admin PostgreSQL login without inherited broad grants. In the target **test** database run `psql -v reader=guard_links -f deploy/links.sql` using an appropriate administrator connection. Check that the transaction committed and independently verify role membership and effective access. The runtime query reads only `public.asset."livePhotoVideoId"`. Provide `links.pgpass` in the key directory, same owner and mode 0600, using the PostgreSQL password-file format for the configured host, port, database and role. Ensure the database is reachable inside the stack. No PIN is needed.

## 3. Verify the overlay

Place this source tree at `/opt/immichguard` or adjust the path. Use the existing stack directory and project name. The overlay assumes a service named `immich-server` and internal port 2283. Other service names or custom networks require manual review. Use a dedicated HTTPS proxy on the host and keep clients disconnected until verification finishes.

```sh
G=/opt/immichguard
cp -n "$G/deploy/standalone.env.example" guard.env
chmod 600 guard.env
# Edit guard.env and check all paths before continuing.
dc() {
  docker compose --env-file .env --env-file guard.env -f compose.yml -f "$G/deploy/standalone.yaml" "$@"
}
dc config --quiet
dc config --format json | python3 -IB "$G/tools/check_compose.py"
```

The checker consumes rendered settings on stdin. Never save or post rendered configuration. Inspect other containers, proxy labels and external routes separately. The intended host endpoint is `127.0.0.1:2283` forwarding to the gateway on 8742. Only Immich and its trusted helpers should share the network namespace. Do not publish 8741 or expose the internal API. Ensure Caddy can read its configuration. The gateway allows selected API writes. Unsupported operations can return 403, including some administration, authentication and mobile workflows.

## 4. Start and verify

Use the **copy**, with existing database and cache available. Do not run the base stack alone after switching. Keep the overlay on every subsequent Compose invocation.

```sh
dc up -d --wait --wait-timeout 180 immich-server
dc run --rm --no-deps guard doctor
dc run --rm --no-deps guard check-key
dc run --rm --no-deps guard init
dc up -d guard guard-edge
dc ps
dc exec -T guard python guard.py status
curl --fail http://127.0.0.1:2283/api/server/ping
```

`doctor` checks local layout and key format only. `init` is a one-time operation with empty state, rescue and hold directories. Never repeat it for upgrades. Verify all clients use the gateway. First resolve a small disposable group, check the [job and rescue copies](OPERATIONS.md), rescan, and restore before using real data. Recreate both helpers whenever the server network namespace changes. If the check fails, keep clients disconnected and follow the rollback procedure.
