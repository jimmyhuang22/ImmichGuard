# Verification, recovery and rollback

## When the browser reports an error

* **403 during setup**. Verify the active gateway uses the matching Caddyfile. A new Guard image alone does not update the mounted file. Recreate the gateway after replacing the file. Confirm the current user has the required permissions. The trusted administrator can save server settings through this gateway. Unsupported writes still return 403.
* **Error after submitting a resolution**. Check `ig jobs` and the trash before trying again. One bulk request can produce multiple jobs.
* **409 when restoring a quarantined item**. Keep the item in the trash. Use the verified operator restore below before expiry. Restoring only the catalog entry would leave the file missing. Ordinary unrelated items can still be restored individually.

Use the `dc` function defined in [INSTALL.md](INSTALL.md). Keep a second, independent backup of the Immich database and media. Protect the Guard ledger, rescue manifests and quarantine as carefully as the originals. They can contain locations, names, faces, private captions, file paths and copies of deleted photos.

## Guided operation

From the stack directory with the [ig function](INSTALL.md), use `ig jobs`, then `ig verify JOB_UUID` on a completed job. The helper accepts the job ID from the jobs list. It never guesses which job to undo. To restore before expiry, freeze competing writes and create a temporary operator key in Immich account settings. The gateway forwards key creation and revocation to Immich for normal authorization. Use a trusted owner who can request library scans as an administrator.

For Immich 4.0.0 select exactly **asset.read, album.read, asset.delete, asset.update, albumAsset.delete, library.update**. The trash restore endpoint uses asset.delete. Treat this as a powerful key. Do not use the ordinary recovery key. Run `ig restore JOB_UUID` and enter the key at the hidden prompt. A private --key-file is also supported. The helper passes it via stdin without creating an operator file. Revoke it in Immich immediately on success or failure.

After restoration verify the job, media hashes, reader access, albums and subsequent rescan. A job in review needs manual reconciliation. The remaining examples use the manual dc function defined in the installation guide.

## After a resolution

```sh
dc exec -T guard python guard.py status
dc exec -T guard python guard.py jobs
# Replace JOB_UUID with the corresponding job identifier.
dc exec -T guard python guard.py verify-job JOB_UUID
```

`jobs` shows the last 50 jobs with UTC timestamps and discard counts. Each submitted group gets its own job. A successful Immich response alone does not prove isolation. For a completed job, `verify-job` compares the rescue manifest with the ledger, hashes every rescue object and held file, checks locks and confirms the discarded paths remain absent. It reads files and holds the writer lock. Run it outside busy periods. It does not validate the current Immich records or an independent backup.

| Status | Action |
|---|---|
| `done` | Verify the job. Rescan the affected library and check that keepers remain online and discarded assets stay out of the timeline. |
| `backup`, `sent`, `confirmed`, `moving`, `restoring` | Wait for completion. If stuck, pause other writers. Avoid resubmitting an uncertain operation. |
| `cancel` or `rejected` | Inspect the original group and backup state. A cancellation may leave partial rescue files. |
| `review` | Preserve trash, ledger, quarantine, rescue and database. Compare the manifest with the actual paths and Immich state. Do not edit SQLite or assume the resolution failed. |
| `restored` | Check both files, metadata, memberships and the next scan. A later duplicate detection pass may group them again. |

**Trash expiry is independent.** Guard can reject a manual empty request via the gateway while jobs are pending. Immich background deletion is outside its control. Review your retention window before testing. Never use ordinary restore for an isolated item. The hold and rescue stores have no automatic purge. Monitor free space and treat physical erasure as a separate operation.

## Undo while the assets still exist in trash

Stop competing writers and keep Guard, the gateway and Immich running. Confirm the records still match their post-merge state and `verify-job` passes. Provision a short-lived operator API key for the same owner, limited to reading assets and albums, restoring from trash, updating favorites and album memberships and triggering required library scans. Confirm it works on your copy first.

Read the key from a protected file **outside the project**. The following shell command uses stdin and removes the temporary container file on normal exit or an error. Replace the file location and UUID first.

```sh
dc exec -T guard sh -ec '
  umask 077
  set -C
  test ! -e /tmp/operator
  trap "rm -f /tmp/operator" EXIT
  cat > /tmp/operator
  python guard.py restore "$1"
' restore JOB_UUID < /secure/one-time-operator-key
dc exec -T guard python guard.py jobs
```

Revoke the temporary key immediately, including after interruptions. Check the container tmpfs for a leftover operator file. For the direct layout Guard verifies rescue and held files, refuses occupied paths and moves the original held files back without replacing their permissions or ACLs. It keeps the rescue copies, requests trash recovery, reverses transferred favorite and album changes and requests a scan for offline records. It does not recreate an old duplicate group or undo out-of-band changes to held permissions. If a check fails, stop and inspect before retrying. A partial restore may need manual reconciliation. After expiry, preserve the files in hold and rescue and restore a consistent database and media backup in isolation.

## Before upgrading or removing the gateway

1. Freeze new writes, check jobs and defer upgrades while anything is pending. Record exact image IDs, settings, mounts and permissions. Stop Guard and snapshot state, hold, rescue, gallery and Immich database together. Test the backup.
2. Try the new image on a copy. Keep the existing layout and ledger together. The direct layout uses ledger version 2. Earlier site-based ledgers use version 1. They cannot be swapped. Do not rename a storage root or redirect a ledger to another library.
3. For an unchanged layout, update the pinned image, recreate Guard and verify status, client connectivity, a test resolution and restore. Recreate the gateway too if its image, network or configuration changed.
4. On failure, keep writes paused. If no new operations occurred and the schema is compatible, restore the previous configuration and image. Otherwise reconcile changes first. Never overwrite live data with a stale snapshot. To remove Guard, restore any desired jobs before disconnecting it, retain all backups, and restore the original trusted access route only after reviewing read and write access.
