# ADR-0005: Packs are repo templates baked into warm sandbox snapshots

- **Status:** Accepted (2026-11-22). S9 passed: bake 29 s, builder Running in 2.2 s, first live build 63 s; see spike S9 (docs/FINDINGS.md)
- **Date:** 2026-11-22

## Context
The brief mounts packs from Blob (BYO, read-only). Read-only mounts are portal-only, BYO auth is undocumented, and every build would still run `npm ci` (FINDINGS §2). Snapshots capture disk and memory, are group-scoped, and boot new sandboxes quickly.

## Options
a. Read-only Blob BYO mount plus copy.
b. `packs/` in the repo → `scripts/bake-pack.sh` boots a sandbox, installs, smoke-builds, and snapshots it as `pack-<name>@vN`. Builders use `aca sandbox create --snapshot`.
c. A custom OCI disk image through a registry (ACR: billable, needs a pipeline).

## Decision
(b). An `AzureBlob` group volume is optional, for brand assets only.

## Consequences
- Spike S6 is dropped. S9 measures snapshot boot versus a cold `npm ci`.
- Egress, ports and VNet settings aren't in snapshots; the builder-create code re-applies them every time.
- Snapshots depend on their base disk image: re-bake when public images update (at least monthly).

## Update after S9
- Env vars can't be set on snapshot restores, so builders read `/app/builder.env` (non-secret).
- Versioned snapshot names `pack-<id>-v<manifest.version>`; the catalog stores `{name, id}`; old versions deleted by hand.
