<p align="center"><img src="assets/logo.svg" width="88" height="88" alt=""></p>
<h1 align="center">ImmichGuard</h1>

**Keep duplicates from coming back when Immich rescans a read-only external library.**

[简体中文](README.zh-CN.md) · [Install](INSTALL.md) · [Restore a photo](OPERATIONS.md) · [First release](RELEASE.md) · [Changelog](CHANGELOG.md)

You keep one photo in Immich and move the other to the trash. A week later, the same pair shows up again. If Immich only has read access to the folder, the discarded file may still be there when the next scan runs.

ImmichGuard runs alongside Immich. You choose what to keep in **Utilities → Duplicates**. Guard moves the discarded file outside the scanned folder once it has verified the result. Immich keeps its read-only mount.

![Immich’s Duplicates page with Sunset-original.png marked Keep and Sunset-copy.png marked Trash](assets/duplicates.png)

*Immich 4.0.0 with two synthetic images. The controls above belong to Immich. Guard runs in the background.*

## Where does the other file go?

In this example, Immich sees `Photos/` as `/external`. You click **Trash 1**.

| File | After a successful resolution |
| --- | --- |
| `Photos/Sunset-original.png` | Stays in place. |
| `Photos/Trips/Sunset-copy.png` | Moves to `hold/`, a sibling of `Photos/` that Immich cannot scan. |
| Both images and supported XMP sidecars | Guard saves copies and a manifest on a separate rescue filesystem **before** submitting the resolution. |

Guard checks Immich’s response and the resulting records before moving anything. It records each group as a job. Keeping both rescue copies and the quarantined file costs disk space.

> **Picked the wrong one?** Leave the trash intact. Pause other writers and follow the [restore instructions](OPERATIONS.md) before the item expires. Restoring only the Immich entry cannot move the file back.

## How it fits into Immich

![Caddy sends duplicate resolutions through Guard. Guard backs up the pair, checks the result with Immich and moves the discarded file into hold. Immich reads only Photos.](assets/architecture.svg)

The diagram shows browsing and duplicate resolution. All clients should use the same entry point. Guard also checks selected deletion and trash requests for conflicts with unfinished jobs.

## Will it work with my library?

This release candidate targets a single trusted owner running Immich with Docker Compose on Linux AMD64. The standalone setup was tested with Immich 4.0.0 on Ubuntu 24.04. It requires no changes to Immich’s source or database schema.

- **Storage** — One local gallery under a dedicated parent. Guard needs write access to move files. The gallery and `hold/` must share a mount. Rescue copies go on a different filesystem. Keep independent backups of the media and database.
- **Access** — Route every client through the supplied Caddy gateway behind your HTTPS proxy. Requests that bypass it also bypass Guard. Some unsupported writes return 403.
- **Media** — JPEG, PNG, WebP, AVIF, HEIC and GIF. Sidecars use `photo.jpg.xmp`. MOV, MP4, M4V and Live Photos have [additional requirements](INSTALL.md), including a read-only database check for discarded video components.
- **Outside this release** — Network filesystems, multiple storage roots, shared hosting, internal uploads, edited or stacked assets, hidden paths and concurrent editors. Native mobile clients have not been verified.

Guard only handles explicit duplicate resolutions. It does not choose the better photo, intercept ordinary deletions, remember decisions made before installation, stop another tool from downloading a new copy, or pause automatic trash expiry.

## Try it without your photos

From the extracted source directory, run the following on a disposable Linux AMD64 host with Python 3.11+, Docker with Buildx and Compose supporting `!override`. The test uses synthetic files and a simulated Immich API. It needs no account, library mount or published port.

```sh
python3 -IB tests/layout.py
python3 -IB tests/config.py
python3 -IB tools/build.py
docker pull caddy:2.11.7-alpine
python3 -IB tests/direct.py "local/immich-guard:$(cat VERSION)"
```

## Check your first pair

1. Follow the [guided install](INSTALL.md) on a **copy** of an existing Immich stack. Preview the paths before applying them. Keep the original stack disconnected from the test.
2. Open **Utilities → Duplicates**, check both paths and resolve one disposable pair. Leave the trash intact.
3. From the test stack directory, use the `ig` shell function defined in the install guide. Find the job marked `done` and substitute its ID below.

   ```sh
   ig jobs
   ig verify JOB_UUID
   ```

4. Rescan the external library. The photo you kept should still open, and the discarded copy should stay out of the timeline. [Practice restoring it](OPERATIONS.md) before trying real photos. If a job says `review`, stop and inspect it before retrying.

---

Independent community project, unaffiliated with the Immich team. [MIT license](LICENSE) · [Contributing](CONTRIBUTING.md) · [Security and privacy](SECURITY.md)
