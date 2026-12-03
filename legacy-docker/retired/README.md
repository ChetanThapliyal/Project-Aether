# Retired OCI apps

Compose files of apps that used to run on the OCI host: six removed on 2026-11-14, and four that moved to the cluster, archived on 2026-12-03 (last section). Nothing deploys from this directory, and `oci-apps.yml` no longer mentions them. Their containers, images and data directories on the host are deleted, and their secrets are gone from the SOPS file.

| App | Why it was retired |
|-----|--------------------|
| Homepage | Replaced by Glance on the DMZ ([ADR-020](../../docs/adr/020-public-observability-data-diode.md)) |
| Memos | Parked (its tasks were commented out of `oci-apps.yml`); not running |
| Planka | Parked (its tasks were commented out of `oci-apps.yml`); not running |
| Silverbullet | Parked (its tasks were commented out of `oci-apps.yml`); not running. Its data directory was left on the host until 3 Dec 2026, then archived with the four below (`oci-silverbullet-2026-12-03.tar.gz`, SHA-256 `97644ce8632aeaa8682b9700b9e457957696d0ca06fef69c7ff56830a8ae1c71`) and deleted |
| SiYuan | Replaced by AFFiNE |
| Vikunja | Parked (its tasks were commented out of `oci-apps.yml`); not running |

To bring one back, move its file to `oci-services/`, add a task block to `infrastructure/ansible/playbooks/oci-apps.yml`, pin the image by tag and digest, and recreate its secrets in `infrastructure/secrets/ansible-secrets.sops.yaml`.

## Moved to the cluster (archived 2026-12-03, Phase 04 task 4.23)

These four ran on the OCI host until they moved to the K3s cluster, where they run today (`kubernetes/apps/productivity/`). The OCI copies were kept stopped for over two weeks after the cutover, then archived:

| App | Moved | OCI copy |
|-----|-------|----------|
| IT-Tools | 17 Nov 2026 (M6) | Stateless |
| Blinko | 17 Nov 2026 (M2) | PostgreSQL 14 data and files, migrated with identical row counts |
| AFFiNE | 17 Nov 2026 (M1) | PostgreSQL (pgvector) data and blobs, migrated with identical row counts |
| CouchDB (Obsidian LiveSync) | 18 Nov 2026 (M4) | System databases only; the cluster started fresh |

What was kept, and where:

- **Compose files:** `affine.yml`, `blinko.yml`, `couchdb.yml`, `it-tools.yml` in this directory.
- **Ansible:** their task blocks from `oci-apps.yml`, as they were, in [`oci-apps-moved-to-cluster.yml`](oci-apps-moved-to-cluster.yml). Nothing runs it.
- **Secrets:** the `oci_blinko_*` and `oci_couchdb_*` keys, still SOPS-encrypted, in `infrastructure/secrets/archived-oci-moved-apps.sops.yaml`. No playbook loads that file.
- **Data:** the four host directories (databases stopped, so consistent), as one `tar.gz` with numeric owners, on the hypervisor's ZFS pool under `k8s-apps/_archive/oci-moved-apps/` (root only). That dataset is snapshotted and sent offsite encrypted every night. SHA-256 `be3a94dd2ce68781522995ff902e1357024b6e4e352616006b2b74171c770e70`.

On the host, the directories and images are deleted; the containers were already gone. Renovate stops tracking these files because it only reads `oci-services/`. To bring one back to OCI, move its compose file to `oci-services/`, paste its block back into `oci-apps.yml`, copy its keys back into `ansible-secrets.sops.yaml`, and extract its directory from the archive into the app user's home.
