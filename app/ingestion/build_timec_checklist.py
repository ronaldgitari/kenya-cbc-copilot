"""Builds the TIMEC "first 90 days" onboarding checklist and writes it into
timec_checklists (001_initial_schema.sql) for one or more users.

The checklist's CONTENT is hand-curated below (it's a product decision about
what a new teacher most needs in their first 90 days, not something to parse
out of a regulation), but every citation_code in it is still verified against
the real, live regulatory_provisions / regulatory_schedules tables before
anything is written -- the same "never trust it until the DB confirms it"
discipline as everywhere else in this project. If any code below doesn't
resolve, this script refuses to write anything and tells you exactly which
code failed, rather than silently shipping a checklist with a dead citation.

Each citation was traced back to a real line in cort_transcript.md /
cce_transcript.md before being added here -- see the regulation numbers:
  - CORT-R19  Compliance with registration (must hold a Certificate of
              Registration before practicing)
  - CORT26-R20 Current (2026) registration eligibility rules -- NOT CORT-R20,
              which is the original 2015 text and is superseded
  - CORT-R22  Application for registration
  - CORT-R23 / CORT26-R4  Particulars for application for registration, and
              the 2026 amendment that partially updates it (a delta, not a
              full restatement -- see amend2026_transcript.md's own
              numbering-scheme note)
  - CORT-R60  Next-of-Kin (Form E under the Sixteenth Schedule)
  - CORT-SCH16  Sixteenth Schedule, Form E: Entry and Exit Report (also
              carries the Next-of-Kin/Dependants' Details continuation)
  - CORT-R59  Effective date of appointment
  - CORT-R61  Period of probation (permanent & pensionable: up to 6 months)
  - CORT-SCH12  Twelfth Schedule: Offer of Employment on Contractual Terms
              (3-month probation)
  - CORT-SCH17 / CORT-SCH18  Seventeenth/Eighteenth Schedule: Letter of
              Probationary Appointment / Application for Confirmation
  - CCE-R4   Compliance (every teacher's duty to follow the Code of Conduct)
  - CCE-R9   Duty to protect children
  - CCE-R22  Sexual relations with learners
  - CCE-R36  Declarations of income, assets and liabilities (30-day initial
              declaration)

DELIBERATELY NOT USED: the Fifteenth Schedule (CORT-SCH15). Its own transcript
line says its content was "cut off at page 70; to confirm in next batch" --
that confirmation never happened before this conversation was compacted, so
its content_summary in the DB is known-incomplete. Rather than cite a
schedule whose own record admits it's unfinished, this checklist leaves it out
entirely. Fixing that transcription gap is a separate follow-up task, not
something to silently route around here.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.retrieval.governance_retriever import get_provision_by_code, get_schedule_by_code

CHECKLIST = {
    "title": "TIMEC First 90 Days Checklist",
    "generated_from": "regulatory_provisions / regulatory_schedules "
                       "(CORT_2015, CCE_2015, CORT_AMEND_2026)",
    "sections": [
        {
            "section": "Registration",
            "items": [
                {
                    "task": "Confirm you hold, or have applied for, a Certificate of "
                            "Registration -- you may not practice as a teacher without one.",
                    "citation_codes": ["CORT-R19"],
                },
                {
                    "task": "Check which registration category and sub-category you're "
                            "eligible for under the CURRENT (2026) eligibility rules.",
                    "citation_codes": ["CORT26-R20"],
                    "note": "CORT-R20 is the original 2015 rule and is superseded -- do not "
                            "use it to determine eligibility.",
                },
                {
                    "task": "Submit your application for registration with the required "
                            "particulars.",
                    "citation_codes": ["CORT-R22", "CORT-R23", "CORT26-R4"],
                    "note": "CORT26-R4 only amends parts of CORT-R23's particulars list -- "
                            "it is not the full current text of Regulation 23.",
                },
            ],
        },
        {
            "section": "First Appointment Paperwork",
            "items": [
                {
                    "task": "Complete and submit your Next-of-Kin form (Form E) immediately "
                            "on accepting your appointment, and notify the Commission of any "
                            "later changes.",
                    "citation_codes": ["CORT-R60", "CORT-SCH16"],
                },
                {
                    "task": "Make sure your Head of Institution issues/files your Entry "
                            "Report so your effective date of appointment is correctly "
                            "recorded.",
                    "citation_codes": ["CORT-R59"],
                },
            ],
        },
        {
            "section": "Probation",
            "items": [
                {
                    "task": "If appointed on permanent and pensionable terms: your "
                            "probation is up to 6 months -- apply for confirmation at its "
                            "expiry.",
                    "citation_codes": ["CORT-R61", "CORT-SCH17", "CORT-SCH18"],
                },
                {
                    "task": "If appointed on contractual terms: your probation is 3 months "
                            "per your Offer of Employment on Contractual Terms.",
                    "citation_codes": ["CORT-SCH12"],
                },
            ],
        },
        {
            "section": "Code of Conduct Basics",
            "items": [
                {
                    "task": "Read the Code of Conduct and Ethics for Teachers -- every "
                            "teacher has a duty to comply with it.",
                    "citation_codes": ["CCE-R4"],
                },
                {
                    "task": "Understand your duty of care to protect learners from abuse, "
                            "neglect and harmful practices.",
                    "citation_codes": ["CCE-R9"],
                },
                {
                    "task": "Understand the absolute prohibition on any sexual activity, "
                            "request or favour involving a learner, regardless of consent.",
                    "citation_codes": ["CCE-R22"],
                },
                {
                    "task": "File your initial declaration of income, assets and "
                            "liabilities within 30 days of employment.",
                    "citation_codes": ["CCE-R36"],
                },
            ],
        },
    ],
}


def _all_citation_codes(checklist: dict) -> list[str]:
    codes: list[str] = []
    for section in checklist["sections"]:
        for item in section["items"]:
            codes.extend(item["citation_codes"])
    return codes


def verify_checklist_citations(cur, checklist: dict) -> list[str]:
    """Verifies every citation_code in `checklist` against the real DB.
    Returns the list of codes that DID NOT resolve (empty list = all good).
    Never trusts the hardcoded CHECKLIST dict's own comments -- re-checks
    live, every run."""
    bad: list[str] = []
    for code in _all_citation_codes(checklist):
        found = get_schedule_by_code(cur, code) if "-SCH" in code else get_provision_by_code(cur, code)
        if found is None:
            bad.append(code)
    return bad


def write_checklist_for_user(cur, user_id: str, checklist: dict) -> str:
    """Deletes any existing checklist row(s) for this user, then inserts one
    fresh row -- same delete-then-insert idempotency choice as
    load_governance_to_db.py's _refresh_passage, since timec_checklists has
    no natural unique key to upsert on."""
    cur.execute("DELETE FROM timec_checklists WHERE user_id = %s", (user_id,))
    cur.execute(
        "INSERT INTO timec_checklists (user_id, content) VALUES (%s, %s::jsonb) RETURNING id",
        (user_id, __import__("json").dumps(checklist)),
    )
    return cur.fetchone()[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Verify and write the TIMEC first-90-days checklist into timec_checklists."
    )
    parser.add_argument("--user-id", help="UUID of a single user to write the checklist for")
    parser.add_argument("--all-users", action="store_true",
                         help="Write the checklist for every row currently in users")
    parser.add_argument("--verify-only", action="store_true",
                         help="Only verify citation codes against the DB; write nothing")
    args = parser.parse_args()

    if not args.verify_only and not args.user_id and not args.all_users:
        raise SystemExit("Pass --user-id <uuid>, --all-users, or --verify-only.")

    import psycopg

    from app.config import load_config

    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            bad_codes = verify_checklist_citations(cur, CHECKLIST)
            if bad_codes:
                raise SystemExit(
                    f"Refusing to write: {len(bad_codes)} citation code(s) in the checklist do not "
                    f"resolve against the live DB: {bad_codes}. Fix the CHECKLIST content in this "
                    f"file (or the DB, if an earlier ingestion step is missing) before re-running."
                )
            print(f"All {len(_all_citation_codes(CHECKLIST))} citation codes verified OK.")

            if args.verify_only:
                raise SystemExit(0)

            if args.user_id:
                written_id = write_checklist_for_user(cur, args.user_id, CHECKLIST)
                print(f"Wrote checklist {written_id} for user {args.user_id}.")
            elif args.all_users:
                cur.execute("SELECT id, full_name FROM users ORDER BY created_at")
                users = cur.fetchall()
                for user_id, full_name in users:
                    written_id = write_checklist_for_user(cur, str(user_id), CHECKLIST)
                    print(f"Wrote checklist {written_id} for {full_name} ({user_id}).")
                print(f"Done: {len(users)} user(s).")
