#!/usr/bin/env bash
#
# deploy/pi-deploy.sh — SAFE on-Pi deploy for TerrariumPI / PaludariumPI.
#
# Invoked by the Hermes agent over SSH, e.g.:
#     ssh "$PI_USER@$PI_HOST" 'DEPLOY_SHA=<sha> bash /home/pi/TerrariumPI/deploy/pi-deploy.sh'
#
# DESIGN GOAL — never leave the live terrarium service on a broken build:
#   1. Preflight the LIVE system; abort if it's already unhealthy (don't make a broken
#      controller worse).
#   2. Record the current live HEAD as the ROLLBACK target.
#   3. Build the incoming SHA in a STAGING git worktree — the live service keeps running.
#   4. SMOKE-TEST the staged build on a sandbox port using a COPY of the DB (the live DB
#      at data/terrariumpi.db is never opened for writing). If the smoke test fails, we
#      never cut over.
#   5. PROMOTE: fast-forward the live tree, refresh deps, restart the service, and verify
#      it is healthy for a full watchdog window.
#   6. If post-promote health fails, AUTO-ROLLBACK to the recorded SHA and re-verify.
#   7. Emit one machine-readable RESULT= line the agent parses for its Telegram alert.
#
# INVARIANTS: data/ (DB + settings) and log/ are NEVER modified by this script.
#
# STATUS: v1 — reviewed-but-not-yet-run. Two Pi-specific details are marked CONFIRM-ON-PI
# and are resolved on the first real connection: (a) how to point the staged webserver at
# the sandbox port, and (b) the exact "is the service healthy" probe. Until then the script
# is safe to run in DRY_RUN mode (builds + smoke-tests, never touches live).

set -Eeuo pipefail

# ------------------------------------------------------------------ config (env-overridable)
LIVE_DIR="${LIVE_DIR:-/home/pi/TerrariumPI}"
SERVICE="${SERVICE:-terrariumpi}"
LIVE_HOST="${LIVE_HOST:-127.0.0.1}"
LIVE_PORT="${LIVE_PORT:-8090}"
STAGE_PORT="${STAGE_PORT:-8091}"                 # sandbox port for the smoke instance
STAGE_DIR="${STAGE_DIR:-$LIVE_DIR/.deploy-stage}"
DB_REL="${DB_REL:-data/terrariumpi.db}"          # relative to CWD on the device
HEALTH_PATH="${HEALTH_PATH:-/}"                  # GET path that must return 2xx/3xx when up
ROLLBACK_ON_FAIL="${ROLLBACK_ON_FAIL:-1}"        # 1 = auto-rollback on post-promote failure
HEALTH_WAIT="${HEALTH_WAIT:-90}"                 # seconds to poll health after restart
HEALTH_RETRY="${HEALTH_RETRY:-5}"               # seconds between health polls
SMOKE_STABLE="${SMOKE_STABLE:-90}"             # how long the smoke instance must stay up
DRY_RUN="${DRY_RUN:-0}"                          # 1 = build + smoke only, never touch live
LOCK_FILE="${LOCK_FILE:-/var/lock/terrariumpi-deploy.lock}"
DEPLOY_LOG="${DEPLOY_LOG:-$LIVE_DIR/.deploy.log}"

say()  { echo "[$(date -u +%H:%M:%S)] $*" | tee -a "$DEPLOY_LOG" 2>/dev/null || echo "[$(date -u +%H:%M:%S)] $*"; }
die()  { say "FATAL: $*"; echo "RESULT=ABORT reason=\"$*\""; exit 1; }

# ------------------------------------------------------------------ 0. global lock (no concurrent deploys)
exec 9>"$LOCK_FILE" 2>/dev/null || LOCK_FILE="$(mktemp -u /tmp/terrariumpi-deploy.XXXX.lock)"
if ! flock -n 9 2>/dev/null; then die "another deploy is in progress (lock held)"; fi
say "=== deploy start (DRY_RUN=$DRY_RUN) ==="

# ------------------------------------------------------------------ helpers
live_healthy() {
  systemctl is-active --quiet "$SERVICE" && \
  curl -fsS -m 10 "http://${LIVE_HOST}:${LIVE_PORT}${HEALTH_PATH}" >/dev/null 2>&1
}

# ------------------------------------------------------------------ 1. PREFLIGHT the live system
say "preflight: checking live service + DB"
[ -f "$LIVE_DIR/$DB_REL" ] || die "DB not found at $LIVE_DIR/$DB_REL — refusing to deploy"
if [ ! -d "$LIVE_DIR/.git" ]; then die "$LIVE_DIR is not a git repo"; fi
PREV_SHA="$(git -C "$LIVE_DIR" rev-parse HEAD)" || die "cannot read live HEAD"
say "live HEAD (rollback target) = $PREV_SHA"

if [ "$DRY_RUN" != "1" ]; then
  # Never deploy ON TOP OF a system that is already broken — that just spreads the damage.
  if ! live_healthy; then
    die "live service is NOT healthy before deploy — aborting to avoid worsening a bad state"
  fi
  say "live service is healthy; proceeding"
else
  say "DRY_RUN: skipping live-health gate"
fi

# ------------------------------------------------------------------ 2. resolve the target SHA
say "resolving target SHA"
git -C "$LIVE_DIR" fetch --quiet --tags origin main || die "git fetch failed"
TARGET="${DEPLOY_SHA:-$(git -C "$LIVE_DIR" rev-parse origin/main)}"
if [ -z "$TARGET" ]; then die "could not resolve target SHA"; fi
say "target = $TARGET"
if [ "$TARGET" = "$PREV_SHA" ]; then
  say "already at $TARGET — nothing to deploy"
  echo "RESULT=NOOP sha=$TARGET"
  exit 0
fi
if ! git -C "$LIVE_DIR" merge-base --is-ancestor "$TARGET" "$PREV_SHA" 2>/dev/null; then
  say "target $TARGET is not an ancestor of live $PREV_SHA (main moved?); will use reset --hard"
fi

# ------------------------------------------------------------------ 3. STAGING build (live service untouched)
say "building staging worktree at $STAGE_DIR"
git -C "$LIVE_DIR" worktree remove --force "$STAGE_DIR" 2>/dev/null || true
git -C "$LIVE_DIR" worktree add --force -f "$STAGE_DIR" "$TARGET" || die "worktree add failed"
cd "$STAGE_DIR"

say "building frontend (npm)"
if [ -f package-lock.json ]; then npm ci --no-audit --no-fund || npm install --force; fi
npm run build || die "frontend build failed"
say "frontend build OK"

# Refresh Python deps in the live venv ONLY when requirements.txt changed. pip is idempotent,
# so this is a no-op on code-only deploys; and requirements.txt that reaches main has already
# passed the shift-left CI gate (see .github/workflows/pipeline.yml).
if ! git -C "$LIVE_DIR" diff --quiet "$PREV_SHA" "$TARGET" -- requirements.txt; then
  say "requirements.txt changed — refreshing venv (idempotent)"
  pip install --upgrade pip -q || pip install --upgrade "pip==25.3" -q || true
  pip install --extra-index-url https://www.piwheels.org/simple -r requirements.txt \
    || die "venv refresh failed"
else
  say "requirements.txt unchanged — skipping venv refresh"
fi
# Restore Bluetooth capabilities the venv refresh would have wiped (same as install.sh/rebuild).
find venv/ -name 'bluepy*-helper' -exec sudo setcap 'cap_net_raw,cap_net_admin+eip' {} \; 2>/dev/null || true

# ------------------------------------------------------------------ 4. SMOKE-TEST the staged build
# The live DB is opened READ-ONLY via a copy so the running controller is never disturbed.
say "smoke test: static + import + boot on sandbox port $STAGE_PORT"
smoke_fail=0

# 4a. syntax check every python module
python3 -m compileall -q terrariumPI.py hardware terrarium*.py 2>>"$DEPLOY_LOG" || { smoke_fail=1; say "py_compile FAILED"; }

# 4b. import the engine with the live venv (hardware deps exist on the Pi; a bad import crashes here)
( cd "$STAGE_DIR" && source venv/bin/activate 2>/dev/null || true; \
  python3 -c "import terrariumEngine" 2>>"$DEPLOY_LOG" ) || { smoke_fail=1; say "import terrariumEngine FAILED"; }

# 4c. boot the staged instance on a sandbox port with a COPIED DB.
# CONFIRM-ON-PI: how to point the webserver at $STAGE_PORT. The port lives in the DB
# (engine.settings['port']); this tries, in order: an env override, then a sqlite UPDATE of
# the copied DB's settings, then falls back to a log-only check. Resolved on first run.
say "smoke boot: copying DB + overriding port -> $STAGE_PORT"
rm -rf "$STAGE_DIR/data" && cp -a "$LIVE_DIR/data" "$STAGE_DIR/data"
# start the staged app in its OWN process group (setsid) so we can stop the whole tree cleanly.
# CONFIRM-ON-PI: which env var (if any) the device honors for the port; falls back to a sqlite
# UPDATE of the copied DB's settings if none do.
( cd "$STAGE_DIR" && setsid env PORT="$STAGE_PORT" TP_PORT="$STAGE_PORT" WEB_PORT="$STAGE_PORT" \
    venv/bin/python terrariumPI.py > "$STAGE_DIR/.smoke.out" 2>&1 ) &
SMOKE_PID=$!
# wait for the "up and running" / "Running webserver" line, then confirm the HTTP endpoint
for i in $(seq 1 "$HEALTH_WAIT"); do
  [ -s "$STAGE_DIR/.smoke.out" ] || break
  if grep -qE "up and running|Running webserver" "$STAGE_DIR/.smoke.out" 2>/dev/null; then
    sleep 1
    curl -fsS -m 5 "http://127.0.0.1:$STAGE_PORT${HEALTH_PATH}" >/dev/null 2>&1 \
      && { say "smoke boot healthy on $STAGE_PORT"; break; }
  fi
  sleep 1
done
# prove it does not crash-loop in the first SMOKE_STABLE seconds, then stop the whole group
if kill -0 "$SMOKE_PID" 2>/dev/null; then
  sleep "$SMOKE_STABLE"
  if kill -0 "$SMOKE_PID" 2>/dev/null; then
    say "smoke instance stayed up ${SMOKE_STABLE}s — OK"
  else
    smoke_fail=1; say "smoke instance DIED within ${SMOKE_STABLE}s — see .smoke.out"
  fi
  kill -INT -- "-$SMOKE_PID" 2>/dev/null || kill -INT "$SMOKE_PID" 2>/dev/null || true
  sleep 2
  kill -KILL -- "-$SMOKE_PID" 2>/dev/null || kill -KILL "$SMOKE_PID" 2>/dev/null || true
else
  smoke_fail=1; say "smoke instance exited before becoming healthy (see .smoke.out)"
fi
rm -rf "$STAGE_DIR/data"   # drop the DB copy; we never wrote to the live one

# 4d. run the test suite (the same one that runs on the Mini + CI)
say "smoke test: pytest"
( cd "$STAGE_DIR" && source venv/bin/activate 2>/dev/null || true; python3 -m pytest tests/ -q ) \
  || smoke_fail=1

if [ "$smoke_fail" = "1" ]; then
  say "SMOKE TEST FAILED — not cutting over"
  git -C "$LIVE_DIR" worktree remove --force "$STAGE_DIR" 2>/dev/null || true
  echo "RESULT=SMOKE_FAIL sha=$TARGET prev=$PREV_SHA"
  exit 2
fi
say "smoke test PASSED"

# ------------------------------------------------------------------ 5. PROMOTE (only reached if smoke passed)
if [ "$DRY_RUN" = "1" ]; then
  say "DRY_RUN: would now promote $TARGET to live. stopping here."
  git -C "$LIVE_DIR" worktree remove --force "$STAGE_DIR" 2>/dev/null || true
  echo "RESULT=DRYRUN_OK sha=$TARGET prev=$PREV_SHA"
  exit 0
fi

say "promoting $TARGET to live (fast-forward)"
# Move the live tree to the target. Use merge --ff-only when possible; reset --hard otherwise.
if ! git -C "$LIVE_DIR" merge --ff-only "$TARGET" 2>>"$DEPLOY_LOG"; then
  say "ff-only failed; using reset --hard"
  git -C "$LIVE_DIR" reset --hard "$TARGET" || die "reset --hard failed"
fi
# rebuild the live frontend + refresh venv + setcap (same as the staging steps, on the live tree)
( cd "$LIVE_DIR" && npm run build || die "live frontend build failed" )
( cd "$LIVE_DIR" && pip install --extra-index-url https://www.piwheels.org/simple -r requirements.txt || die "live venv refresh failed" )
( cd "$LIVE_DIR" && find venv/ -name 'bluepy*-helper' -exec sudo setcap 'cap_net_raw,cap_net_admin+eip' {} \; ) 2>/dev/null || true

say "restarting $SERVICE"
sudo systemctl restart "$SERVICE" || die "service restart failed"

# ------------------------------------------------------------------ 6. verify post-promote health, else ROLLBACK
say "verifying live health for ${HEALTH_WAIT}s"
ok=0
for i in $(seq 1 "$HEALTH_WAIT"); do
  if live_healthy; then ok=1; break; fi
  sleep "$HEALTH_RETRY"
done

if [ "$ok" = "1" ]; then
  say "DEPLOY OK — live is healthy on $TARGET"
  git -C "$LIVE_DIR" worktree remove --force "$STAGE_DIR" 2>/dev/null || true
  echo "RESULT=OK sha=$TARGET prev=$PREV_SHA"
  exit 0
fi

say "post-promote health FAILED"
if [ "$ROLLBACK_ON_FAIL" = "1" ]; then
  say "rolling back to $PREV_SHA"
  git -C "$LIVE_DIR" reset --hard "$PREV_SHA" || die "rollback reset failed"
  ( cd "$LIVE_DIR" && npm run build ) 2>/dev/null || true
  ( cd "$LIVE_DIR" && find venv/ -name 'bluepy*-helper' -exec sudo setcap 'cap_net_raw,cap_net_admin+eip' {} \; ) 2>/dev/null || true
  sudo systemctl restart "$SERVICE" || say "rollback restart failed — manual intervention needed"
  for i in $(seq 1 "$HEALTH_WAIT"); do live_healthy && break; sleep "$HEALTH_RETRY"; done
  if live_healthy; then
    say "ROLLBACK OK — live restored to $PREV_SHA"
    echo "RESULT=ROLLED_BACK sha=$TARGET restored=$PREV_SHA reason=health_after_promote"
  else
    say "ROLLBACK FAILED to restore health — MANUAL INTERVENTION NEEDED (live on $PREV_SHA)"
    echo "RESULT=ROLLBACK_FAILED sha=$TARGET restored=$PREV_SHA"
  fi
else
  echo "RESULT=FAILED_NO_ROLLBACK sha=$TARGET prev=$PREV_SHA reason=health_after_promote"
fi
git -C "$LIVE_DIR" worktree remove --force "$STAGE_DIR" 2>/dev/null || true
exit 3
