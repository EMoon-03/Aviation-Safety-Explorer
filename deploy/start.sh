#!/bin/sh
# Container entrypoint. Uses the real database if one was baked into the image;
# otherwise builds a synthetic demo database so the site still runs (with a banner).
set -e

if [ ! -f "$AVSAFE_DB" ]; then
  echo "No database at $AVSAFE_DB; building demo data (the site will show a demo banner)."
  DEMO_DIR=/tmp/avsafe-demo
  mkdir -p "$DEMO_DIR"
  cd "$DEMO_DIR"
  avsafe demo-data data
  export AVSAFE_DB="$DEMO_DIR/avsafe.db"
  export AVSAFE_MODEL_DIR="$DEMO_DIR/models"
  avsafe --db "$AVSAFE_DB" ingest ntsb data/ntsb
  avsafe --db "$AVSAFE_DB" ingest asrs data/asrs/asrs_export.csv
  avsafe --db "$AVSAFE_DB" train
  avsafe --db "$AVSAFE_DB" predict
  export AVSAFE_DEMO=1
fi

exec uvicorn avsafe.api:app --host 0.0.0.0 --port "${PORT:-8080}" --workers 1 --proxy-headers
