#!/usr/bin/env bash
#
# deploy/pi-deploy.sh — SAFE on-Pi deploy for TerrariumPI / PaludariumPI.
#
# Invoked by the Hermes deploy agent over the deploy key (unattended, no Tailscale check):
#     ssh -i <key> honestliepi@100.77.4.15 'DEPLOY_SHA=<sha> DRY_RUN=0 bash -s' < pi-deploy.sh
#   (the agent pipes this very script in via stdin, fetched fresh from GitHub at DEPLOY_SHA)
#
# MODEL (never leave the live controller on a broken build):
#   1. Preflight the LIVE system; abort if already unhealthy (don't worsen a bad state).
#   2. Record the live HEAD as the ROLLBACK target.
#   3. Build-gate the incoming SHA: extract it to a staging tree and syntax-check every
#      module. The live service keeps running the whole time — no downtime here.
#   4. PROMOTE: overlay the incoming tree's tracked files onto the live dir with
#      `git archive <sha> | tar -x`. This updates code WITHOUT touching the untracked
#      operator files (update_kasa_credentials.sh, *.bak), the submodules, or the
#      gitignored data/ (DB), log/, venv/. Refresh the venv only if requirements.txt moved.
#   5. Restart the service and verify it is healthy on :PORT for a full watchdog window.
#   6. If post-promote health never comes up, AUTO-ROLLBACK: overlay the previous SHA back
#      and re-verify. Emit one machine-readable RESULT= line for the agent to parse.
#
# The generated public/ tree is replaced as a unit and restored on rollback.
# Application data and operator settings stay in place.
#
# The port is DB-configured (engine.settings["port"], observed 8090) so a separate-port
# "smoke boot" isn't possible; the safety net is build-gate + post-promote health + rollback.

set -Eeuo pipefail

# ------------------------------------------------------------------ config (env-overridable)
LIVE_DIR="${LIVE_DIR:-/home/honestliepi/Desktop/TerrariumPI}"
SERVICE="${SERVICE:-terrariumpi}"
LIVE_PORT="${LIVE_PORT:-8090}"
ORIGIN_URL="https://github.com/ryan-gomes-8178/PaludariumPI.git"
STAGE_DIR="${STAGE_DIR:-/home/honestliepi/.paludarium-staging}"
DB_REL="data/terrariumpi.db"
HEALTH_PATH="${HEALTH_PATH:-/}"
ROLLBACK_ON_FAIL="${ROLLBACK_ON_FAIL:-1}"
HEALTH_WAIT="${HEALTH_WAIT:-600}"        # boot can take 5+ min when the network relays
                                         # (192.168.1.225/.214) are down; matches the
                                         # WatchdogSec=600 drop-in. Tolerate a slow boot
                                         # so we don't false-rollback a healthy-but-slow one.
HEALTH_RETRY="${HEALTH_RETRY:-10}"
DRY_RUN="${DRY_RUN:-0}"                  # 1 = build-gate only, never touch live
FORCE="${FORCE:-0}"                      # 1 = deploy even if target == current HEAD (redeploy)
LOCK_FILE="${LOCK_FILE:-/var/lock/terrariumpi-deploy.lock}"
DEPLOY_LOG="$LIVE_DIR/.deploy.log"

say() { local t; t="$(date -u +%H:%M:%S)"; { echo "[$t] $*" | tee -a "$DEPLOY_LOG" 2>/dev/null || echo "[$t] $*"; }; }
die() { say "FATAL: $*"; echo "RESULT=ABORT reason=\"$*\""; exit 1; }

# ------------------------------------------------------------------ 0. global lock
exec 9>"$LOCK_FILE" 2>/dev/null || LOCK_FILE="$(mktemp -u /tmp/terrariumpi-deploy.XXXX.lock)"
flock -n 9 2>/dev/null || die "another deploy is in progress (lock held)"
say "=== deploy start (DRY_RUN=$DRY_RUN FORCE=$FORCE) ==="

live_healthy() {
  systemctl is-active --quiet "$SERVICE" && \
  curl -fsS -m 10 "http://127.0.0.1:${LIVE_PORT}${HEALTH_PATH}" >/dev/null 2>&1
}

# ------------------------------------------------------------------ 1. PREFLIGHT
say "preflight: DB + git repo + origin"
[ -f "$LIVE_DIR/$DB_REL" ] || die "DB not found at $LIVE_DIR/$DB_REL — refusing to deploy"
[ -d "$LIVE_DIR/.git" ] || die "$LIVE_DIR is not a git repo"
ORIGIN="$(git -C "$LIVE_DIR" remote get-url origin 2>/dev/null || true)"
[ "$ORIGIN" = "$ORIGIN_URL" ] || die "unexpected origin '$ORIGIN' (expected $ORIGIN_URL)"
PREV_SHA="$(git -C "$LIVE_DIR" rev-parse HEAD)" || die "cannot read live HEAD"
# Archive overlays don't move HEAD. Remember the last verified deployment.
if [ -f "$LIVE_DIR/.deployed-revision" ]; then
  PREV_SHA=$(cat "$LIVE_DIR/.deployed-revision")
else
  # Bootstrap installations that used the earlier archive-only deployer.
  logged=$(sed -nE 's/^.*DEPLOY OK .*live healthy on ([0-9a-f]{40})$/\1/p' "$DEPLOY_LOG" | tail -1)
  PREV_SHA=${logged:-$PREV_SHA}
fi
[[ "$PREV_SHA" =~ ^[0-9a-f]{40}$ ]] && git -C "$LIVE_DIR" cat-file -e "$PREV_SHA^{commit}" || die "invalid rollback revision"
say "rollback target = $PREV_SHA"

if [ "$DRY_RUN" != "1" ]; then
  live_healthy || die "live service NOT healthy before deploy — aborting to avoid worsening a bad state"
  say "live service healthy on :$LIVE_PORT; proceeding"
else
  say "DRY_RUN: skipping the live-health gate"
fi

# ------------------------------------------------------------------ 2. resolve target SHA
git -C "$LIVE_DIR" fetch --quiet --tags origin main || die "git fetch failed"
TARGET="${DEPLOY_SHA:-$(git -C "$LIVE_DIR" rev-parse origin/main)}"
[ -n "$TARGET" ] || die "could not resolve target SHA"
say "target = $TARGET"
if [ "$TARGET" = "$PREV_SHA" ] && [ "$FORCE" != "1" ]; then
  say "already at $TARGET — nothing to deploy"
  echo "RESULT=NOOP sha=$TARGET"; exit 0
fi

# ------------------------------------------------------------------ 3. BUILD GATE (no downtime)
say "build gate: extracting $TARGET to staging + syntax check"
rm -rf "$STAGE_DIR"; mkdir -p "$STAGE_DIR"
git -C "$LIVE_DIR" archive "$TARGET" | tar -x -C "$STAGE_DIR" || die "git archive (build) failed"
( cd "$STAGE_DIR" && git submodule update --init --depth 1 >/dev/null 2>&1 ) || true
gate_fail=0
# syntax-check every tracked python module in the incoming tree
python3 -m compileall -q "$STAGE_DIR" 2>>"$DEPLOY_LOG" || { gate_fail=1; say "py_compile FAILED"; }
# confirm the entrypoint exists in the incoming tree
[ -f "$STAGE_DIR/terrariumPI.py" ] || { gate_fail=1; say "terrariumPI.py missing in target"; }

# refresh the live venv only when requirements.txt actually moved (pip is idempotent;
# requirements that reach main have already cleared the shift-left CI gate)
REFRESH_VENV=0
if ! git -C "$LIVE_DIR" diff --quiet "$PREV_SHA" "$TARGET" -- requirements.txt 2>/dev/null; then
  REFRESH_VENV=1; say "requirements.txt changed — venv will be refreshed on promote"
else
  say "requirements.txt unchanged — venv refresh skipped"
fi

if [ "$gate_fail" = "1" ]; then
  say "BUILD GATE FAILED — not cutting over"
  rm -rf "$STAGE_DIR"
  echo "RESULT=BUILD_FAIL sha=$TARGET prev=$PREV_SHA"; exit 2
fi
say "checking CI dashboard for $TARGET"
# The scheduler retries if the main workflow is still preparing this revision.
stage_ui() {
  local ui_commit
  git -C "$LIVE_DIR" fetch --quiet --no-tags origin refs/heads/pi-dashboard || return 1
  ui_commit=$(git -C "$LIVE_DIR" rev-parse FETCH_HEAD) || return 1
  [ "$(git -C "$LIVE_DIR" show "$ui_commit:REVISION")" = "$TARGET" ] || return 1
  mkdir "$STAGE_DIR/ui" || return 1
  git -C "$LIVE_DIR" archive "$ui_commit" public | tar -x -C "$STAGE_DIR/ui" || return 1
  local ui="$STAGE_DIR/ui/public"
  test -z "$(find "$ui" -type l -print -quit)" &&
    grep -Fq "main.js?v=$TARGET" "$ui/index.html" &&
    grep -Fq "main.css?v=$TARGET" "$ui/index.html" &&
    test -s "$ui/main.css" && test -s "$ui/main.js" &&
    cp "$ui/main.js" "$STAGE_DIR/expected.js"
}
if ! stage_ui >>"$DEPLOY_LOG" 2>&1; then
  say "matching CI dashboard unavailable; live files unchanged"
  echo "RESULT=BUILD_FAIL sha=$TARGET prev=$PREV_SHA"; exit 2
fi
say "build gate PASSED"

# ------------------------------------------------------------------ 4. DRY_RUN stops here
if [ "$DRY_RUN" = "1" ]; then
  say "DRY_RUN: would now promote $TARGET to live. stopping before any cutover."
  rm -rf "$STAGE_DIR"
  echo "RESULT=DRYRUN_OK sha=$TARGET prev=$PREV_SHA"; exit 0
fi

# Install the isolated BLE worker before touching live application files.
# A versioned directory leaves the previous worker available on rollback.
if [ -f "$STAGE_DIR/lighting/requirements.txt" ]; then
  lighting_hash=$(sha256sum "$STAGE_DIR/lighting/requirements.txt" | cut -d' ' -f1)
  lighting_env="$LIVE_DIR/venv/lighting-$lighting_hash"
  if ! "$lighting_env/bin/python" -c 'import bleak, dbus_fast' 2>/dev/null; then
    python3 -m venv "$lighting_env" &&
      "$lighting_env/bin/python" -m pip install --disable-pip-version-check -r "$STAGE_DIR/lighting/requirements.txt" &&
      "$lighting_env/bin/python" -c 'import bleak, dbus_fast' || die "lighting environment unavailable"
  fi
fi

# ------------------------------------------------------------------ 5. PROMOTE
say "promoting $TARGET -> live (git archive overlay; preserves data/log/venv/untracked)"
git -C "$LIVE_DIR" archive "$TARGET" | tar -x -C "$LIVE_DIR" || die "promote overlay failed"
if [ "$REFRESH_VENV" = "1" ]; then
  ( cd "$LIVE_DIR" && pip install --extra-index-url https://www.piwheels.org/simple -r requirements.txt ) \
    || die "venv refresh failed"
  say "venv refreshed"
fi
# restore the Bluetooth capability the pip refresh can strip (same as install.sh/rebuild)
( cd "$LIVE_DIR" && find venv/ -name 'bluepy*-helper' -exec sudo setcap 'cap_net_raw,cap_net_admin+eip' {} \; ) 2>/dev/null || true

# Keep the old UI outside the staging tree so failed rollback evidence survives.
UI_BACKUP=$(mktemp -d "$LIVE_DIR/.ui-backup.XXXXXXXX")
mv "$LIVE_DIR/public" "$UI_BACKUP/public"
if ! mv "$STAGE_DIR/ui/public" "$LIVE_DIR/public"; then
  mv "$UI_BACKUP/public" "$LIVE_DIR/public"
  die "dashboard promotion failed"
fi
dashboard_healthy() {
  local base="http://127.0.0.1:${LIVE_PORT}"
  curl -fsS -m 10 "$base/" > "$STAGE_DIR/served.html" &&
    grep -Fq "main.js?v=$TARGET" "$STAGE_DIR/served.html" &&
    curl -fsS -m 20 "$base/main.js?v=$TARGET" | cmp -s "$STAGE_DIR/expected.js" -
}
say "restarting $SERVICE"
restarted=0
sudo systemctl restart "$SERVICE" && restarted=1

# ------------------------------------------------------------------ 6. verify health, else ROLLBACK
say "verifying live health on :$LIVE_PORT"
ok=0
deadline=$(( SECONDS + HEALTH_WAIT ))
while [ "$SECONDS" -lt "$deadline" ]; do
  if [ "$restarted" = 0 ]; then break; fi
  if live_healthy && dashboard_healthy; then ok=1; break; fi
  sleep "$HEALTH_RETRY"
done

if [ "$ok" = "1" ]; then
  echo "$TARGET" > "$LIVE_DIR/.deployed-revision.tmp"
  mv "$LIVE_DIR/.deployed-revision.tmp" "$LIVE_DIR/.deployed-revision"
  rm -rf "$UI_BACKUP"
  say "DEPLOY OK — live healthy on $TARGET"
  rm -rf "$STAGE_DIR"
  echo "RESULT=OK sha=$TARGET prev=$PREV_SHA"; exit 0
fi

say "post-promote health FAILED"
if [ "$ROLLBACK_ON_FAIL" = "1" ]; then
  say "auto-rolling back to $PREV_SHA"
  mv "$LIVE_DIR/public" "$STAGE_DIR/rejected-ui"
  mv "$UI_BACKUP/public" "$LIVE_DIR/public"
  rmdir "$UI_BACKUP"
  git -C "$LIVE_DIR" archive "$PREV_SHA" | tar -x -C "$LIVE_DIR" || die "rollback overlay failed"
  ( cd "$LIVE_DIR" && find venv/ -name 'bluepy*-helper' -exec sudo setcap 'cap_net_raw,cap_net_admin+eip' {} \; ) 2>/dev/null || true
  sudo systemctl restart "$SERVICE" || say "rollback restart failed — MANUAL INTERVENTION NEEDED"
  ok=0
  deadline=$(( SECONDS + HEALTH_WAIT ))
  while [ "$SECONDS" -lt "$deadline" ]; do live_healthy && ok=1 && break; sleep "$HEALTH_RETRY"; done
  rm -rf "$STAGE_DIR"
  if [ "$ok" = "1" ]; then
    say "ROLLBACK OK — live restored to $PREV_SHA"
    echo "RESULT=ROLLED_BACK sha=$TARGET restored=$PREV_SHA reason=health_after_promote"; exit 4
  fi
  say "ROLLBACK FAILED to restore health — MANUAL INTERVENTION NEEDED (live left on $PREV_SHA)"
  echo "RESULT=ROLLBACK_FAILED sha=$TARGET restored=$PREV_SHA"; exit 5
else
  echo "RESULT=FAILED_NO_ROLLBACK sha=$TARGET prev=$PREV_SHA reason=health_after_promote"; exit 3
fi
