# Updating a cloud host app

How an update reaches an app on the cloud host, what is automatic, and how to do each step by hand. Cluster apps are different: ArgoCD deploys them when a pull request is merged.

## The path

1. **Renovate** opens a pull request when a new image version has been out for 3 days (`renovate.json`; no schedule window, so a PR opens on Renovate's next run, at most 5 open at a time). Majors and database images wait for approval on the Dependency Dashboard issue.
2. **Kestra `renovate-pr-notify`** (hourly) sends a Telegram message with an *Open pull request* button for each new or retitled Renovate PR.
3. **Renovate merges the PR itself** (squash) once CI is green, for patch, minor and digest updates of cloud host apps. Majors, and any update to a database image, still wait for you to merge. Merging deploys nothing on the cloud host, so your approval is the next step. Nothing on the cloud host can merge: its GitHub token is read-only, so a compromised host cannot push to `main` (which ArgoCD deploys to the cluster). See ADR-013 and ADR-017.
   Cluster updates are never merged automatically: there, merging is the deploy.
4. **Kestra `oci-deploy`** (every 5 minutes) compares each allowlisted app's compose file on `main` with the deployed one. If only `image:` lines differ, it sends *Deploy now / Skip* buttons. Any other difference gets a notice without buttons: deploy it with Ansible (`task ansible:oci:apps -- --tags <app>`).
5. **Tapping Deploy now** (only from the operator's own chat, and only if the compose file still matches the one in the message): the flow dumps the app's database, pulls the new image, recreates the container and waits up to 3 minutes for it to be healthy. If it isn't, the previous compose file is restored and the old version started again.
6. A message reports the result. A failed deploy fails the run, so the deploy flow's heartbeat is withheld and Uptime Kuma pages. The PR notifier has its own heartbeat.

## What is on the allowlist

`DEPLOY_APPS` in `automation/kestra/flows/ops/oci-deploy.yml`. Today: `bookorbit` (with a database dump first), `navidrome`, `nextexplorer`, `opengym` (both of its containers must be healthy), `dozzle`, `dockhand` and `uptimekuma`. Navidrome and Dozzle have health checks added in their compose files; the others ship one in the image.

Not on it, on purpose: Kestra (the flow runs inside it and would restart itself mid-deploy), the monitoring stack (Prometheus, Loki, Alertmanager, Grafana: deployed together with `task ansible:oci:monitoring`), n8n, Anytype and database images. Those stay with Ansible after the merge.

An app can join when:

- its compose file is `legacy-docker/oci-services/<app>.yml` and is deployed to `/home/ubuntu/<app>/docker-compose.yml`;
- its image is pinned in that compose file, not in SOPS (otherwise Renovate cannot see it);
- it has a container health check (otherwise the flow only checks it is still running after 30 seconds);
- you know how to undo its migrations: add a case to `app_cfg` with its database container, user and name so the flow dumps it first.

## Doing it by hand

```bash
# the same thing the flow does, for BookOrbit
ssh ubuntu@bookorbit 'cd /home/ubuntu/bookorbit && docker exec bookorbit-db pg_dump -U bookorbit -Fc bookorbit > pre-update.dump'
task ansible:oci:apps -- --tags bookorbit        # copies the compose file from main and recreates the container
```

## Kestra's own task image

The flows' script tasks run in `docker:27-cli`, pinned by digest in each flow's `containerImage:` line, with the Docker socket mounted. Renovate tracks it (a regex manager in `renovate.json`) and opens one *Kestra flow images* PR for all flows. It never merges itself: the `git-sync-flows` flow pulls `main` into Kestra every 6 hours, so merging is the deploy. After merging, run `git-sync-flows` from the Kestra UI and check that the next `oci-deploy` run succeeds. A new major CLI version waits for approval on the Dependency Dashboard; the host's Docker Engine must still accept its API version.

## Kestra itself

Kestra runs the slim image (`kestra/kestra:<version>-slim`), which bundles no plugins. The few the flows use (Git, shell script tasks, Telegram) are pinned in `oci-apps.yml` as `kestra_plugins` and installed into `/home/ubuntu/kestra/plugins`, mounted read-only. Schedule triggers and the Docker task runner are part of core. Auto-install is off, so a flow that needs a plugin not on the list fails and pages instead of pulling unpinned code.

Kestra can't deploy itself through `oci-deploy`, so a Renovate PR for its image is deployed by hand after merging: `task ansible:oci:apps -- --tags kestra`. With a new Kestra release, update `kestra_plugins` in the same change. Either list the plugin versions in that release's full image (`docker run --rm kestra/kestra:<version> sh -c 'ls /app/plugins' | grep -E 'git|script-shell|telegram'`), or install with `:LATEST`, which resolves to the newest version compatible with the image. Ansible removes jars that are no longer pinned, installs missing ones and recreates Kestra only when the plugin set changed. A new flow that uses another plugin needs it added to the list first.

## Rolling back

- **The flow rolled back by itself:** the message says so. The pre-update dump is in the app folder (`pre-update-<time>.dump`, the last three are kept) if the new version already ran a migration that the old one cannot read. Restore it with `pg_restore --clean` into the database container.
- **You notice a problem later:** revert the compose change in Git (`git revert`), push, and either tap Deploy on the new prompt or run the Ansible task.
- **The previous compose file** is kept as `docker-compose.yml.prev` after each automatic deploy.

## Secrets and state

| Item | Where |
|---|---|
| Telegram bot token and chat | SOPS, passed to Kestra as `SECRET_TELEGRAM_*` |
| Read-only GitHub token | SOPS (`gh_pat_kestra`), Kestra `GIT_TOKEN` |
| Heartbeat URLs | SOPS `kuma_push_tokens.oci_renovate` and `.oci_deploy` → `SECRET_KUMA_*_PUSH_URL` |
| Notifier state (PRs already announced) | `/home/ubuntu/kestra/renovate-notify/notified.txt` |
| Deploy state (Telegram offset, prompts already sent) | `/home/ubuntu/kestra/oci-deploy/` |

Deleting a state file makes the flow announce again, which is harmless.

## Known limits

- The flow is the only consumer of the bot's `getUpdates`; do not set a webhook on that bot.
- A tap is handled at most once: the Telegram offset is advanced before the deploy starts, so a deploy interrupted by a Kestra restart is not retried. Run the Ansible task.
- Rolling back the image does not roll back the database.
