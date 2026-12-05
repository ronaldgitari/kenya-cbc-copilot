#!/usr/bin/env bash
# Ingests every known SBA scoring guide in one pass.
#
# Safe to re-run any time, including after a new document is added below:
# load_sba_to_db.py (fixed 2026-12-03) is idempotent now -- re-running it
# on a document already loaded matches the existing rubric set/criteria/
# mark-band rows instead of duplicating them (see that file's and
# 006_add_sba_mark_bands_dedup.sql's docstrings for the real duplicate
# data this fixed). Nothing here exports POSTGRES_DSN manually --
# app.config.load_config() already reads .env on its own, and a stale
# manually-exported shell variable is exactly what caused the earlier
# "could not translate host name" confusion (it shadowed a corrected
# .env). Run `unset POSTGRES_DSN` first if your shell still has one set
# from troubleshooting.
#
# Add a new document by adding one line to SBA_DOCS below: the pdf path,
# the SAME plain subject name used for curriculum ingestion (not a
# "... Scoring Guide" suffixed name), and the grade. Order doesn't matter.
set -euo pipefail
cd "$(dirname "$0")/.."  # repo root, assuming this script lives in scripts/

# path|learning area|grade
SBA_DOCS=(
  "documents/Grade_8_English_Scoring_Guide.pdf|English|8"
  "documents/Grade_8_Kiswahili_Scoring_Guide.pdf|Kiswahili|8"
  "documents/Grade_8_Social_Studies_Scoring_Guide.pdf|Social Studies|8"
  "documents/Grade_8_Mathematics_Scoring_Guide_for_VI.pdf|Mathematics|8"
  "documents/Grade_8_Pre_Technical_Studies_Scoring_Guide.pdf|Pre-Technical Studies|8"
)

echo "=== Ingesting ${#SBA_DOCS[@]} SBA scoring guide(s) ==="
for entry in "${SBA_DOCS[@]}"; do
  IFS='|' read -r doc subject grade <<< "$entry"
  echo
  echo "--- $doc ($subject, Grade $grade) ---"
  if [[ ! -f "$doc" ]]; then
    echo "SKIPPED -- file not found at $doc"
    continue
  fi
  python3 -m app.ingestion.load_sba_to_db "$doc" "$subject" "$grade"
done

echo
echo "=== Done ==="
echo "Note: Mathematics (for VI) and Pre-Technical Studies are known, as of"
echo "2026-12-03, to parse to 0 rubric sets -- a document shape not yet"
echo "diagnosed (same situation Social Studies was in before strand-based"
echo "support was added). That's expected until each is investigated with"
echo "a page-text dump, not a failure of this script."
