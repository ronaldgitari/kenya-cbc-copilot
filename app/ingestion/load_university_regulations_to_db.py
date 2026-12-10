"""Loads the 2026 draft Universities (General) Regulations into the same
regulatory_* tables the TIMEC/CORT governance corpus already uses (see
load_governance_to_db.py's module docstring for the full schema rationale
-- "one schema, many instruments").

Unlike load_governance_to_db.py (which reads a hand-transcribed Markdown
file via governance_transcript_parser.py), this script reads the real PDF
directly via university_regulations_parser.py -- the PDF's text layer is
clean enough that no hand transcription step was needed for this
instrument. Both scripts converge on the exact same DB-writing step,
load_parsed_governance_corpus(), so the upsert/idempotency/citation-code
guarantees described there apply unchanged here.

CITATION CODE SCHEME (same convention as CORT; pick a code_prefix at the
command line, e.g. "UGR26"):
    Parts        -> "{prefix}-PART-{n}"   e.g. "UGR26-PART-II"  (or "-PART-1"
                     for Part I, which this document itself prints as an
                     arabic "1" -- the parser preserves whichever numeral
                     the source actually used per-Part, see its docstring)
    Regulations  -> "{prefix}-R{n}"        e.g. "UGR26-R61"
    Schedules    -> "{prefix}-SCH{ordinal}" e.g. "UGR26-SCH1"

KNOWN LIMITATION (deliberate, documented in university_regulations_parser.py
too): each Schedule's content_summary is a representative excerpt (first
~6000 characters), not a full structured parse -- the Second Schedule alone
is a ~100-page sub-document of its own. Consistent with how CORT's own
schedules are handled: coarse, never cited directly by citation_code for
schedule content beyond the excerpt captured.
"""
import argparse
import sys
from datetime import date
from pathlib import Path

from app.ingestion.load_governance_to_db import load_parsed_governance_corpus
from app.ingestion.university_regulations_parser import parse_university_regulations

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf_path", help="Path to the Universities (General) Regulations PDF")
    parser.add_argument("--short-name", required=True, help='e.g. "UGR_2026"')
    parser.add_argument("--full-title", required=True,
                         help='e.g. "Universities (General) Regulations, 2026"')
    parser.add_argument("--citation", required=True, help='e.g. "L.N. [draft, 2026]" or the final Legal Notice number')
    parser.add_argument("--kind", required=True, choices=["base", "code_of_conduct", "amendment"],
                         help='Use "base" for this instrument')
    parser.add_argument("--code-prefix", required=True, help='e.g. "UGR26"')
    parser.add_argument("--gazette-date", help="YYYY-MM-DD, optional (leave unset for an unpublished draft)")
    parser.add_argument("--notes", help="Free-text note stored on the instrument row "
                                         '(e.g. "Draft -- not yet gazetted" if loading before formal publication)')
    parser.add_argument("--dry-run", action="store_true",
                         help="Parse and print counts only; do not open a DB connection or write anything")
    args = parser.parse_args()

    if args.dry_run:
        provisions, schedules = parse_university_regulations(args.pdf_path, source_document=Path(args.pdf_path).name)
        print(f"[dry run] Would load {len(provisions)} regulations and {len(schedules)} schedules "
              f"from {args.pdf_path} under instrument short_name={args.short_name!r}, "
              f"code_prefix={args.code_prefix!r}. No DB connection opened, nothing written.")
        raise SystemExit(0)

    import psycopg

    from app.config import load_config

    config = load_config()
    gazette_date = date.fromisoformat(args.gazette_date) if args.gazette_date else None

    provisions, schedules = parse_university_regulations(args.pdf_path, source_document=Path(args.pdf_path).name)

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            summary = load_parsed_governance_corpus(
                cur,
                provisions=provisions,
                schedules=schedules,
                source_document=Path(args.pdf_path).name,
                short_name=args.short_name,
                full_title=args.full_title,
                citation=args.citation,
                instrument_kind=args.kind,
                code_prefix=args.code_prefix,
                gazette_date=gazette_date,
                amends_instrument_id=None,
                notes=args.notes,
            )

    print(f"Loaded instrument {args.short_name!r} (id={summary['instrument_id']}):")
    print(f"  Parts:       {summary['parts_loaded']}")
    print(f"  Regulations: {summary['regulations_loaded']} "
          f"({summary['superseded_regulations']} superseded)")
    print(f"  Schedules:   {summary['schedules_loaded']}")
