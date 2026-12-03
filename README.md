<div align="center">

<img src="docs/diagrams/banner.svg" alt="Project Aether: hybrid-cloud platform, run like production" width="100%">

**A hybrid-cloud platform run to production standards: Kubernetes on a 16 GB laptop, two free-tier clouds, and a private mesh between them.**

[![Live status](https://img.shields.io/badge/live%20status-status.chetan--thapliyal.cloud-EA580C?style=flat-square)](https://status.chetan-thapliyal.cloud)
[![K3s](https://img.shields.io/badge/K3s-v1.36-326CE5?logo=kubernetes&logoColor=white&style=flat-square)](https://k3s.io)
[![GitOps](https://img.shields.io/badge/GitOps-ArgoCD%20%2B%20KSOPS-EF7B4D?style=flat-square)](https://argo-cd.readthedocs.io)
[![Terraform](https://img.shields.io/badge/IaC-Terraform%20%2B%20Ansible-7B42BC?logo=terraform&logoColor=white&style=flat-square)](https://developer.hashicorp.com/terraform)
[![Tailscale](https://img.shields.io/badge/Network-Tailscale%20grants-24292E?logo=tailscale&logoColor=white&style=flat-square)](https://tailscale.com)
[![SOPS](https://img.shields.io/badge/Secrets-SOPS%20%2B%20age%20%2B%20KMS-FF6B6B?style=flat-square)](https://getsops.io)

</div>

**Contents:** [Overview](#overview) · [Architecture](#architecture) · [How it works](#how-it-works) · [Security](#security) · [Reliability](#reliability-and-recovery) · [Infrastructure as code](#infrastructure-as-code) · [Operations](#operations) · [Status](#status-and-roadmap) · [Documentation](#documentation)

## Overview

Project Aether is a personal platform engineering project. It runs a three-node Kubernetes cluster on a 2015 laptop at home, a monitoring and automation host on Oracle Cloud, and a deliberately low-trust observer on Google Cloud. The three sites are joined by a WireGuard mesh and declared in this repository: Terraform builds the machines, Ansible configures the hosts, ArgoCD reconciles the cluster, and SOPS keeps the secrets encrypted in Git.

The hardware is modest on purpose. The laptop sits behind carrier-grade NAT with no public address, and both clouds run on always-free tiers. Those limits force the decisions that make platform work interesting: what runs where, what may talk to what, how a failure is noticed, and how the system comes back.

No customers depend on it. The data, the backups and the attack surface are real, so it is operated like production: every change goes through Git, every real failure gets a written review, and every backup has to pass a restore.

**See it running:** the [status page](https://status.chetan-thapliyal.cloud) shows live cluster health, recovery objectives with the age of each newest backup, incident response times, and the network design.

### What it demonstrates

| Area | In practice |
|---|---|
| GitOps | ArgoCD app-of-apps with KSOPS. A push reaches the cluster in about a second through a signed webhook, and a drift check guards the bootstrap layer |
| Zero-trust networking | No inbound TCP port from the internet on any machine. Role-based mesh rules with policy tests that reject a bad change at save time |
| Observability | Metrics, logs and alerting hosted off the cluster, plus an outside observer and a dead-man's switch for the alert path itself |
| Disaster recovery | 3-2-1 backups with an Object-Locked offsite copy. Restores are drilled and timed, and each backup stage reports a heartbeat |
| Security | Secrets encrypted for two independent keys, keyless CI, pinned images, default-deny NetworkPolicies, a strict content policy on the public page |
| Operations | 20 blameless incident reviews, six recovery scenarios, runbooks, and a sign-off checklist for each phase |

## Architecture

Everything drawn runs today.

<img src="docs/diagrams/project-aether-architecture.svg" alt="Architecture of Project Aether: a public internet row, a Google Cloud DMZ, a private Tailscale mesh, the on-prem K3s home lab, the Oracle Cloud monitoring core, and the tools that manage it all as code." width="100%">

How traffic moves through it, one flow at a time:

<img src="infrastructure/docker/gcp-dmz/glance/assets/aether-traffic.gif" alt="Animated diagram of five flows: a visitor reaching the status page through Cloudflare and an outbound tunnel, the operator working over the mesh, a git push deploying through a signed webhook, metrics, logs and alerts, and backups going offsite with heartbeats." width="100%">

### Three environments

| | On-prem home lab | Oracle Cloud (OCI) | Google Cloud (DMZ) |
|---|---|---|---|
| Hardware | HP laptop: i3-5005U, 16 GB RAM, SSD plus a 500 GB HDD | `VM.Standard.A1.Flex`: 2 ARM OCPU, 12 GB RAM | `e2-micro`: 2 shared vCPU, 1 GB RAM |
| Platform | Proxmox VE, three Ubuntu VMs, K3s | Ubuntu, Docker Compose | Ubuntu, Docker Compose |
| Role | Kubernetes cluster and GitOps | Monitoring, automation and applications | Outside observer and the public status page |
| Exposure | Behind CGNAT, no port forwards | No inbound TCP | No public IPv4, no inbound TCP |
| Cost | Existing hardware | Always free | Always free |

## How it works

### Cluster and platform

Proxmox VE runs three Ubuntu VMs cloned from a cloud-init template: one K3s control plane and two workers. Terraform creates them with the `bpg/proxmox` provider, and Ansible installs and configures K3s.

The control plane uses embedded etcd on a single server. A three-server quorum would need two more control-plane VMs, about 7 GB, and the 16 GB host has under 2 GB left after the current three. The trade-off is explicit: after a control-plane loss the cluster is restored from a snapshot or rebuilt from Git, not failed over. The backup chain below exists to make that fast.

On the cluster, the Tailscale operator publishes Envoy Gateway and ArgoCD on the mesh, and cert-manager issues a Let's Encrypt wildcard certificate for app names that resolve only on the mesh ([ADR-021](docs/adr/021-internal-dns-and-pki.md)). Databases use `local-path`; app files use NFS from the ZFS pool, and Longhorn was rejected for its memory footprint ([ADR-016](docs/adr/016-kubernetes-storage-strategy.md)).

<img src="docs/diagrams/flow-topology.svg" alt="Cluster topology: three VMs on one laptop. The control plane runs the API server and etcd; worker 1 runs the gateway, most apps and the two databases, pinned there by their local-path volumes; worker 2 runs ArgoCD, Paperless and the controllers; app files and nightly dumps sit on the hypervisor's ZFS pool over NFS. A change from Git goes from ArgoCD to the API server, and the kubelet on each node applies it." width="100%">

<img src="docs/diagrams/flow-app-request.svg" alt="How a request reaches an app: a wildcard DNS name returns an address that works only on the mesh, Envoy Gateway terminates HTTPS with a Let's Encrypt wildcard certificate, and default-deny network policies let each app reach only what it opts in to." width="100%">

### GitOps delivery

GitHub is the source of truth. `root-apps` is the only Application applied by hand. It watches `kubernetes/cluster/` and creates the child Applications, one per platform component and app, ordered by sync waves so namespaces, operators and secrets land before the things that need them.

A push triggers a signed GitHub webhook. It enters through Cloudflare, which admits only GitHub's address ranges, travels down the outbound tunnel to the DMZ, crosses the mesh, and reaches ArgoCD, which verifies the signature and pulls the change. Reconciliation starts about a second after the push. The three-minute poll remains as a fallback.

KSOPS runs as a sidecar in the ArgoCD repo server and decrypts `*.sops.yaml` files while rendering. The bootstrap itself (the ArgoCD Helm release) is installed by `task k8s:bootstrap-argocd`, and `task argocd:drift` fails when the live release differs from Git. The layout and the rules for adding an app are in [`kubernetes/README.md`](kubernetes/README.md).

<img src="docs/diagrams/flow-gitops.svg" alt="Delivery: a push to main is checked in CI, a signed webhook reaches ArgoCD through Cloudflare and the edge VM's outbound tunnel, ArgoCD applies only the apps whose files changed, and secrets stay encrypted in Git for two keys. Cluster updates wait for a human merge; cloud host app updates merge themselves and ask on Telegram before they deploy." width="100%">

### Monitoring and automation core

The Oracle Cloud host runs Prometheus, Loki, Alertmanager and Grafana. Keeping them off the cluster means monitoring survives a home lab outage, which has happened (the [hypervisor hang review](docs/incidents/INC-2026-012-hypervisor-hung-after-kernel-panic.md)). Prometheus scrapes the cluster nodes, ArgoCD and the hypervisor over the mesh. Grafana Alloy on every node ships logs to Loki. Alertmanager sends alerts to Telegram.

Kestra is the operations scheduler ([ADR-017](docs/adr/017-automation-and-scheduling.md)), with flows synced from [`automation/kestra/flows/`](automation/kestra/flows/): the nightly backup, a weekly Docker prune, an hourly Telegram notice for each new Renovate pull request, a Telegram-approved deploy of merged image updates ([runbook](docs/runbooks/oci-app-updates.md)), a weekly restore drill, a Sunday digest of the week on Telegram, and the flow sync itself. The same host also runs the applications that stay there by choice, such as the book and music apps. Each one is published on the mesh by tsdproxy as its own node with a role tag: app, admin or probe.

<img src="docs/diagrams/flow-monitoring.svg" alt="Monitoring and alerting: Prometheus, Loki, Alertmanager and Grafana run on the cloud host, scrape and collect from every site over the mesh, alert to Telegram, and prove the alert path works with an always-firing Watchdog sent to the edge VM." width="100%">

### The DMZ observer

The Google Cloud VM is the least-trusted machine and is treated that way. It runs Uptime Kuma, the Glance status page, a node exporter and `cloudflared`. It has no public IPv4 address and no Docker management agent, and its mesh role can reach only probe-tagged services and the cluster's front door.

It watches the other two sites from outside, and they watch it. If either side loses its network, the other still has an alert path. The backup jobs report heartbeats to it, and so does Alertmanager, so a silent backup or a dead alert pipeline raises an alarm of its own.

The public status page reads a sanitised, numbers-only summary from the monitoring core over the mesh. Visitors reach the page through Cloudflare and never touch the private network ([ADR-020](docs/adr/020-public-observability-data-diode.md)).

<img src="docs/diagrams/flow-status-page.svg" alt="The status page's one-way data path: a sanitised numbers-only summary leaves the cloud host, the edge VM pulls it over its single mesh grant, Glance draws the page, Cloudflare serves it through an outbound tunnel, and nothing flows back." width="100%">

### The mesh

Tailscale provides the WireGuard overlay. Every machine and every published service carries a role tag, and access is granted between roles, deny by default:

| From | To | For |
|---|---|---|
| Operator devices | every zone | Admin and SSH; personal devices re-authenticate every 12 hours |
| DMZ observer | probe services, cluster ingress | HTTPS checks, the webhook relay, the status summary |
| Monitoring core | cluster nodes, hypervisor, DMZ | Metrics scrapes; probes and heartbeats to the DMZ monitor |
| Cluster nodes | monitoring core | Log shipping only |
| Hypervisor | DMZ observer | Backup heartbeats |

The policy carries tests. Saving a change that would let the DMZ reach an admin tool is rejected by the control plane before it takes effect ([ADR-013](docs/adr/013-tailnet-microsegmentation.md)).

<img src="docs/diagrams/flow-tailnet.svg" alt="Mesh segmentation: every device carries a role tag, access is granted between roles and never by location, everything else is denied, and policy tests run on every save." width="100%">

## Security

- **No inbound TCP from the internet** on any machine, and no host with public SSH. Break-glass SSH goes through Google's Identity-Aware Proxy, gated by IAM.
- **One public path.** A Cloudflare tunnel, opened outbound by the DMZ, serves the status page and accepts signed GitHub webhooks on a single path. [ADR-004](docs/adr/004-network-access.md) lists every public entry point, including one documented legacy exception.
- **Secrets** are SOPS-encrypted for two independent recipients, an age key and a Cloud KMS key. Either one alone can decrypt, a pre-commit and CI check requires both on every file, and the rotation is written down ([runbook](docs/runbooks/sops-key-rotation.md)). A pre-commit hook and CI both reject a plaintext secret.
- **Keyless CI.** GitHub Actions gets short-lived cloud credentials through workload identity federation, only from `main`, with read-only access to infrastructure state. The project holds no long-lived service-account keys, and every deploy of the status page counts them.
- **Least privilege by default.** The DMZ's service account can create backup objects and cannot read, replace or delete them. The app, database, gateway, certificate, monitoring and platform namespaces are default-deny in both directions, and only the Envoy proxy and the backup jobs may reach application pods.
- **Supply chain.** Container images are pinned by tag and digest. Renovate and Dependabot propose updates. Cloud host app updates merge themselves once checks pass and then ask on Telegram before they deploy, with a database dump first and an automatic rollback; cluster updates and database images wait for a human merge, and database major versions are never proposed automatically.
- **The public page** sends a strict Content-Security-Policy with per-page script hashes, and a deploy fails if the live headers differ from the repository.

<img src="docs/diagrams/flow-secrets.svg" alt="Where secrets go: seventeen files encrypted in Git for an age key and a Cloud KMS key; ArgoCD decrypts with a copy of the age key for the cluster; Ansible decrypts in memory and writes host configuration; Terraform decrypts to a temporary file deleted on exit; the nightly drift check decrypts with KMS through a keyless login." width="100%">

## Reliability and recovery

Recovery targets are shown next to what has been proven. The live version, with the age of each newest backup, is on the [status page](https://status.chetan-thapliyal.cloud/observability).

| Component | Target RTO | Target RPO | Proven |
|---|---|---|---|
| Kubernetes cluster | 30 min | 24 h | Restore from the offsite copy: API ready 54 s after reset. In-place reset: about 18 min |
| Applications on Oracle Cloud | 45 min | 24 h | One app restored and its database compared with live: 29 s for 1 GB and 176 tables. The encrypted copy outside the tenancy was downloaded and decrypted. Full instance rebuild not yet timed |
| Applications on the cluster | 30 min | 24 h | Every app database loaded from its nightly dump and matched against the dump-time counts: 29 s for 4 databases. Offsite copy downloaded and decrypted. Paperless export imported into a throwaway instance, checksums matched |
| DMZ observer | 30 min | 24 h | Full rebuild timed: 48 min from deleting the VM to every monitor green; the three breaks it found are fixed (the [rebuild drill review](docs/incidents/INC-2026-016-edge-rebuild-drill-found-three-breaks.md)) |
| Secrets access | 15 min | none lost | Each key decrypts alone |
| Infrastructure state | 10 min | none lost | Versioned bucket |

**Backups.** The cluster's etcd is snapshotted nightly, pulled to a ZFS pool on a second disk, committed to an encrypted restic repository, and copied to Backblaze B2 as an object that is locked for 30 days ([ADR-018](docs/adr/018-offsite-backup-and-3-2-1-disaster-recovery-strategy.md)). The Oracle Cloud applications are backed up nightly with restic, with database dumps taken first, and each night's newest snapshot is also encrypted and copied to a separate locked bucket outside the Oracle tenancy. The cluster's app databases are dumped nightly onto the ZFS pool; the hypervisor then snapshots app files and dumps together and ships them, age-encrypted, to the same locked bucket ([ADR-022](docs/adr/022-app-data-storage-and-backups.md)). The DMZ's monitor data goes to a bucket its VM can only add to. The home lab jobs refuse to run if their target is not the expected ZFS dataset, and every job reports a heartbeat only if all of its steps succeeded.

<img src="docs/diagrams/flow-backups.svg" alt="Backups and recovery: the cluster's etcd snapshot, the app databases and files, and the cloud host's data each take a nightly path to a second disk and an Object-Locked offsite bucket, and every stage reports a heartbeat only when it succeeds." width="100%">

**Drills.** Six failure scenarios are written in [`docs/disaster-recovery/`](docs/disaster-recovery/): a mesh outage, loss of the cloud host, home lab hardware failure, loss of the age key, a DMZ rebuild, and losing a whole cloud account or the workstation. `task dr:drill:oci` and `task dr:drill:k8s` restore application databases into throwaway databases and compare them with the live ones, without touching production. The cloud host's drill also runs every Sunday on its own and reports to Telegram.

**Incidents.** Every real failure gets a blameless review in [`docs/incidents/`](docs/incidents/): 20 so far. When an alert caught the problem (6 times), the median time to detect was 12 minutes. The rest were found by audits, checks and drills, typically a day or more after they started, which is the reason for the heartbeats, policy tests and sign-off checks above. Each review ends with the guardrail that would have caught it.

**Known limits.** One hypervisor and one control-plane node mean a hardware failure is an outage, not a failover. The cloud host's restic repository lives in the same tenancy as the host, so the encrypted offsite copy is what covers losing the tenancy. The full rebuild of the cloud host has not been timed. CI checks every push but does not block one: the project has a single committer who pushes directly, so `main` is protected from force-push and deletion instead of by a required check ([ADR-015](docs/adr/015-ci-validation-pipeline.md)).

## Infrastructure as code

**Terraform.** Four roots, split by blast radius:

| Root | Provisions |
|---|---|
| `01-oci-compute` | The Oracle Cloud instance, its network and its backup bucket |
| `02-gcp-dmz` | The DMZ network, firewall, VM, service account and backup bucket |
| `03-homelab` | The Proxmox VMs, cloned from a cloud-init template |
| `04-backblaze-b2` | The offsite buckets and their write-only keys |

State is in a versioned Google Cloud Storage bucket. The bucket, the KMS key and the CI identity belong to a separate foundation repository, so no root can destroy what it depends on ([ADR-011](docs/adr/011-terraform-remote-backend.md)).

**Ansible.** Playbooks are split per concern and tagged per service, so one app can be redeployed without touching the rest: `task ansible:oci:apps -- --tags n8n`.

**CI.** `validate.yml` runs on every push and pull request: the pre-commit hooks (secret scanning, the SOPS encryption check, kubeconform, `terraform fmt`), a Helm values lint and `promtool`, with tool versions pinned in `mise.toml`. `terraform-drift.yml` plans three roots every night without stored credentials and fails on drift. Because the repository is public, its log lists only the address of each drifted resource, never values ([ADR-015](docs/adr/015-ci-validation-pipeline.md)).

## Operations

The Taskfile is the operator interface. Terraform tasks decrypt their variables to a temporary file and remove it on exit, so a failed apply leaves no plaintext on disk.

```bash
task                                  # list tasks
task tf:plan DIR=02-gcp-dmz           # plan one Terraform root
task ansible:bootstrap                # build the cluster: common, control, workers, kubeconfig
task ansible:oci:apps -- --tags n8n   # deploy one app on the cloud host
task ansible:dmz                      # deploy the DMZ and the status page
task k8s:bootstrap-argocd             # install or upgrade ArgoCD with KSOPS
task argocd:drift                     # fail if the live ArgoCD release differs from Git
task dr:drill:oci                     # restore drill, read-only to production
```

These are operator commands, not a one-command demo. They assume mesh access, cloud credentials and the SOPS keys.

## Status and roadmap

All five phases are complete. Each was re-audited against the live systems and hardened afterwards, and the project was signed off on 3 December 2026 after a last audit that checked every claim in this README and on the status page against the running systems. It stays in operation: the nightly backups, weekly drills, monthly checks and dependency updates keep running, and anything that breaks still gets a written review.

| Phase | Scope | State |
|---|---|---|
| 01 | Foundation: Proxmox, K3s, the mesh, secrets, both clouds | Complete, hardened and signed off |
| 02 | GitOps: ArgoCD, app-of-apps, KSOPS, CI validation, webhook delivery | Complete, hardened and signed off |
| 03 | Platform: ingress, certificates, private access, monitoring, logging, backups, NetworkPolicies | Complete, hardened and signed off |
| 04 | Applications: move apps from Oracle Cloud onto the cluster | Complete and signed off. Six apps run on the cluster (four moved, two new) with a shared database, files on NFS and nightly backups proven by restore. The old copies on the cloud host were archived and removed |
| 05 | CI, operations and recovery proof | Complete and signed off. Validation, drift detection and branch protection (no force-push or deletion on `main`), upgrade and maintenance runbooks, key rotation, timed rebuild drills, an offsite copy of the cloud host, and the laptop's upgrade to 16 GB with resized VMs |

## Documentation

**Architecture decisions** ([`docs/adr/`](docs/adr/)):

| ADR | Decision |
|---|---|
| [001](docs/adr/001-hypervisor-selection.md) | Proxmox on the laptop instead of bare-metal Docker |
| [002](docs/adr/002-storage-topology.md) | Two storage tiers: SSD for the OS and VMs, ZFS on the HDD for backups |
| [003](docs/adr/003-kubernetes-distribution.md) | K3s over Talos |
| [004](docs/adr/004-network-access.md) | A mesh for operators, and an inventory of every public entry point |
| [005](docs/adr/005-mono-repo-structure.md) | One repository for infrastructure, Kubernetes and docs |
| [006](docs/adr/006-proxmox-vm-provisioning-strategy.md) | VMs from Terraform and a cloud-init template |
| [007](docs/adr/007-secrets-management.md) | SOPS with age and Cloud KMS |
| [008](docs/adr/008-operational-toolchain.md) | Taskfile, pre-commit hooks and a pinned toolchain |
| [009](docs/adr/009-gitops-controller.md) | ArgoCD over Flux |
| [010](docs/adr/010-orchestration-migration.md) | Moving workloads from Docker Compose to Kubernetes |
| [011](docs/adr/011-terraform-remote-backend.md) | Remote state in GCS, owned by a separate foundation |
| [012](docs/adr/012-oci-monorepo-consolidation.md) | Oracle Cloud infrastructure in this repository |
| [013](docs/adr/013-tailnet-microsegmentation.md) | Role tags, grants and policy tests on the mesh |
| [014](docs/adr/014-infrastructure-environment-isolation-strategy.md) | One environment, isolated by namespace, with VM rollback |
| [015](docs/adr/015-ci-validation-pipeline.md) | Validation on every push, keyless nightly drift detection |
| [016](docs/adr/016-kubernetes-storage-strategy.md) | `local-path` for databases, NFS from ZFS for app files, Longhorn rejected |
| [017](docs/adr/017-automation-and-scheduling.md) | One scheduler per job: Kestra on the cloud host, CronJobs on the cluster, timers on the hypervisor |
| [018](docs/adr/018-offsite-backup-and-3-2-1-disaster-recovery-strategy.md) | 3-2-1 backups with an Object-Locked offsite copy |
| [019](docs/adr/019-centralized-logging-architecture.md) | Loki on the cloud host, Alloy agents on the cluster |
| [020](docs/adr/020-public-observability-data-diode.md) | The public status page and its one-way data feed |
| [021](docs/adr/021-internal-dns-and-pki.md) | Internal names and certificates: a Let's Encrypt wildcard on names only the mesh can reach |
| [022](docs/adr/022-app-data-storage-and-backups.md) | App data: one shared database, files on NFS, nightly dumps to the Object-Locked bucket, drilled |

**Also in the repository** (every document is listed in [`docs/README.md`](docs/README.md)):

- [Incident reviews](docs/incidents/): 20 blameless reviews with timelines, root causes and guardrails.
- [Disaster recovery](docs/disaster-recovery/): objectives, break-glass access and six scenarios with drills.
- [Runbooks](docs/runbooks/): node maintenance (drain, reboot, resize), K3s upgrades, SOPS key rotation, ArgoCD recovery, mesh key rotation, updating cloud host apps, the Proxmox template and TLS, the drift detector, and the status page's security headers.
- [Kubernetes layout](kubernetes/README.md): what ArgoCD owns, sync waves, secret rules, and how to add an app.
- [Diagrams](docs/diagrams/): the architecture and eight flows, each generated from Python (`task diagrams`).

<details>
<summary>Repository layout</summary>

```text
Project Aether/
├── .github/
│   ├── workflows/               # validate.yml, terraform-drift.yml
│   └── dependabot.yml
├── automation/kestra/flows/     # backup, prune, Renovate notice, Telegram deploy, restore drill, digest, flow sync
├── docs/
│   ├── README.md                # index of every document
│   ├── adr/                     # 22 architecture decisions
│   ├── diagrams/                # architecture and flow diagrams, and their generators
│   ├── disaster-recovery/       # objectives and six scenarios
│   ├── incidents/               # 20 incident reviews
│   └── runbooks/                # ten operational runbooks
├── infrastructure/
│   ├── ansible/                 # inventory, playbooks, templates
│   ├── docker/gcp-dmz/          # the DMZ stack and the status page
│   ├── secrets/                 # SOPS-encrypted variables and the mesh policy
│   └── terraform/               # 01-oci-compute, 02-gcp-dmz, 03-homelab, 04-backblaze-b2
├── kubernetes/
│   ├── bootstrap/argocd/        # Helm values and the KSOPS plugin
│   ├── cluster/                 # root app-of-apps and child Applications
│   ├── platform/                # ingress, certificates, mesh operator, policies, monitoring
│   └── apps/                    # application manifests
├── legacy-docker/               # the cloud host's compose files, and a retired archive
├── scripts/                     # CI checks, restore drills and the pre-drain check
├── Taskfile.yaml
├── mise.toml                    # pinned tool versions
├── renovate.json
└── .sops.yaml
```

</details>

<div align="center">
  <sub>Built and operated by <a href="https://github.com/ChetanThapliyal">Chetan Thapliyal</a> · <a href="https://status.chetan-thapliyal.cloud">live status</a></sub>
</div>
