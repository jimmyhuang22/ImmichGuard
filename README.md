<p align="center"><img src="assets/logo.svg" width="72" height="72" alt=""></p>
<h1 align="center">ImmichGuard</h1>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> · <a href="https://github.com/jimmyhuang22/ImmichGuard/releases/tag/v1.3.0-rc.4">Download</a> · <a href="INSTALL.md">Install</a> · <a href="OPERATIONS.md">Restore</a>
</p>

**ImmichGuard keeps discarded duplicates from coming back when Immich rescans a read-only external library.**

On a read-only mount, Immich can’t delete the file on disk. Even after you empty the trash, the copy is still in the folder Immich scans. The next scan can import it again.

With ImmichGuard, you pick the photo to keep in Immich’s **Duplicates** view as usual. Once Guard confirms the merge, it moves the other file outside the scan path. **Immich keeps read-only access and runs unmodified.**

![Immich’s Duplicates view with the original sunset marked Keep and the copy in Trips marked Trash](assets/duplicates.png)

## What happens when I click “Trash 1”?

Guard saves both images and their supported XMP sidecars to a separate rescue disk, then submits your choice to Immich. Once Guard verifies the result, the original on the left stays put. The copy on the right and its sidecar move to `hold/`, outside the library.

**This uses more disk space.** You still have both images, plus the rescue copies. If you picked the wrong one, leave the trash intact and [restore the pair](OPERATIONS.md) before it expires.

## How much memory and CPU does Guard use?

The gateway sends browsing requests straight to Immich. During a merge, Guard copies files, checks the result and moves discarded copies. Here’s what we measured with 70,000 small synthetic photos under AMD64 emulation.

| Workload | Avg CPU | RAM median / peak |
| --- | ---: | ---: |
| Idle | 0.58% | 30.2 / 51.4 |
| Browsing | 0.53% | 34.7 / 53.0 |
| 500 pairs | 11.45% | 32.5 / 48.7 |

**Guard v1.3.0-rc.4 container only.** CPU is a percentage of one core. RAM is the working set in MiB. The [default limits](deploy/standalone.yaml) are one CPU and 256 MiB.

<details>
<summary>How we measured</summary>

We ran Linux AMD64 images under OrbStack translation on Apple Silicon with Immich 4.0.0 and Caddy. After a 10-pair warm-up, we measured three consecutive workloads.

- Idle for two minutes. Both brief CPU spikes coincided with the once-a-minute container health check.
- Browsing for two minutes with one list, one photo detail and one thumbnail request per second, 360 requests in total.
- Merging 50 consecutive batches of 10 pairs in 57.0 seconds. All 500 pairs completed. We verified the kept files, quarantined files and rescue copies.

The library used synthetic JPEGs of about 3.6 KiB on tmpfs, with an XMP sidecar for each photo in a pair. We preloaded the index and duplicate groups, so the run excludes scanning and duplicate detection. We calculated the working set as <code>memory.current</code> minus <code>inactive_file</code>. We sampled roughly every 250 ms and report the highest observed working set. Expect different results with larger files, physical disks or native AMD64 hardware.

</details>

## Before you install

- Immich reads `Photos/` only. Guard needs write access to move files into `hold/` on the same mount.
- Route every client through the included gateway. Some writes are restricted. Ordinary deletions do not trigger quarantine.
- Keep independent backups of the media and database. Guard cannot pause trash expiry or prevent another program from downloading a new copy.

This preview is for one owner and one local gallery. We tested the standalone setup with Immich 4.0.0, Docker Compose and Ubuntu 24.04 on AMD64.

<details>
<summary>Supported files and limits</summary>

JPEG, PNG, WebP, AVIF, HEIC and GIF are supported. Name sidecars `photo.jpg.xmp`. Standalone photos need no database credentials. Discarding video components requires an [additional read-only check](INSTALL.md). MOV, MP4 and M4V are supported. Live Photo pairs must share a directory and filename stem.

Network filesystems, multiple storage roots, shared hosting, internal uploads, hidden paths, edited or stacked assets and concurrent file editors are outside this preview. Native mobile apps have not been verified.

</details>

<details>
<summary>Gateway and storage diagram</summary>

![Browsing goes to Immich. Guard handles duplicate decisions and writes to rescue and quarantine.](assets/architecture.svg)

[Open the full-size diagram (SVG)](https://raw.githubusercontent.com/jimmyhuang22/ImmichGuard/main/assets/architecture.svg)

</details>

## Try it without your photos

[Download and extract the source ZIP](https://github.com/jimmyhuang22/ImmichGuard/releases/tag/v1.3.0-rc.4). From the extracted directory, run these commands on a disposable Linux AMD64 host with Python 3.11+, Docker Buildx and Compose supporting `!override`.

```sh
python3 -IB tests/layout.py
python3 -IB tests/config.py
python3 -IB tools/build.py
docker pull caddy:2.11.7-alpine
python3 -IB tests/direct.py "local/immich-guard:$(cat VERSION)"
```

The test uses synthetic files and a simulated Immich API. It needs no account or library mount. Look for `Standalone Caddy round trip and ledger checks passed`.

Next, [install on a copy of your Immich stack](INSTALL.md). Resolve one test pair and rescan. Open the keeper and check that the other photo stayed out of the timeline. If the job says `review`, [check the job](OPERATIONS.md) before trying again.

Independent project, unaffiliated with the Immich team. [MIT](LICENSE) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changes](CHANGELOG.md)
