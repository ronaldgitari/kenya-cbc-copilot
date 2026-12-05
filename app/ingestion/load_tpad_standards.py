"""Loads the TPAD Teaching Standards reference data (Module 3) into the
tpad_standards / tpad_indicators tables defined in
app/db/migrations/006_tpad_module3_schema.sql.

Unlike the governance corpus (app/ingestion/load_governance_to_db.py), there
is no separate transcript file here: this is a small, fixed reference
dataset (5 standards, 25 indicators total), transcribed directly from the
source PDF and kept inline below, with its own page citation per row so the
provenance of every field stays auditable against the original.

SOURCE: "NEW-TPAD-TOOL.pdf" -- TSC's Annex 6, "Teacher Performance Appraisal
and Development Tool, Primary and Secondary Institutions". Confirmed current
and genuine (letterhead + Annex numbering; independently corroborated
against a second, separately-hosted copy on 2026-12-04 -- see
/areas/kenya-teacher-lms.md). Transcribed faithfully, including the real
duplication of Standard 2.0's indicators (i) and (ii) -- see
_STANDARDS below and migration 006's own note on why that's modelled, not
silently fixed.

IDEMPOTENCY: same upsert-by-natural-key pattern as load_governance_to_db.py
-- a standard is keyed by standard_number, an indicator by
(standard_id, ordinal) -- so re-running this script against an
already-loaded database updates rows in place rather than duplicating them.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

_SOURCE_DOCUMENT = "NEW-TPAD-TOOL.pdf"

# Each standard: (standard_number, title, indicator_weight, max_score, source_page, indicators)
# Each indicator: (ordinal, description, weight, duplicate_of_ordinal_or_None)
#
# max_score=None on Standard 5.0: the source page that would carry its
# "(Max N)" label was cut off in extraction. 5 indicators x Wt-5 would derive
# to 25 by the same pattern the other four standards show (indicators x
# weight), but that's an inference, not a transcription -- left as None
# rather than silently filled in. Confirm against the source PDF directly
# before relying on it.
_STANDARDS = [
    (
        "1.0", "Professional Knowledge and Practice", 3, 24, 2,
        [
            ("i", "Demonstrate mastery of the subject content and use appropriate instructional methods", 3, None),
            ("ii", "Undertake lesson observation at least once a term", 3, None),
            ("iii", "Utilize teaching/ learning resources effectively", 3, None),
            ("iv", "Prepare professional documents based on the current syllabus/designs", 3, None),
            ("v", "Ability to identify learners' capability and learning styles", 3, None),
            ("vi", "Ability to identify and nurture learners' talents", 3, None),
            ("vii", "Ability to access, retrieve and integrate ICT in teaching and learning", 3, None),
            ("viii", "Ability to carry out learner assessment, feedback and reporting on learners' learning", 3, None),
        ],
    ),
    (
        "2.0", "Comprehensive Learning Environment", 3, 12, 2,
        [
            ("i", "Ability to create child friendly school/class environment through planned activities to "
                  "demonstrate respect, equity, inclusion and moral values", 3, None),
            # GENUINE duplicate of (i), verbatim, in the source document itself -- confirmed by the user
            # 2026-12-04, not an extraction artifact. duplicate_of set to "i" below.
            ("ii", "Ability to create child friendly school/class environment through planned activities to "
                   "demonstrate respect, equity, inclusion and moral values", 3, "i"),
            ("iii", "Ability to ensure safety of learners", 3, None),
            ("iv", "Ability to manage learners conduct and behavior", 3, None),
        ],
    ),
    (
        "3.0", "Teacher Professional Development", 3, 9, 3,
        [
            ("i", "Prepare Self Professional Development Support Plan", 3, None),
            ("ii", "Identification of professional gaps", 3, None),
            ("iii", "Engage in continuous and relevant career growth and development activities", 3, None),
        ],
    ),
    (
        "4.0", "Teacher Conduct & Professionalism", 6, 30, 3,
        [
            ("i", "Ability to act in the best interest of the learner and maintain high standards of ethics and "
                  "professional requirements within and outside the institution", 6, None),
            ("ii", "Demonstrate knowledge on the legal requirements in education", 6, None),
            ("iii", "Comply with the professional requirements in teaching and learning", 6, None),
            ("iv", "Ability to observe punctuality in lesson attendance, performance of duty and preparation of "
                   "professional documents", 6, None),
            ("v", "Timely syllabus coverage and meeting of deadlines", 6, None),
        ],
    ),
    (
        "5.0", "Participation in Professional Learning Community", 5, None, 3,
        [
            ("i", "Join Professional Learning Community(PLC)", 5, None),
            ("ii", "Collaborate with colleagues and the broader professional learning community to support "
                   "teaching and learning", 5, None),
            ("iii", "Collaborate with parents/guardians and other stakeholders", 5, None),
            ("iv", "Establish linkages with the community", 5, None),
            ("v", "Participate in programs organized in collaboration with other educational bodies: KNEC, MOE, "
                  "KICD etc.", 5, None),
        ],
    ),
]


def _upsert_standard(cur, standard_number: str, title: str, indicator_weight: int,
                      max_score: int | None, source_page: int) -> str:
    cur.execute(
        """
        INSERT INTO tpad_standards (standard_number, title, indicator_weight, max_score,
                                     source_document, source_page)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (standard_number) DO UPDATE SET
            title = EXCLUDED.title,
            indicator_weight = EXCLUDED.indicator_weight,
            max_score = EXCLUDED.max_score,
            source_page = EXCLUDED.source_page
        RETURNING id
        """,
        (standard_number, title, indicator_weight, max_score, _SOURCE_DOCUMENT, source_page),
    )
    return cur.fetchone()[0]


def _upsert_indicator(cur, standard_id: str, ordinal: str, description: str, weight: int,
                       source_page: int, duplicate_of_id: str | None) -> str:
    cur.execute(
        """
        INSERT INTO tpad_indicators (standard_id, ordinal, description, weight, source_document,
                                      source_page, duplicate_of_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (standard_id, ordinal) DO UPDATE SET
            description = EXCLUDED.description,
            weight = EXCLUDED.weight,
            source_page = EXCLUDED.source_page,
            duplicate_of_id = EXCLUDED.duplicate_of_id
        RETURNING id
        """,
        (standard_id, ordinal, description, weight, _SOURCE_DOCUMENT, source_page, duplicate_of_id),
    )
    return cur.fetchone()[0]


def load_tpad_standards(cur) -> dict:
    """Loads _STANDARDS into the database. Returns a summary dict (counts),
    for the CLI to print -- mirrors load_governance_to_db.py's own return
    convention."""
    standards_loaded = 0
    indicators_loaded = 0

    for standard_number, title, indicator_weight, max_score, source_page, indicators in _STANDARDS:
        standard_id = _upsert_standard(cur, standard_number, title, indicator_weight, max_score, source_page)
        standards_loaded += 1

        # Two passes: first every non-duplicate indicator (so a duplicate's
        # target row is guaranteed to exist first), then duplicates, resolving
        # duplicate_of_ordinal -> the real id just inserted.
        ordinal_to_id: dict[str, str] = {}
        for ordinal, description, weight, duplicate_of_ordinal in indicators:
            if duplicate_of_ordinal is not None:
                continue
            ordinal_to_id[ordinal] = _upsert_indicator(
                cur, standard_id, ordinal, description, weight, source_page, duplicate_of_id=None,
            )
            indicators_loaded += 1

        for ordinal, description, weight, duplicate_of_ordinal in indicators:
            if duplicate_of_ordinal is None:
                continue
            duplicate_of_id = ordinal_to_id[duplicate_of_ordinal]
            ordinal_to_id[ordinal] = _upsert_indicator(
                cur, standard_id, ordinal, description, weight, source_page, duplicate_of_id=duplicate_of_id,
            )
            indicators_loaded += 1

    return {"standards_loaded": standards_loaded, "indicators_loaded": indicators_loaded}


if __name__ == "__main__":
    import psycopg

    from app.config import load_config

    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            summary = load_tpad_standards(cur)

    print(f"Standards loaded/updated: {summary['standards_loaded']}")
    print(f"Indicators loaded/updated: {summary['indicators_loaded']}")
    print("Verify with:")
    print("  SELECT standard_number, title, indicator_weight, max_score FROM tpad_standards ORDER BY standard_number;")
    print("  SELECT s.standard_number, i.ordinal, i.description, i.duplicate_of_id "
          "FROM tpad_indicators i JOIN tpad_standards s ON s.id = i.standard_id "
          "ORDER BY s.standard_number, i.ordinal;")
