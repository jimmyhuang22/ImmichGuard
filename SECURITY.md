# Security and privacy

This candidate assumes a single trusted owner, a trusted administrator and exclusive write access during resolutions and recovery. Guard can move files. Anyone able to change the mounted storage, Docker configuration or trusted credentials can undermine those checks. Keep the storage parent dedicated to this gallery and quarantine, with no unrelated private data. Restrict the gateway to a trusted HTTPS entry point. Do not expose the internal API, database, Docker socket or Guard HTTP listener.

The gateway only mediates explicit supported requests. It cannot prevent internal scheduled deletion, independent filesystem changes or access through another entry point. A pending job needs human attention before trash expiry. Test read access after recovery and back up outside the host.

## Report a vulnerability

Sign in to GitHub and use [Report a vulnerability](https://github.com/jimmyhuang22/ImmichGuard/security/advisories/new) to contact the maintainer privately. Please keep vulnerability details out of public issues.

Include the affected versions, what happened and how to reproduce it with synthetic files. Omit secrets, personal images, real paths and unredacted logs. Revoke any credentials that may have been exposed.
