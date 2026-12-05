#!/usr/bin/env bash
# Dry-run pdf_parser.py against every un-ingested document, printing just
# the entry/flag counts so you can see at a glance which need review
# before loading any of them. Run from the project root
# (~/kenya_cbc_copilot).
set -u

declare -A DOCS=(
  ["documents/English-Grade-8-Design-Formatted-April-2024.pdf"]="English|8"
  ["documents/FG9-Creative-Arts-Sports-26-6-2024.pdf"]="Creative Arts and Sports|9"
  ["documents/GRADE 8 CREATIVE ARTS & SPORTS.pdf"]="Creative Arts and Sports|8"
  ["documents/GRADE-9-PRE-TECHNICAL-STUDIES.pdf"]="Pre-Technical Studies|9"
  ["documents/GRADE.7.CRE_.pdf"]="Christian Religious Education|7"
  ["documents/GRADE.7.MATHEMATICS.pdf"]="Mathematics|7"
  ["documents/GRADE.9.CRE_.pdf"]="Christian Religious Education|9"
  ["documents/GRADE.9.ENGLISH.pdf"]="English|9"
  ["documents/GRADE.9.INTEGRATED.SCIENCE.pdf"]="Integrated Science|9"
  ["documents/GRADE.9.MATHEMATICS.pdf"]="Mathematics|9"
  ["documents/Kiswahili-Grade-7-.pdf"]="Kiswahili|7"
)

for doc in "${!DOCS[@]}"; do
  IFS='|' read -r area grade <<< "${DOCS[$doc]}"
  printf '=== %-55s (%s, Grade %s) ===\n' "$doc" "$area" "$grade"
  if [ ! -f "$doc" ]; then
    echo "  !! FILE NOT FOUND -- check the exact name/path"
    echo
    continue
  fi
  python3 -m app.ingestion.pdf_parser "$doc" "$area" "$grade" 2>&1 \
    | grep -E "Extracted|NEEDS REVIEW|Missing dependency|Traceback|Error"
  echo
done
