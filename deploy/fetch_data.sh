#!/usr/bin/env bash
# Download the latest built database and model from the repo's "data-latest" release
# into deploy/data, so the next deploy ships real data.
set -euo pipefail
REPO="${REPO:-EMoon-03/Aviation-Safety-Explorer}"
BASE="https://github.com/$REPO/releases/download/data-latest"
cd "$(dirname "$0")/data"
curl -fsSL -o avsafe.db.gz "$BASE/avsafe.db.gz"
curl -fsSL -o models.tar.gz "$BASE/models.tar.gz"
gunzip -f avsafe.db.gz
rm -rf models && tar -xzf models.tar.gz && rm models.tar.gz
echo "Ready: $(du -h avsafe.db | cut -f1) database and models/ in $(pwd)"
