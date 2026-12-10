# Loading the real data

Both sources change their export formats from time to time. The column names
below are this project's defaults. If an ingest fails with "missing columns",
the error lists the columns it found; set the right names in `avsafe.toml`.

## NTSB aviation accident database

1. Download `avall.zip` (1982 to present, MS Access) from
   https://data.ntsb.gov/avdata/ and unzip it to get `avall.mdb`.
2. Install `mdbtools` with your package manager.
3. Export the four tables this project uses:

   ```bash
   mkdir -p data/ntsb
   for t in events narratives Findings aircraft; do
     mdb-export avall.mdb "$t" > "data/ntsb/$t.csv"
   done
   ```

   Run `mdb-tables avall.mdb` if a table name doesn't match.
4. `avsafe ingest ntsb data/ntsb`

The NTSB rebuilds `avall.zip` regularly. Re-export and re-run the same
command to pick up new and changed events; unchanged input is skipped.

| Field | Default column | Notes |
|---|---|---|
| Event id | `ev_id` | Links all tables |
| Date | `ev_date` | `mdb-export` writes `MM/DD/YY HH:MM:SS` |
| Narrative | `narr_accp`, falls back to `narr_accf` | Classifier input |
| Probable cause | `narr_cause` | Stored for search only |
| Finding | `finding_description` | Hyphen-separated hierarchy, source of labels |
| In probable cause | `Cm_inPC` | Only findings cited in the probable cause become labels |
| Aircraft | `acft_make`, `acft_model` | |

Narratives are only available for events from 1993 on, so older events with
no narrative are rejected by the quality check.

## NASA ASRS

1. Open ASRS Database Online (https://asrs.arc.nasa.gov/search/database.html)
   and run a search, e.g. by date range.
2. Export the results as CSV. Each download is capped at 10,000 records, so
   split large pulls by date range.
3. Run `avsafe ingest asrs FILE` once per file. Overlapping exports are safe
   because reports are keyed by ACN.

ASRS CSVs have a two-row header (a group row such as `Report 1` over a field
row such as `Narrative`). The parser joins them as `Report 1 | Narrative`.

| Field | Default column |
|---|---|
| Report id | `ACN` |
| Date | `Time \| Date` (`YYYYMM`) |
| Narrative | `Report 1 \| Narrative` |
| Synopsis | `Report 1 \| Synopsis` |
| Aircraft | `Aircraft 1 \| Make Model Name` |

Check these against your first real export.
