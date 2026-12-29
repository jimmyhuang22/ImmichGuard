# ImmichGuard v1.3.0-rc.7 · What changed since rc.4

[简体中文](RELEASE.zh-CN.md) · [Installation](INSTALL.md) · [Recovery](OPERATIONS.md)

Setup now uses the image you just built. Before installing, run `python3 -IB tests/config.py` from the extracted directory. For an existing installation, review the image in `guard.env` and keep the previous image for rollback. Never run first-install initialization again.

If you use the optional ingest interface, Guard can preserve a supplied source modification time across retries. Missing or conflicting dates are recorded for review. This does not change EXIF or repair older imports. Standalone users can leave ingest off.

Choose the keeper in Immich’s **Utilities → Duplicates** as usual. Guard saves both files and supported XMP sidecars to a separate filesystem, submits your choice to Immich, then checks the result. Only then does it move the discarded file to a folder outside the scan path.

**Try this on a copy.** Immich retains read-only access. Guard needs write access to move files. Keep independent backups of the database and media. Quarantine and rescue copies use additional space.

## Who can try it

The standalone setup is for one trusted owner, one local external gallery and a separate rescue filesystem. It uses Docker Compose on Linux AMD64. The reference setup used Ubuntu 24.04 and Immich 4.0.0. This is an independent project. No Immich source or schema changes are required.

Guard checks each original against Immich once. Later checks of the files and rescue copies still read the full contents and verify SHA-256. Skipping the unused SHA-1 calculation saves CPU time on large files. The default limit remains one CPU and 256 MiB. No ledger migration is required.

## A first test

1. Run the [self-test](README.md) with synthetic files, then follow the [installation guide](INSTALL.md) on a disposable copy. Route every client through the gateway.
2. Resolve one pair. Leave the trash intact. Run `ig jobs`, then `ig verify JOB_UUID` with the ID of the completed job.
3. Rescan the library. Check that the keeper opens and the other file stays out of the timeline. [Restore the pair](OPERATIONS.md) before trash expiry and check both files again.

## Limits and feedback

Ordinary deletions do not trigger quarantine. Guard cannot pause automatic trash expiry, intercept requests sent around the gateway or prevent another program from creating a new copy. Some client writes are restricted. Native mobile apps, network filesystems and multi-user deployments are outside the tested scope.

If a job shows `review`, pause other writers and preserve the trash and recovery files. Please report the two software versions, the job phase and what happened after the scan. Use fictional filenames. Keep credentials, photos and unredacted logs private.
