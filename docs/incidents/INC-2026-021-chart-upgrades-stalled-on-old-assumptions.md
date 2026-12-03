# INC-2026-021: Two chart upgrades stalled on assumptions made before the cluster was hardened

| Field | Value |
|-------|-------|
| Date found | 2026-12-03 |
| Severity | SEV3 |
| Found by | Verification check |
| Duration | 2026-12-03 11:33 to 11:56 UTC (23 minutes; the old versions kept serving throughout) |
| Started | 2026-12-03 11:33 |
| Detected | 2026-12-03 11:43 |
| Resolved | 2026-12-03 11:56 |
| Cause | Change |
| Status | Fixed and verified |

## Summary

A batch of Renovate chart upgrades was merged one at a time after sign-off. Two of them couldn't finish. The new kube-state-metrics pod sat Pending, because a single pod on the host network can't be replaced by a rolling update: the new pod needs the port the old one still holds. The Envoy Gateway upgrade failed its sync four times, because the chart's certificate job runs before each upgrade and the gateway namespace's default-deny policy blocked it from reaching the API server. Both had been true since the cluster was hardened, but neither chart had been upgraded since. A `Recreate` strategy and a network policy for the job fixed them, and the rest of the batch went through.

## Impact

None for users. In both cases the old version kept running until the new one could start, so metrics and app traffic never stopped. The cost was a stalled delivery pipeline: ArgoCD showed the Envoy Gateway app OutOfSync and retrying for about 10 minutes, and kube-state-metrics ran the old chart's pod for 11 minutes after the new one was applied.

CI on `main` was red for 16 minutes (11:44 to 12:00) because the first fix used a chart value the values lint didn't know. It's the same lint gap as INC-2026-019, repeated because the next pushes didn't wait for the run.

## Timeline

All times UTC.

| Time | Event |
|------|-------|
| 2026-12-03 11:23 | Alloy 1.16.0 merged; rolls out cleanly |
| 2026-12-03 11:33 | kube-state-metrics chart 5.37.0 merged. The new pod is Pending: "didn't have free ports for the requested pod ports" |
| 2026-12-03 11:43 | Seen in the post-merge check: rollout stuck at one old and one Pending pod |
| 2026-12-03 11:44 | `updateStrategy: Recreate` pushed; ArgoCD replaces the pod and it runs. CI's values lint fails on the new key |
| 2026-12-03 11:45 | Envoy Gateway 1.10.0 merged. The certgen hook job fails: `dial tcp <API service>:443: connect: connection refused` |
| 2026-12-03 11:46 to 11:53 | ArgoCD retries the sync three times; each run of the job is refused the same way |
| 2026-12-03 11:53 | Network policy for the certgen job pushed and applied |
| 2026-12-03 11:56 | The fourth retry passes the job; the controller runs v1.10.0, then the proxy rolls to Envoy 1.40.2. Every app answers on the LAN as before |
| 2026-12-03 12:00 | The values lint learns the key; CI on `main` green again |
| 2026-12-03 12:05 to 12:25 | MetalLB 0.16.2, cloudflared, node exporter and the Tailscale operator merged one at a time with probes running; no failed LAN requests |

## Root cause

**kube-state-metrics.** It runs one replica on the host network, pinned to one worker, so the scrape target stays at a fixed address. A Deployment's default rolling update starts the new pod before it stops the old one: with one replica, `maxSurge: 25%` rounds up to one extra pod and `maxUnavailable: 25%` rounds down to zero. The new pod needs the same host port on the same node, so it can never schedule, the old pod is never removed, and the rollout waits without raising an error.

**Envoy Gateway.** The chart ships a `certgen` Job as a Helm pre-install and pre-upgrade hook. It writes the control plane's TLS secrets through the Kubernetes API. The gateway namespace was later put behind default-deny with one allow rule per flow, written from the pods that were running. The Job only exists for a minute around an install or upgrade, so it wasn't there to be seen, and no rule covered it. Version 1.10.0 was the first upgrade since then.

## Contributing factors

- **Both settings were checked against a running cluster only.** Host networking and default-deny were each right for steady state. What changes during an upgrade (a second pod, a short-lived Job) wasn't part of the check.
- **The Pending pod and the hook failure looked like a normal rollout from outside.** ArgoCD showed kube-state-metrics as Synced and Progressing, and the Envoy app as Healthy throughout, because the old pods were still serving.
- **A rebuild installs things in the other order.** On a fresh cluster ArgoCD installs Envoy Gateway (sync wave -1) before the network policies (wave 1), so the job runs before anything blocks it. The rebuild drills never met this for that reason; only an upgrade does.
- **Pushes didn't wait for CI.** INC-2026-019 says the commit after a push waits for its run. Two more fixes went out before the first one's red run was read.

## What went well

- One PR at a time, with a check after each, meant each problem was found with the next upgrade still unmerged.
- Neither failure stopped anything, because Kubernetes left the old pods in place.
- The riskier upgrades after the fixes (MetalLB's new memberlist keys and dropped FRR sidecars, the Tailscale operator's per-proxy service accounts) were read in their release notes and rendered diffs before merging. The LAN probe ran at one request a second through the MetalLB rollout and saw no failures.

## Where we got lucky

The job only writes certificates when they are missing, and the ones it wrote at install are valid until 2031, so the four failed runs put nothing at risk. Had the certificates been near expiry, or the secret been lost, a blocked job would have left the controller and proxy unable to talk to each other.

## Fix

- `kubernetes/cluster/monitoring-exporters.yaml`: kube-state-metrics uses `updateStrategy: Recreate` (`14304ef`). An upgrade now costs a few seconds without the scrape target, which is the only choice with one host-network pod.
- `kubernetes/platform/network-policies/gateway-system.yaml`: an `envoy-gateway-certgen` policy lets the job reach the API server and nothing else (`a4f16a4`).
- `scripts/check-helm-values.py`: `updateStrategy` allowed for the kube-state-metrics chart, whose template reads it but whose values file doesn't list it (`f63c7f7`).

## Guardrails added

- The network policy file's header lists the certgen job beside the flows it was written from, so the next review of that namespace sees it.
- The values lint allowlist explains why the key is there, as the node exporter's entry already did.

No check yet flags a rollout that never finishes. ArgoCD showed kube-state-metrics as Synced and Progressing, the same as any slow rollout, so the lesson below is a manual step for now.

## Lessons

- During an upgrade, check the image on the running pods. An app can show Synced while its pods still run the old version.
- A default-deny policy written from `kubectl get pods` misses whatever only runs during installs and upgrades: hook jobs, migrations, certificate generators. Render the chart and read its hooks too.
