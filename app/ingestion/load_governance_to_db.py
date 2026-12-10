"""Loads parsed governance-corpus rows (see governance_transcript_parser.py)
into the regulatory_* tables defined in
app/db/migrations/003_timec_governance_schema.sql.

Mirrors app/ingestion/load_to_db.py's pattern for Module 2: every node is
keyed by its REAL citation code (never a random UUID), so the exact-match
grounding guarantee holds the same way curriculum_hierarchy's does; a cache
dict avoids re-querying a part/instrument row already created in this run;
psycopg connections are opened in autocommit mode.

ONE SCRIPT, MANY INSTRUMENTS: this file doesn't hardcode "CORT" anywhere.
The caller supplies the instrument's metadata and a short `code_prefix`
(e.g. "CORT", "CCE", "CORT26") on the command line, so the same script loads
the base Code of Regulations for Teachers, the Code of Conduct and Ethics,
and the 2026 Amendment once each has its own transcript -- see this
project's TIMEC build notes for why those two don't exist yet.

CITATION CODE SCHEME (the grounding key every table's UNIQUE citation_code
column holds):
    Parts        -> "{prefix}-PART-{roman}"        e.g. "CORT-PART-XI"
    Regulations  -> "{prefix}-R{n}"                 e.g. "CORT-R61"
    Schedules    -> "{prefix}-SCH{n}"               e.g. "CORT-SCH48"
                    (an Eleventh (a)/(b)-style split schedule gets a letter
                     suffix: "CORT-SCH11A", "CORT-SCH11B")

REG 20 / 2026 AMENDMENT: the base transcript already marks Regulation 20 as
`status='superseded'` with a supersession_note (parsed straight off the
transcript's own "[SUPERSEDED ...]" bracket -- see the parser's docstring).
This script sets that flag and note on the base row, but it does NOT set
`superseded_by_provision_id`, because the 2026 amendment instrument's own
replacement-Reg-20 row doesn't exist in any database yet (its transcript
hasn't been written -- see the project's pending-tasks notes). Wiring that
pointer is a one-line follow-up UPDATE once the amendment is loaded:

    UPDATE regulatory_provisions SET superseded_by_provision_id = <new id>
    WHERE citation_code = 'CORT-R20';

IDEMPOTENCY: every INSERT here is an upsert keyed on citation_code (or, for
instruments, short_name) via ON CONFLICT ... DO UPDATE, so re-running this
script against an already-loaded transcript updates rows in place instead
of erroring or duplicating them. regulatory_passages has no natural unique
key (it's just embedded chunks for semantic search, never cited directly),
so this script instead DELETEs a provision's (or, since migration 004,
schedule's) old passages before inserting its fresh one, each run -- an
explicit choice, not an oversight: duplicate passages would silently skew
search_passages() rankings over repeated runs.

SCHEDULES ARE NOW EMBEDDED TOO (migration 004, added 2026-12-04): a real
question in live use ("what's my probation period on contract?") came back
honestly ungrounded because the real answer lives in a schedule
(CORT-SCH12), and schedules were never embedded at all -- only reachable by
exact citation_code or a single-keyword ILIKE, never by the semantic search
a free-form question actually needs. Each schedule's content_summary is now
embedded the same way a regulation's full_text is, via the same
_refresh_passage() helper, keyed by schedule_id instead of provision_id.
"""
import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# psycopg and the embedder are imported lazily (inside __main__, after the
# --dry-run check) rather than at module load time: --dry-run is meant to
# work in an environment with no DB driver installed and no local Postgres
# reachable at all (e.g. this project's cloud dev session), to let the
# parser+citation-code logic be sanity-checked before handing the real
# ingestion run to the user's own machine.
from app.ingestion.governance_transcript_parser import ProvisionRow, ScheduleRow, parse_transcript

# Ordinal words exactly as the transcript convention writes them (see
# governance_transcript_parser.py's docstring), index 0 == "FIRST" == 1,
# ... index 49 == "FIFTIETH" == 50. Confirmed against the real, fully
# transcribed CORT schedule headers (First through Fiftieth, no gaps) --
# this list is deliberately NOT generated algorithmically from an
# English-ordinal library: a wrong auto-generated word (off-by-one in
# "twenty-first" vs "twenty first" spacing, etc.) would silently produce a
# wrong citation_code, which is exactly the failure mode this whole project
# avoids by construction.
_ORDINAL_WORDS = [
    "FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH", "EIGHTH", "NINTH", "TENTH",
    "ELEVENTH", "TWELFTH", "THIRTEENTH", "FOURTEENTH", "FIFTEENTH", "SIXTEENTH", "SEVENTEENTH",
    "EIGHTEENTH", "NINETEENTH", "TWENTIETH",
    "TWENTY FIRST", "TWENTY SECOND", "TWENTY THIRD", "TWENTY FOURTH", "TWENTY FIFTH",
    "TWENTY SIXTH", "TWENTY SEVENTH", "TWENTY EIGHTH", "TWENTY NINTH", "THIRTIETH",
    "THIRTY FIRST", "THIRTY SECOND", "THIRTY THIRD", "THIRTY FOURTH", "THIRTY FIFTH",
    "THIRTY SIXTH", "THIRTY SEVENTH", "THIRTY EIGHTH", "THIRTY NINTH", "FORTIETH",
    "FORTY FIRST", "FORTY SECOND", "FORTY THIRD", "FORTY FOURTH", "FORTY FIFTH",
    "FORTY SIXTH", "FORTY SEVENTH", "FORTY EIGHTH", "FORTY NINTH", "FIFTIETH",
]


def _ordinal_to_code_suffix(ordinal: str) -> str:
    """'TWENTY FOURTH' -> '24'; 'ELEVENTH (a)' -> '11A'; 'ELEVENTH (b)' -> '11B'.

    Raises on anything not recognized, rather than guessing -- see module
    docstring on why a wrong auto-derived number here is worse than a loud
    failure.
    """
    raw = " ".join(ordinal.strip().upper().split())
    letter_suffix = ""
    for paren, letter in ((" (A)", "A"), ("(A)", "A"), (" (B)", "B"), ("(B)", "B")):
        if raw.endswith(paren):
            raw = raw[: -len(paren)].strip()
            letter_suffix = letter
            break
    try:
        idx = _ORDINAL_WORDS.index(raw)
    except ValueError:
        raise ValueError(
            f"Unrecognized schedule ordinal word {ordinal!r} (normalized: {raw!r}). "
            f"Add it to _ORDINAL_WORDS in load_governance_to_db.py rather than guessing a "
            f"number -- a wrong number here breaks the citation_code grounding guarantee."
        )
    return f"{idx + 1}{letter_suffix}"


def _get_or_create_instrument(
    cur,
    *,
    short_name: str,
    full_title: str,
    citation: str,
    instrument_kind: str,
    source_document: str,
    gazette_date: date | None = None,
    amends_instrument_id: str | None = None,
    notes: str | None = None,
) -> str:
    cur.execute(
        """INSERT INTO regulatory_instruments
               (short_name, full_title, citation, instrument_kind, source_document,
                gazette_date, amends_instrument_id, notes)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (short_name) DO UPDATE SET
               full_title = EXCLUDED.full_title,
               citation = EXCLUDED.citation,
               instrument_kind = EXCLUDED.instrument_kind,
               source_document = EXCLUDED.source_document,
               gazette_date = EXCLUDED.gazette_date,
               amends_instrument_id = EXCLUDED.amends_instrument_id,
               notes = EXCLUDED.notes
           RETURNING id""",
        (short_name, full_title, citation, instrument_kind, source_document,
         gazette_date, amends_instrument_id, notes),
    )
    return cur.fetchone()[0]


def _upsert_part(
    cur, *, instrument_id: str, code_prefix: str, part_number: str, part_title: str, source_document: str
) -> str:
    citation_code = f"{code_prefix}-PART-{part_number}"
    cur.execute(
        """INSERT INTO regulatory_provisions
               (instrument_id, node_type, part_number, part_title, full_text, citation_code, source_document)
           VALUES (%s, 'part', %s, %s, %s, %s, %s)
           ON CONFLICT (citation_code) DO UPDATE SET
               part_title = EXCLUDED.part_title,
               full_text = EXCLUDED.full_text
           RETURNING id""",
        (instrument_id, part_number, part_title, part_title, citation_code, source_document),
    )
    return cur.fetchone()[0]


def _upsert_regulation(
    cur, *, instrument_id: str, code_prefix: str, part_id: str, row: ProvisionRow
) -> str:
    citation_code = f"{code_prefix}-R{row.regulation_number}"
    cur.execute(
        """INSERT INTO regulatory_provisions
               (instrument_id, node_type, parent_id, part_number, part_title, regulation_number,
                margin_title, full_text, citation_code, status, supersession_note, source_document)
           VALUES (%s, 'regulation', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (citation_code) DO UPDATE SET
               margin_title = EXCLUDED.margin_title,
               full_text = EXCLUDED.full_text,
               status = EXCLUDED.status,
               supersession_note = EXCLUDED.supersession_note
           RETURNING id""",
        (instrument_id, part_id, row.part_number, row.part_title, row.regulation_number,
         row.margin_title, row.full_text, citation_code, row.status, row.supersession_note,
         row.source_document),
    )
    return cur.fetchone()[0]


def _refresh_passage(cur, *, passage_text: str, source_document: str,
                      provision_id: str | None = None, schedule_id: str | None = None) -> None:
    """Deletes any passages already stored for this provision OR schedule
    (exactly one of the two must be given -- same CHECK constraint migration
    004 added to the table itself), then embeds and inserts one fresh
    passage -- see module docstring's IDEMPOTENCY note on why this is a
    delete-then-insert rather than an upsert.

    Schedule-origin passages exist because of a real retrieval gap found in
    live use (see migration 004's own note): a question whose real answer
    lives in a schedule -- not a regulation -- used to be unreachable by
    semantic search entirely. Embedding schedule content_summary here, the
    same way regulation full_text already was, closes that gap."""
    from app.ingestion.embedder import embed  # lazy -- see import note near top of file

    if (provision_id is None) == (schedule_id is None):
        raise ValueError("_refresh_passage requires exactly one of provision_id/schedule_id")

    if provision_id is not None:
        cur.execute("DELETE FROM regulatory_passages WHERE provision_id = %s", (provision_id,))
    else:
        cur.execute("DELETE FROM regulatory_passages WHERE schedule_id = %s", (schedule_id,))

    vector = embed([passage_text])[0]
    cur.execute(
        """INSERT INTO regulatory_passages (provision_id, schedule_id, passage_text, embedding, source_document)
           VALUES (%s, %s, %s, %s::vector, %s)""",
        (provision_id, schedule_id, passage_text, str(vector), source_document),
    )


def _upsert_schedule(cur, *, instrument_id: str, code_prefix: str, row: ScheduleRow) -> str:
    citation_code = f"{code_prefix}-SCH{_ordinal_to_code_suffix(row.ordinal)}"
    cur.execute(
        """INSERT INTO regulatory_schedules
               (instrument_id, schedule_ordinal, header_regulation_ref,
                body_text_regulation_refs, content_summary, citation_code, source_document)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (citation_code) DO UPDATE SET
               header_regulation_ref = EXCLUDED.header_regulation_ref,
               body_text_regulation_refs = EXCLUDED.body_text_regulation_refs,
               content_summary = EXCLUDED.content_summary
           RETURNING id""",
        (instrument_id, row.ordinal, row.header_regulation_ref,
         [str(n) for n in row.body_text_regulation_refs], row.content_summary,
         citation_code, row.source_document),
    )
    return cur.fetchone()[0]


def load_parsed_governance_corpus(
    cur,
    *,
    provisions: list,
    schedules: list,
    source_document: str,
    short_name: str,
    full_title: str,
    citation: str,
    instrument_kind: str,
    code_prefix: str,
    gazette_date: date | None = None,
    amends_instrument_id: str | None = None,
    notes: str | None = None,
) -> dict:
    """The actual DB-writing loop, taking ALREADY-PARSED rows rather than a
    transcript path -- pulled out of load_governance_corpus() (2026-12-10)
    so a different parser (e.g. one reading a clean-text PDF directly,
    rather than a hand-transcribed Markdown file) can reuse this same
    idempotent loading logic instead of duplicating it. See
    load_governance_corpus() below for the Markdown-transcript case; a PDF-
    based parser calls this function directly with its own ProvisionRow/
    ScheduleRow lists (same dataclasses governance_transcript_parser.py
    defines -- import them rather than redefining)."""
    instrument_id = _get_or_create_instrument(
        cur, short_name=short_name, full_title=full_title, citation=citation,
        instrument_kind=instrument_kind, source_document=source_document,
        gazette_date=gazette_date, amends_instrument_id=amends_instrument_id, notes=notes,
    )

    part_ids: dict[str, str] = {}
    reg_count = 0
    superseded_count = 0
    for row in provisions:
        if row.part_number not in part_ids:
            part_ids[row.part_number] = _upsert_part(
                cur, instrument_id=instrument_id, code_prefix=code_prefix,
                part_number=row.part_number, part_title=row.part_title,
                source_document=row.source_document,
            )
        provision_id = _upsert_regulation(
            cur, instrument_id=instrument_id, code_prefix=code_prefix,
            part_id=part_ids[row.part_number], row=row,
        )
        _refresh_passage(
            cur, provision_id=provision_id,
            passage_text=f"{row.margin_title}. {row.full_text}",
            source_document=row.source_document,
        )
        reg_count += 1
        if row.status == "superseded":
            superseded_count += 1

    sched_count = 0
    for srow in schedules:
        schedule_id = _upsert_schedule(cur, instrument_id=instrument_id, code_prefix=code_prefix, row=srow)
        _refresh_passage(
            cur, schedule_id=schedule_id,
            passage_text=f"{srow.ordinal} Schedule. {srow.content_summary}",
            source_document=srow.source_document,
        )
        sched_count += 1

    return {
        "instrument_id": instrument_id,
        "parts_loaded": len(part_ids),
        "regulations_loaded": reg_count,
        "superseded_regulations": superseded_count,
        "schedules_loaded": sched_count,
    }


def load_governance_corpus(
    cur,
    *,
    transcript_path: str | Path,
    short_name: str,
    full_title: str,
    citation: str,
    instrument_kind: str,
    code_prefix: str,
    gazette_date: date | None = None,
    amends_instrument_id: str | None = None,
    notes: str | None = None,
) -> dict:
    """Parses `transcript_path` (a hand-transcribed Markdown file -- see
    governance_transcript_parser.py's docstring for why) and loads every
    row into the DB via load_parsed_governance_corpus() above. Returns a
    small summary dict (counts + the instrument_id) for the CLI to print --
    deliberately not just "done", since a silent partial load here is the
    same failure mode this project has avoided at every other stage."""
    source_document = Path(transcript_path).name
    provisions, schedules = parse_transcript(transcript_path, source_document=source_document)
    return load_parsed_governance_corpus(
        cur, provisions=provisions, schedules=schedules, source_document=source_document,
        short_name=short_name, full_title=full_title, citation=citation,
        instrument_kind=instrument_kind, code_prefix=code_prefix, gazette_date=gazette_date,
        amends_instrument_id=amends_instrument_id, notes=notes,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Load a parsed governance transcript into regulatory_instruments / "
                     "regulatory_provisions / regulatory_passages / regulatory_schedules."
    )
    parser.add_argument("transcript_path", help="Path to a transcript .md file (e.g. cort_transcript.md)")
    parser.add_argument("--short-name", required=True, help='e.g. "CORT_2015"')
    parser.add_argument("--full-title", required=True,
                         help='e.g. "Code of Regulations for Teachers, 2015"')
    parser.add_argument("--citation", required=True, help='e.g. "L.N. 196/2015"')
    parser.add_argument("--kind", required=True, choices=["base", "code_of_conduct", "amendment"])
    parser.add_argument("--code-prefix", required=True, help='e.g. "CORT", "CCE", "CORT26"')
    parser.add_argument("--gazette-date", help="YYYY-MM-DD, optional")
    parser.add_argument("--amends-short-name", help="short_name of the base instrument this one amends "
                                                      "(amendment instruments only; looked up, not created)")
    parser.add_argument("--notes", help="Free-text note stored on the instrument row")
    parser.add_argument("--dry-run", action="store_true",
                         help="Parse and print counts only; do not open a DB connection or write anything")
    args = parser.parse_args()

    if args.dry_run:
        provisions, schedules = parse_transcript(args.transcript_path, source_document=Path(args.transcript_path).name)
        print(f"[dry run] Would load {len(provisions)} regulations and {len(schedules)} schedules "
              f"from {args.transcript_path} under instrument short_name={args.short_name!r}, "
              f"code_prefix={args.code_prefix!r}. No DB connection opened, nothing written.")
        raise SystemExit(0)

    import psycopg

    from app.config import load_config

    config = load_config()
    gazette_date = date.fromisoformat(args.gazette_date) if args.gazette_date else None

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            amends_instrument_id = None
            if args.amends_short_name:
                cur.execute("SELECT id FROM regulatory_instruments WHERE short_name = %s", (args.amends_short_name,))
                row = cur.fetchone()
                if row is None:
                    raise SystemExit(
                        f"--amends-short-name {args.amends_short_name!r} not found in regulatory_instruments -- "
                        f"load that base instrument first."
                    )
                amends_instrument_id = row[0]

            summary = load_governance_corpus(
                cur,
                transcript_path=args.transcript_path,
                short_name=args.short_name,
                full_title=args.full_title,
                citation=args.citation,
                instrument_kind=args.kind,
                code_prefix=args.code_prefix,
                gazette_date=gazette_date,
                amends_instrument_id=amends_instrument_id,
                notes=args.notes,
            )

    print(f"Loaded instrument {args.short_name!r} (id={summary['instrument_id']}):")
    print(f"  Parts:       {summary['parts_loaded']}")
    print(f"  Regulations: {summary['regulations_loaded']} "
          f"({summary['superseded_regulations']} superseded)")
    print(f"  Schedules:   {summary['schedules_loaded']}")
