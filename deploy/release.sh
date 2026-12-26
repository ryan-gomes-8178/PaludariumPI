#!/usr/bin/env bash
# Run as the existing TerrariumPI operator with a reviewed Actions package.
set -euo pipefail
umask 077
test "$(hostname)" = raspberrypi
grep -aq 'Raspberry Pi 4' /proc/device-tree/model
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS >/dev/null
target=$(cat REVISION)
test "$target" = "${1:?approved SHA required}"
[[ $target =~ ^[0-9a-f]{40}$ ]]
pkg=$PWD
live=$HOME/Desktop/TerrariumPI
cd "$live"
exec 9>"$HOME/.local/state/eden/core-deploy.lock"
flock -n 9
test "$(git branch --show-current)" = main
git diff --quiet --ignore-submodules=dirty
git diff --cached --quiet
test -z "$(find "$pkg/public" -type l -print -quit)"
test -s "$pkg/public/main.js"
test -s "$pkg/public/index.html"
prev=$(git rev-parse HEAD)
GIT_TERMINAL_PROMPT=0 git fetch --no-recurse-submodules origin main
git merge-base --is-ancestor "$prev" "$target"
git merge-base --is-ancestor "$target" origin/main
git diff --quiet "$prev" "$target" -- data migrations requirements.txt .gitmodules 3rdparty || { echo 'Separate schema, hardware or dependency review required'; exit 1; }
stage=$(mktemp -d "$HOME/.local/state/eden/core.XXXXXXXX")
git archive "$target" | tar -xf - -C "$stage"
(
 cd "$stage"
 mkdir -p log data
 "$live/venv/bin/python" -m compileall -q hardware terrarium*.py
 "$live/venv/bin/python" -m pytest -q tests
 "$live/venv/bin/python" -c 'import terrariumPI'
)
health(){
 systemctl is-active --quiet terrariumpi &&
 curl -fsS -m 6 http://127.0.0.1:8090/ | grep -q TerrariumPI &&
 curl -fsS -m 6 http://127.0.0.1:8090/api/relays/ | python3 -c 'import sys,json;assert json.load(sys.stdin)["data"]' &&
 curl -fsS -m 10 http://127.0.0.1:8090/main.js | cmp -s public/main.js -
}
health
if [ "${2:-}" = --check ]; then echo 'Staging checks passed'; exit 0; fi
if [ "$prev" = "$target" ]; then echo 'Already deployed'; exit 0; fi
test "$(git rev-parse origin/main)" = "$target"
test "$(df -B1 --output=avail . | tail -1)" -gt 2147483648
export XDG_RUNTIME_DIR=/run/user/$(id -u)
systemctl --user start eden-backup.service
cp -a "$pkg/public" "$stage/new-ui"
sed -i "s/main\.js\"/main.js?v=$target\"/g;s/main\.css\"/main.css?v=$target\"/g" "$stage/new-ui/index.html"
wait_ready(){
 for i in {1..60}; do if health 2>/dev/null; then return 0; fi; sleep 5; done
 return 1
}
echo "Rollback point $prev $stage"
rollback(){
 trap - ERR
 if [ -d "$stage/previous-ui" ]; then
  if [ -d public ]; then mv public "$stage/rejected-ui"; fi
  mv "$stage/previous-ui" public
 fi
 if [ "$(git rev-parse HEAD)" = "$target" ]; then
  git reset --keep "$prev" || { echo 'Manual recovery required'; exit 2; }
 fi
 sudo -n systemctl restart terrariumpi
 wait_ready || { echo 'Rollback unhealthy'; exit 2; }
 echo 'Previous release restored'; exit 1
}
trap rollback ERR
git merge --ff-only "$target"
mv public "$stage/previous-ui"
mv "$stage/new-ui" public
sudo -n systemctl restart terrariumpi
wait_ready
trap - ERR
echo "Healthy $target"