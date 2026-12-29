<p align="center"><img src="assets/logo.svg" width="72" height="72" alt=""></p>
<h1 align="center">ImmichGuard</h1>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> · <a href="https://github.com/jimmyhuang22/ImmichGuard/releases/tag/v1.3.0-rc.7">Download</a> · <a href="INSTALL.md">Install</a> · <a href="OPERATIONS.md">Restore</a>
</p>

**ImmichGuard keeps discarded duplicates from coming back when Immich rescans a read-only external library.**

On a read-only mount, Immich can’t delete the file on disk. Even after you empty the trash, the copy is still in the folder Immich scans. The next scan can import it again.

With ImmichGuard, you pick the photo to keep in Immich’s **Duplicates** view as usual. Once Guard confirms the merge, it moves the other file outside the scan path. **Immich keeps read-only access and runs unmodified.**

**[v1.3.0-rc.7 preview](RELEASE.md)** fixes an image mismatch during setup. Large merges skip redundant hashing while every rescue copy still gets a full SHA-256 check.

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

**Start with the default 256 MiB.** In a separate test with two physical drives, raising the limit to 512 MiB didn’t speed up merges for any of the three media types.

<details>
<summary>How we tested small JPEGs</summary>

We ran Linux AMD64 images under OrbStack translation on Apple Silicon with Immich 4.0.0 and Caddy. After a 10-pair warm-up, we measured three consecutive workloads.

- Idle for two minutes. Both brief CPU spikes coincided with the once-a-minute container health check.
- Browsing for two minutes with one list, one photo detail and one thumbnail request per second, 360 requests in total.
- Merging 50 consecutive batches of 10 pairs in 57.0 seconds. All 500 pairs completed. We verified the kept files, quarantined files and rescue copies.

The library used synthetic JPEGs of about 3.6 KiB on tmpfs, with an XMP sidecar for each photo in a pair. We preloaded the index and duplicate groups, so the run excludes scanning and duplicate detection. We calculated the working set as <code>memory.current</code> minus <code>inactive_file</code>. We sampled roughly every 250 ms and report the highest observed working set. Expect different results with larger files, physical disks or native AMD64 hardware.

</details>

<details>
<summary>Large files on disk · 256 MiB vs 512 MiB</summary>

We merged 30 pairs per media type in batches of five. Each cell shows total time and average CPU (100% = one core).

| Media | 256 MiB | 512 MiB |
| --- | ---: | ---: |
| JPEG | 29.3 s · 89.1% | 29.7 s · 88.6% |
| 4K video | 90.8 s · 95.9% | 96.1 s · 94.2% |
| Live Photo | 25.9 s · 84.2% | 30.1 s · 77.5% |

Working set in MiB, shown as median / sampled peak.

| Media | 256 MiB | 512 MiB |
| --- | ---: | ---: |
| JPEG | 72.8 / 73.7 | 107.6 / 350.0 |
| 4K video | 40.9 / 256.0 | 42.6 / 511.5 |
| Live Photo | 100.6 / 114.7 | 68.8 / 218.6 |

File cache used available memory at both limits. The working set includes active file cache. During 4K merges, anonymous memory peaked at 48.5 and 47.6 MiB respectively. Sampled swap peaked at 33.5 and 34.5 MiB.

Both runs used the same synthetic files and 70,000 preloaded media records. Each pair included XMP sidecars. We tested 17.9 MiB JPEGs, 10-second H.264 clips (58.4 MiB each) and Live Photos (a 12 MP JPEG plus a three-second MOV, 14.2 MiB combined). The library was on an external drive and rescue copies went to the internal drive.

We ran AMD64 images of Guard rc.4, Immich 4.0.0 and Caddy under OrbStack translation on Apple Silicon. Guard had one CPU and 256 MiB of swap at both limits. We warmed up with one pair of each type and sampled every 100 ms. File hashes and Live Photo links checked out in both runs, with no restarts or out-of-memory kills. We ran 256 MiB first and 512 MiB second, once each. Caching and system load may have affected timing.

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

[Download and extract the source ZIP](https://github.com/jimmyhuang22/ImmichGuard/releases/tag/v1.3.0-rc.7). From the extracted directory, run these commands on a disposable Linux AMD64 host with Python 3.11+, Docker Buildx and Compose supporting `!override`.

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
