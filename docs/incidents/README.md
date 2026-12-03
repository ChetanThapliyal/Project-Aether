# Incident reviews

Project Aether is a homelab run to production standards: a three-node K3s cluster on Proxmox, a cloud VM for applications, and a separate cloud VM in a DMZ that watches everything from outside. No customers depend on it. The data, the backups and the attack surface are real, so failures get the same treatment they would get at work: a blameless review, a root cause, and a guardrail that would catch the same failure next time.

Each review says how the problem was found. Five of the first seven came from auditing the platform, because no alert fired. Each review's guardrails add the check that was missing.

## Severity

| Level | Meaning in this lab |
|-------|---------------------|
| SEV1 | Data loss, or an exposure an attacker could use, was possible |
| SEV2 | Monitoring, alerting or backup redundancy was silently missing, so a SEV1 could have gone unnoticed or been harder to recover from |
| SEV3 | Something degraded, with no risk to data or exposure |

## Index

| ID | Date | Title | Severity | Found by | Status |
|----|------|-------|----------|----------|--------|
| [INC-2026-001](INC-2026-001-silent-backup-heartbeat.md) | 2026-11-02 | Nightly backups reported success while their heartbeat never arrived | SEV2 | Audit | Fixed and verified |
| [INC-2026-002](INC-2026-002-observer-blind-to-app-host.md) | 2026-11-02 | The outside observer could not see the services it monitored | SEV2 | Audit | Mitigated and verified |
| [INC-2026-003](INC-2026-003-fix-widened-dmz-exposure.md) | 2026-11-03 | Restoring monitoring opened admin tools to the DMZ | SEV1 | Verification check | Fixed and verified |
| [INC-2026-004](INC-2026-004-dmz-alerts-could-not-leave.md) | 2026-11-03 | The outside observer's alerts never left its host | SEV2 | Investigation | Fixed and verified |
| [INC-2026-005](INC-2026-005-gitops-blind-to-drift.md) | 2026-11-02 | GitOps showed four apps as healthy while it could no longer manage them | SEV2 | Audit | Fixed and verified |
| [INC-2026-006](INC-2026-006-logs-dropped-from-two-nodes.md) | 2026-11-02 | Two of three cluster nodes were sending their logs nowhere | SEV2 | Audit | Fixed and verified |
| [INC-2026-007](INC-2026-007-dr-copies-on-wrong-disk.md) | 2026-11-02 | The local backup copies were on the disk they were meant to protect against | SEV2 | Audit | Fixed and verified |
| [INC-2026-008](INC-2026-008-dr-timers-ran-jobs-on-two-clocks.md) | 2026-11-05 | Starting a backup timer also ran its job, and the stages ran on two clocks | SEV3 | Verification check | Fixed and verified |
| [INC-2026-009](INC-2026-009-proxy-upgrade-outage.md) | 2026-11-06 | A planned proxy upgrade took every tailnet service down for 30 minutes | SEV3 | Change | Fixed and verified |
| [INC-2026-010](INC-2026-010-host-keys-regenerated-on-reboot.md) | 2026-11-07 | An unclean hypervisor restart regenerated every VM's SSH host keys, and the DR sync failed silently | SEV2 | Verification check | Fixed and verified |
| [INC-2026-011](INC-2026-011-worker-stuck-on-relay.md) | 2026-11-08 | One worker's tailnet link to the cloud monitoring host fell back to a relay and kept dropping out | SEV3 | Alert | Fixed and verified |
| [INC-2026-012](INC-2026-012-hypervisor-hung-after-kernel-panic.md) | 2026-11-11 | The hypervisor panicked overnight and stayed frozen for nine hours | SEV3 | Alert | Fixed and verified |
| [INC-2026-013](INC-2026-013-webhook-refresh-burst.md) | 2026-11-16 | The new GitHub webhook refreshed every app at once, and five apps went Unknown | SEV3 | Verification check | Fixed and verified |
| [INC-2026-014](INC-2026-014-power-cut-outlasted-the-inverter.md) | 2026-11-17 | A power cut outlasted the inverter and took the home lab down for 15 hours | SEV3 | Alert | Fixed and verified (backup gap); power open |
| [INC-2026-015](INC-2026-015-cutover-withheld-cloud-backup-heartbeat.md) | 2026-11-18 | Moving two apps off the cloud host made its nightly backup report failure | SEV3 | Alert | Fixed and verified |
| [INC-2026-016](INC-2026-016-edge-rebuild-drill-found-three-breaks.md) | 2026-11-19 | The first timed rebuild of the edge VM took 48 minutes and found three breaks in the recovery path | SEV2 | Verification check | Fixed and verified |
| [INC-2026-017](INC-2026-017-worker-back-on-relay.md) | 2026-11-19 | The worker from INC-2026-011 fell back to a relay again after the ISP changed the home address | SEV3 | Alert | Fixed and verified |
| [INC-2026-018](INC-2026-018-offsite-copy-filled-storage-cap.md) | 2026-11-20 | The first offsite copy of the cloud host uploaded itself five times and filled the backup account's storage cap | SEV3 | Verification check | Fixed and verified |
| [INC-2026-019](INC-2026-019-upgrade-drain-preempted-node-agents.md) | 2026-11-20 | The first K3s upgrade's drains pushed a node's load-balancer agent off it and left pods queued behind each other | SEV3 | Verification check | Fixed and verified |
| [INC-2026-020](INC-2026-020-offsite-copy-ran-in-a-container-without-its-tools.md) | 2026-11-25 | The cloud host's nightly offsite copy failed for four nights because the scheduler's container lacked its tools | SEV3 | Alert | Fixed and verified |
| [INC-2026-021](INC-2026-021-chart-upgrades-stalled-on-old-assumptions.md) | 2026-12-03 | Two chart upgrades stalled: a host-network pod that can't roll, and an upgrade job the default-deny policy blocked | SEV3 | Verification check | Fixed and verified |

## Conventions

An incident gets a row in the index, with status `Open`, on the day it's found. The full review is written when the fix is verified, ideally in the same commit. A gap found by review, with nothing yet broken, goes in the backlog, not here.

Every review's field table records when the problem started, when it was detected and when the fix was verified, all in UTC, plus whether a change or the platform caused it. A date without a time means the timeline only knows the day. The public status page computes time to detect and time to restore from these fields at each deploy, so keep them accurate.

Hostnames, addresses and the private network layout are generalised. Names such as "the app host" and "the DMZ observer" describe roles. Commit hashes refer to this repository. New reviews start from [TEMPLATE.md](TEMPLATE.md).
