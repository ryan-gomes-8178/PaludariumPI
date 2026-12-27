#!/usr/bin/env bash
set -euo pipefail
deployer=$(realpath "$(dirname "$0")/pi-deploy.sh")
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
export LIVE_DIR="$root/live" STAGE_DIR="$root/stage" LOCK_FILE="$root/lock" HEALTH_WAIT=2 HEALTH_RETRY=1
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.org GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.org
git init -q -b main "$root/source"
cd "$root/source"
touch terrariumPI.py
git add terrariumPI.py
git commit -qm baseline
git clone -q . "$LIVE_DIR"
mkdir -p "$LIVE_DIR"/{public,data,venv}
touch "$LIVE_DIR/data/terrariumpi.db"
echo old > "$LIVE_DIR/public/main.js"
git commit --allow-empty -qm update
export DEPLOY_SHA=$(git rev-parse HEAD)
git remote add origin "$root/source"
# Fake only the expected origin URL check and service/HTTP calls.
git(){
  if [[ "${3:-}" == remote && "${4:-}" == get-url ]]; then
    echo https://github.com/ryan-gomes-8178/PaludariumPI.git
  else command git "$@"; fi
}
sudo(){ return 0; }
systemctl(){ return 0; }
curl(){
  if [[ "$*" == *main.js* ]]; then echo "$response"; else echo "main.js?v=$DEPLOY_SHA"; fi
}
export -f git sudo systemctl curl
export response=stale
run(){
  local code=0
  bash "$deployer" >"$root/result" || code=$?
  tail -1 "$root/result"
  test "$code" = "$1"
}
run 2
grep -qx old "$LIVE_DIR/public/main.js"
mkdir -p candidate/public
echo "$DEPLOY_SHA" >candidate/REVISION
echo new >candidate/public/main.js
echo css >candidate/public/main.css
echo "main.js?v=$DEPLOY_SHA main.css?v=$DEPLOY_SHA" >candidate/public/index.html
(
  export GIT_INDEX_FILE="$root/dashboard.index"
  git --work-tree="$PWD/candidate" add -f -- public REVISION
  git branch pi-dashboard "$(git commit-tree "$(git write-tree)" -m dashboard)"
)
run 4
grep -qx old "$LIVE_DIR/public/main.js"
export response=new
run 0
grep -qx new "$LIVE_DIR/public/main.js"
grep -qx "$DEPLOY_SHA" "$LIVE_DIR/.deployed-revision"
