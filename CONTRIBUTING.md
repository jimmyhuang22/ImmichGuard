# Contributing

Use synthetic media and isolated containers. Never attach an actual library, account, database dump or rescue manifest. Changes to storage layout must cover both rejection and recovery. Keep private deployment files out of the build context.

From the root of a clean source tree, run the following checks. The first three use local Python. The Compose check renders an anonymous fixture.

```sh
python3 -IB tests/verify.py
python3 -IB tests/standalone.py
python3 -IB tests/layout.py
python3 -IB tests/config.py
python3 -IB tools/build.py
image="local/immich-guard:$(cat VERSION)"
docker pull caddy:2.11.7-alpine
python3 -IB tests/direct.py "$image"
python3 -IB tests/database.py "$image"
```

The image build uses a temporary allowlist of inputs. To use cached bases only, add `--offline`. Run integration checks on a local, disposable AMD64 Docker engine. The direct test uses a real gateway, a stub Immich API, in-memory mounts, no published ports and no outside network. It covers rejection of conflicting metadata, verified quarantine, restoration, XMP and ledger reuse checks. The database test uses a throwaway PostgreSQL instance. Neither test covers phone clients or long-term operation.

Before proposing a release, repeat the steps in [INSTALL.md](INSTALL.md) on a disposable Immich instance with a known duplicate group. Confirm that the same file is absent after rescan and both original hashes match after restore. Record server, Docker and Compose versions, architecture, symptoms and results. Redact all personal data. See [SECURITY.md](SECURITY.md) for limitations.
