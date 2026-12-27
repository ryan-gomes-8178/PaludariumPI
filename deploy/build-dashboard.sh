#!/usr/bin/env bash
# Run only in an isolated checkout or the Pi's disposable archive directory.
set -euo pipefail
cd "${1:?expected staging directory}"
revision=${2:?expected commit}
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
npm ci --legacy-peer-deps --no-audit --no-fund --prefer-offline
bash gui/patch.sh
npm run build

# A Git archive has no HEAD. Give Safari a fresh URL for each release.
sed -i -E "s@(main\.(js|css))\"@\1?v=$revision\"@g" public/index.html
for asset in main.js main.css; do
  test -s "public/$asset"
  grep -Fq "$asset?v=$revision\"" public/index.html
done
# Check the actual alternatives served to browsers, including Safari.
node <<'JS'
const fs = require('node:fs');
const zlib = require('node:zlib');
for (const name of ['public/main.js', 'public/main.css']) {
  const raw = fs.readFileSync(name);
  for (const [suffix, decode] of [['.gz', zlib.gunzipSync], ['.br', zlib.brotliDecompressSync]]) {
    if (!decode(fs.readFileSync(name + suffix)).equals(raw)) throw new Error('Stale ' + name + suffix);
  }
}
JS
