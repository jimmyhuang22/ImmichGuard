# Changes

## 1.3.0-rc.7

The standalone installer now selects the image built from this source archive. The export check rejects mismatched image tags. This preview includes the two local candidates below. [Release notes](RELEASE.md)

## 1.3.0-rc.6

Optional ingest can carry the source modification time through staging and retries. Guard records missing timestamps and disagreements with the indexed date. It does not rewrite EXIF or retime existing files.

## 1.3.0-rc.5

Guard now skips redundant SHA-1 work when verifying rescue copies, XMP and quarantined files. It still checks each original against Immich and reads back each copy for SHA-256 verification. No ledger migration is needed.

## 1.3.0-rc.4

English and Chinese guides now walk through one duplicate pair using a screenshot from a synthetic library. The first public preview includes an architecture diagram, a project icon and issue forms for bug reports and feature requests. No changes to runtime behavior.

## 1.3.0-rc.3

The gateway now forwards the Immich 4.0.0 administrator and user onboarding steps, preferences, storage template preview and settings save. Additional routes support searches, downloads, resumable uploads, tags and stacks. Immich still checks permissions. The installer checks the Caddy configuration as the gateway user before initialization.

Tested on isolated AMD64 with a fresh database for onboarding and a separate external gallery for single and bulk duplicate resolution, rescan and recovery. Browser checks used Chromium touch emulation. Native mobile apps and long-term operation remain unverified.

## 1.3.0-rc.2

Guided setup, credential checks and restore via stdin. Linux bind detection now uses mountinfo, including same-device state mounts. Direct restore moves verified held files back with their permissions intact. The gateway forwards API key creation and revocation for normal Immich authorization.


The Ubuntu 24.04 rehearsal used five AMD64 service images, Immich 4.0.0 and a synthetic two-asset group. It checked rejection of a read-only restore key, rescan, recovery and file identity, ACLs and timestamps. The rescue filesystem was temporary. This did not test physical disk failure.

## 1.3.0-rc.1

First standalone source preview for one external gallery. Includes a Compose overlay, local configuration checks, a Caddy gateway, verified rescue and quarantine, recent job listing and pre-expiry restore. The new direct layout accepts loose files and nested albums. It rejects site-based ledgers, conflicting metadata and nested storage mounts. Independent backup and manual recovery planning remain necessary.

The reference integration used Immich 4.0.0, a real Caddy gateway and two synthetic PNGs assigned to a duplicate group in a disposable database. The test covered import, resolution, rescan and undo. It did not exercise automatic duplicate detection, mobile clients or long-term use.
