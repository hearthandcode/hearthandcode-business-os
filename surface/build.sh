#!/usr/bin/env bash
# Build the business desk and install the static bundle into the projections root.
#   - 5290 (hearthandcode-projections) serves ~/.cache/hearthandcode/projections/business/
#   - the API runs at 127.0.0.1:5292 (python3 tools/biz_surface.py)
set -euo pipefail
cd "$(dirname "$0")"
bun install
bun build ./src/main.jsx --outdir ./dist --minify --target browser
bun build ./src/os.jsx --outdir ./dist --minify --target browser
cp index.html ./dist/index.html
cp os.html ./dist/os.html
dest="${HOME}/.cache/hearthandcode/projections/business"
mkdir -p "$dest"
cp ./dist/index.html ./dist/main.js ./dist/main.css ./dist/os.html ./dist/os.js ./dist/os.css "$dest/"
echo "business desk built → $dest  (http://127.0.0.1:5290/business/)"
