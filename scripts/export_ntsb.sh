#!/usr/bin/env bash
# Export the four NTSB tables this project uses from avall.mdb to CSV.
#   scripts/export_ntsb.sh path/to/avall.mdb out_dir
# Needs mdbtools. Table names are matched case-insensitively.
set -euo pipefail
MDB="$1"
OUT="$2"
mkdir -p "$OUT"
mdb-tables -1 "$MDB" > "$OUT/tables.txt"
for want in events narratives Findings aircraft; do
  actual=$(grep -ix "$want" "$OUT/tables.txt" | head -1 || true)
  if [ -z "$actual" ]; then
    echo "Table '$want' not found in $MDB. Tables are:" >&2
    cat "$OUT/tables.txt" >&2
    exit 1
  fi
  # ISO dates so parsing doesn't depend on mdbtools' default format.
  mdb-export -D '%Y-%m-%d' "$MDB" "$actual" > "$OUT/$want.csv"
  echo "exported $actual ($(du -h "$OUT/$want.csv" | cut -f1))"
done
