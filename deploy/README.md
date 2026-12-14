# PaludariumPI CI/CD — build → smoke → promote → rollback

The pipeline has two halves that share one idea: **a build only ever reaches the live
terrarium service after it has been verified, and a broken build is rolled back automatically.**

## 1. Shift-left — PR gate (`.github/workflows/pipeline.yml`)

Runs on every PR to `main` so a change that would break the Pi is caught **before merge**:

| Job | Catches |
|-----|---------|
| `ci/test`     | Python test regressions (`pytest`, the same suite that runs off-Pi) |
| `ci/lint`     | Black `-l 120 -t py37` formatting |
| `ci/frontend` | `npm run build` — a broken GUI build would break the deploy's frontend step |
| `ci/smoke`    | Static `py_compile` + import smoke (full hardware boot is the deploy's job, on the Pi) |

**Enable it as a hard block:** repo → Settings → Branches → *main* → Branch protection →
"Require status checks to pass" → add `ci/test`, `ci/lint`, `ci/frontend` (and `ci/smoke`).
A PR with a red check then **cannot be merged**, so main only ever contains known-good builds.

## 2. On-merge deploy (`deploy/pi-deploy.sh`)

The Hermes agent (polling `main` every 15 min, like the PR-review agent) runs, over SSH:

```
ssh "$PI_USER@$PI_HOST" 'DEPLOY_SHA=<main-sha> bash /home/pi/TerrariumPI/deploy/pi-deploy.sh'
```

Sequence, with the invariants enforced:

1. **Lock** — a `flock` guarantees no two deploys run at once.
2. **Preflight** — refuse to deploy if the live service is *already* unhealthy or the DB is
   missing (never make a broken controller worse).
3. **Snapshot** — record the live `HEAD` as the rollback target.
4. **Staging build** — `git worktree` of the target SHA: `npm run build`, refresh the venv
   **only if `requirements.txt` changed** (idempotent), restore the bluepy `setcap`. The live
   service keeps running the whole time.
5. **Smoke test** — `py_compile` + `import terrariumEngine` + **boot the staged build on a
   sandbox port `:8091` using a COPY of `data/terrariumpi.db`** (the live DB is never opened
   for writing), run it to stability, then `pytest`. **If the smoke fails, we never cut over.**
6. **Promote** — fast-forward the live tree, rebuild, restart `terrariumpi`, and verify health
   (`is-active` + HTTP on `:8090`) for a full watchdog window.
7. **Auto-rollback** — if post-promote health fails, `git reset --hard <prev-sha>` → rebuild →
   restart → re-verify, and emit a `RESULT=ROLLED_BACK` line.
8. **Alert** — the script prints one machine-readable `RESULT=` line; the agent turns it into a
   Telegram message (deployed SHA, or "rolled back to SHA X").

`data/` (DB + settings, Fernet-encrypted, serial-bound) and `log/` are **never modified**.

## Status: reviewed, not yet run

The script is `bash -n`-clean but has not been executed. Two details are marked `CONFIRM-ON-PI`
and resolved on the first real connection:

- **Sandbox-port mechanism** — the web port is DB-configured (`engine.settings['port']`, default
  8090). `pi-deploy.sh` tries env overrides then a `sqlite` UPDATE of the copied DB's settings to
  reach `:8091`; confirm which one the device honors.
- **Health probe** — confirm the exact "is the service up" check (currently
  `systemctl is-active` + `curl :8090/`).

Until those are confirmed, run in `DRY_RUN=1` (builds + smoke-tests, never touches live).

## Wiring

- Trigger: Hermes cron (like `pr-review-watch`) polls `main` HEAD; on a new SHA it runs the
  deploy above and alerts. See the agent's `paludariumpi-deploy` job / `~/.hermes/scripts`.
- SSH: the agent needs key-based access to the Pi (a dedicated deploy key). Set that up first —
  no credentials are guessed.
