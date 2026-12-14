#!/bin/sh
# Container entrypoint.
# 1. Use the database baked into the image, if there is one.
# 2. Otherwise download the latest published build (AVSAFE_DATA_URL, on by default).
#    This is how free hosts that build straight from GitHub get the real data.
# 3. If that fails too, build synthetic demo data and show a demo banner.
set -e

if [ ! -f "$AVSAFE_DB" ] && [ "${AVSAFE_DATA_URL:-default}" != "none" ]; then
  echo "No database at $AVSAFE_DB; downloading the latest data build."
  if [ "${AVSAFE_DATA_URL:-default}" = "default" ]; then
    avsafe --db "$AVSAFE_DB" fetch-data --model-dir "$AVSAFE_MODEL_DIR" || echo "Download failed."
  else
    avsafe --db "$AVSAFE_DB" fetch-data --model-dir "$AVSAFE_MODEL_DIR" --url "$AVSAFE_DATA_URL" \
      || echo "Download failed."
  fi
fi

if [ ! -f "$AVSAFE_DB" ]; then
  echo "Still no database; building demo data (the site will show a demo banner)."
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
