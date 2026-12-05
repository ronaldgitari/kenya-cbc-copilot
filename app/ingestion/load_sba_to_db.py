"""Loads parsed SBA RubricSet objects (sba_parser.py) into
sba_rubric_sets / sba_rubric_criteria / sba_rubric_mark_bands
(schema: 003_add_sba_tables.sql + 005_add_sba_strand_support.sql +
006_add_sba_mark_bands_dedup.sql).

Citation code scheme (see grounding_gate.py's _SBA_CITATION_RE and
app.retrieval.sba_retriever.get_sba_criterion_by_code -- the exact-match
grounding primitive for these codes, same role get_node_by_code() plays
for KICD codes) -- TWO forms, one per RubricSet.organization_type:

    task:   SBA-G{grade}-{learning_area abbrev}-T{task_number}-{CRITERION-SLUG}
            e.g. "SBA-G8-ENG-T1-COMMUNICATION"

    strand: SBA-G{grade}-{learning_area abbrev}-STRAND-{CRITERION-SLUG}
            e.g. "SBA-G8-SST-STRAND-PEOPLE-AND-RELATIONSHIPS"

Reuses _abbrev() from load_to_db.py so an SBA code's subject abbreviation
always matches the corresponding KICD curriculum code's (e.g. both use
"ENG" for English) -- pass the SAME plain subject name to both
(`"English"`, not `"English scoring guide"`).

IDEMPOTENCY (fixed 2026-12-03, after real duplicate data was found):
every insert in this module now checks for an existing row before/instead
of blindly inserting, so running this script again on a document already
loaded is a safe no-op rather than a duplicate -- see
_get_or_create_rubric_set()'s docstring for how a set's natural key works
(including the NULL-safe handling a strand-based set's absent task_number
needs), and 006_add_sba_mark_bands_dedup.sql for the mark-bands side.
`load_rubric_sets()`'s returned stats dict now distinguishes an actual
creation from a matched-existing-row/skipped-conflict, for all three
tables -- the previous version counted every row *processed*, which
silently overstated what a re-run actually did.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.ingestion.load_to_db import _abbrev
from app.ingestion.sba_parser import parse_pdf


def _slugify(text: str) -> str:
    text = re.sub(r"\(.*?\)", "", text, flags=re.DOTALL)  # drop the parenthetical explanation
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")
    return text.upper()


def _make_code(grade: str, learning_area: str, task_number, criterion_name: str,
                organization_type: str = "task") -> str:
    if organization_type == "strand":
        return f"SBA-G{grade}-{_abbrev(learning_area)}-STRAND-{_slugify(criterion_name)}"
    return f"SBA-G{grade}-{_abbrev(learning_area)}-T{task_number}-{_slugify(criterion_name)}"


def _get_or_create_rubric_set(cur, rs) -> tuple[str, bool]:
    """Looks up an existing sba_rubric_sets row by its natural key
    (grade, learning_area, organization_type, task_number) before
    inserting. Found 2026-12-03: the original version of this function had
    NO such check at all -- a bare INSERT -- so re-running
    load_sba_to_db.py on a document already loaded created a brand-new,
    effectively orphaned set row every time (its criteria/mark-band
    inserts then got silently skipped by their OWN conflict handling,
    since those codes/natural keys already existed pointing at the
    original set). Confirmed on real data: English Grade 8, re-run 4 times
    in one session, left 1 real set + 3 orphaned, zero-criteria duplicates
    for several tasks.

    task_number is NULL for a strand-based set, and a plain `=` comparison
    is never true against NULL -- without the NULL-safe COALESCE here, a
    strand-based set would duplicate on every single re-run even with this
    fix in place.

    Returns (set_id, created) -- `created` is True only on an actual
    INSERT, never on a matched existing row, so callers can report
    accurate stats instead of counting every row processed.
    """
    cur.execute(
        """SELECT id FROM sba_rubric_sets
           WHERE grade = %s AND learning_area = %s AND organization_type = %s
             AND COALESCE(task_number, '') = COALESCE(%s, '')""",
        (rs.grade, rs.learning_area, rs.organization_type, rs.task_number),
    )
    row = cur.fetchone()
    if row is not None:
        return row[0], False

    cur.execute(
        """INSERT INTO sba_rubric_sets
           (grade, learning_area, section, task_number, task_title,
            source_document, source_page, organization_type)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (rs.grade, rs.learning_area, rs.section, rs.task_number, rs.task_title,
         rs.source_document, rs.source_page, rs.organization_type),
    )
    return cur.fetchone()[0], True


def load_rubric_sets(rubric_sets: list, dsn: str, include_flagged: bool = False) -> dict:
    import psycopg

    stats = {
        "sets_created": 0, "sets_matched": 0,
        "criteria_created": 0, "criteria_skipped": 0,
        "mark_bands_created": 0, "mark_bands_skipped": 0,
        "skipped_flagged": 0,
    }
    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            for rs in rubric_sets:
                if rs.needs_review and not include_flagged:
                    stats["skipped_flagged"] += 1
                    continue

                set_id, created = _get_or_create_rubric_set(cur, rs)
                stats["sets_created" if created else "sets_matched"] += 1

                for c in rs.criteria:
                    code = _make_code(rs.grade, rs.learning_area, rs.task_number,
                                       c.criterion_name, rs.organization_type)
                    cur.execute(
                        """INSERT INTO sba_rubric_criteria
                           (rubric_set_id, code, criterion_name, level_4_descriptor,
                            level_3_descriptor, level_2_descriptor, level_1_descriptor,
                            source_page, question_numbers, max_marks)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                           ON CONFLICT (code) DO NOTHING RETURNING id""",
                        (set_id, code, c.criterion_name,
                         c.level_descriptors.get(4, ""), c.level_descriptors.get(3, ""),
                         c.level_descriptors.get(2, ""), c.level_descriptors.get(1, ""),
                         c.source_page, c.question_numbers or None, c.max_marks),
                    )
                    created_row = cur.fetchone() is not None
                    stats["criteria_created" if created_row else "criteria_skipped"] += 1

                for mb in rs.mark_bands:
                    cur.execute(
                        """INSERT INTO sba_rubric_mark_bands
                           (rubric_set_id, level, mark_range, description, source_page)
                           VALUES (%s, %s, %s, %s, %s)
                           ON CONFLICT (rubric_set_id, (COALESCE(level, -1))) DO NOTHING
                           RETURNING id""",
                        (set_id, mb.level, mb.mark_range, mb.description, mb.source_page),
                    )
                    created_row = cur.fetchone() is not None
                    stats["mark_bands_created" if created_row else "mark_bands_skipped"] += 1

    return stats


if __name__ == "__main__":
    from app.config import load_config

    if len(sys.argv) < 4:
        raise SystemExit(
            "Usage: python -m app.ingestion.load_sba_to_db <pdf> <learning-area> <grade> [--include-flagged]\n"
            '  Use the SAME plain subject name as the curriculum ingestion, e.g. "Social Studies" '
            '(not "Social studies scoring guide"), so SBA codes line up with KICD codes.'
        )
    pdf_path, learning_area, grade = sys.argv[1], sys.argv[2], sys.argv[3]
    include_flagged = "--include-flagged" in sys.argv[4:]

    config = load_config()
    rubric_sets = parse_pdf(pdf_path, learning_area, grade)
    flagged_count = sum(1 for r in rubric_sets if r.needs_review)
    print(f"Parsed {len(rubric_sets)} rubric set(s) from {pdf_path} "
          f"({flagged_count} flagged for review)")

    stats = load_rubric_sets(rubric_sets, config.db.dsn, include_flagged=include_flagged)
    print(f"Loaded: {stats}")
    if stats["skipped_flagged"]:
        print(f"Skipped {stats['skipped_flagged']} flagged set(s) "
              f"(rerun with --include-flagged once you've checked them against the PDF).")
