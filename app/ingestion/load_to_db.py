"""Load parsed CurriculumRow records into Postgres.

Rewritten against the REAL KICD document structure (confirmed by inspecting
the Grade 7 English PDF, Dec 2026) -- see app/ingestion/pdf_parser.py's
module docstring for the full structural notes. The two things that changed
from the first, placeholder version of this file:

  1. Codes are now the document's OWN numbering (e.g. "1.1", "1.1.1"), never
     a random uuid suffix. A uuid-based code would make the exact-match
     grounding check in the MVP Plan's section 7 meaningless -- a citation
     has to point at the real, checkable KICD code, not one we invented.
     Since the same numbering repeats across different learning
     areas/grades, each code is namespaced with grade + learning area, e.g.
     "G7-ENG-1.1.1". That's still the real KICD code, just qualified enough
     to be globally unique in the `code` column.

  2. The hierarchy stops at sub_strand, not a 4th "outcome" level. In the
     real document, "Specific Learning Outcomes" is a set of lettered
     bullets (a, b, c...) INSIDE one sub-strand's cell -- KICD doesn't give
     each one its own number. Inventing one would again mean citing a code
     that doesn't exist in the source. So each CurriculumRow maps to exactly
     one sub_strand node, and its outcomes/activities text becomes passages
     attached to THAT node (passage_type='rationale' for the outcomes text,
     'suggested_activity' for the activities text), rather than a separate
     child node.

Rows the parser flagged `needs_review=True` (hit a PDF-layout anomaly it
couldn't safely auto-split) are skipped by default -- loading them as-is
risks putting un-split, jumbled text into a field the grounding check treats
as authoritative. Pass --include-flagged once you've eyeballed them.

Idempotent re-runs, 2026-12-03: `_get_or_create_node` already protected
curriculum_hierarchy against duplicates on a repeat run of the same
document (it looks up by `code` before inserting). `_insert_passage` did
NOT -- it was a bare INSERT with no existence check at all, so re-running
the same ingestion command always added a fresh set of duplicate passage
rows (this is what caused the Agriculture/CRE/English passage-count
inflation found when auditing the full STEM & Languages batch). It now
targets the `curriculum_passages_unique_content` index (on
`(curriculum_node_id, passage_type, md5(passage_text))`, added directly in
the DB) via `ON CONFLICT ... DO NOTHING`, so a repeat run is a safe no-op
instead of silent growth. Separately, `sub_strands_created` used to
increment unconditionally for every row processed, even when
`_get_or_create_node` found an already-existing node rather than creating
one -- unlike `strands_created`, which already checked for that. A sub-
strand code that collides with another one in the SAME parse (e.g. content
split across a page break, re-emitted under the same code) was silently
absorbed by the lookup-before-insert logic, but the stats line kept
claiming it as created. `_get_or_create_node` now returns whether it
actually created a row, and both counters use that instead of either
incrementing unconditionally or diffing cache size.

Run as: python -m app.ingestion.load_to_db <path-to-pdf> <learning-area> <grade>
  e.g.  python -m app.ingestion.load_to_db grade7_english.pdf English 7
"""
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import psycopg

from app.config import load_config
from app.ingestion.embedder import embed
from app.ingestion.pdf_parser import CurriculumRow, parse_pdf


def _abbrev(learning_area: str) -> str:
    """'English' -> 'ENG'. Used only to namespace codes; the real KICD
    numbering (e.g. "1.1.1") is what actually matters for citation."""
    letters = re.sub(r"[^A-Za-z]", "", learning_area).upper()
    return letters[:3] or "LA"


def _get_or_create_node(cur, cache: dict, *, node_type: str, code: str, title: str,
                         parent_id, grade: str, learning_area: str,
                         theme_code: str = "", theme_title: str = "",
                         source_document: str, source_page: int, **extra) -> tuple[str, bool]:
    """Looks up or inserts a curriculum_hierarchy row, keyed by its real code
    (not by title/parent) -- code is the thing that's actually unique here,
    and re-running this over the same PDF should find existing nodes rather
    than erroring on the UNIQUE constraint or creating duplicates.

    Returns (node_id, created) -- `created` is False whenever an existing
    node (cached or already in the DB) was found instead of a new one being
    inserted, so callers can count real creates rather than rows processed.
    """
    if code in cache:
        return cache[code], False

    cur.execute("SELECT id FROM curriculum_hierarchy WHERE code = %s", (code,))
    existing = cur.fetchone()
    if existing:
        cache[code] = str(existing[0])
        return cache[code], False

    node_id = str(uuid.uuid4())
    cur.execute(
        """INSERT INTO curriculum_hierarchy
           (id, node_type, parent_id, code, title, grade_level, learning_area_name,
            theme_code, theme_title, key_inquiry_questions, core_competencies,
            core_values, pcis, source_document, source_page)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (node_id, node_type, parent_id, code, title, f"Grade {grade}", learning_area,
         theme_code, theme_title,
         extra.get("key_inquiry_questions", []), extra.get("core_competencies", []),
         extra.get("core_values", []), extra.get("pcis", []),
         source_document, source_page),
    )
    cache[code] = node_id
    return node_id, True


def _insert_passage(cur, *, curriculum_node_id: str, passage_type: str, text: str,
                     source_document: str, source_page: int) -> bool:
    """Returns True only if a new row was actually inserted. Targets the
    `curriculum_passages_unique_content` unique index on
    (curriculum_node_id, passage_type, md5(passage_text)) -- the conflict
    target here must match that index's expression exactly (md5(passage_text),
    not passage_text itself, since the raw text is too large to index
    directly). A repeat run against the same document hits the same
    (node, type, text) triple and is silently skipped instead of adding a
    duplicate row."""
    if not text:
        return False
    vector = embed([text])[0]
    cur.execute(
        """INSERT INTO curriculum_passages
           (id, curriculum_node_id, passage_type, passage_text, embedding,
            source_document, source_page)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (curriculum_node_id, passage_type, md5(passage_text)) DO NOTHING
           RETURNING id""",
        (str(uuid.uuid4()), curriculum_node_id, passage_type, text, str(vector),
         source_document, source_page),
    )
    return cur.fetchone() is not None


def load_rows(rows: list[CurriculumRow], dsn: str, include_flagged: bool = False) -> dict:
    stats = {"strands_created": 0, "sub_strands_created": 0, "passages_created": 0,
             "skipped_flagged": 0}
    cache: dict = {}

    to_load = rows if include_flagged else [r for r in rows if not r.needs_review]
    stats["skipped_flagged"] = len(rows) - len(to_load)

    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            for row in to_load:
                la_code = f"G{row.grade}-{_abbrev(row.learning_area)}"
                la_id, _ = _get_or_create_node(
                    cur, cache, node_type="learning_area", code=la_code,
                    title=row.learning_area, parent_id=None,
                    grade=row.grade, learning_area=row.learning_area,
                    source_document=row.source_document, source_page=row.source_page,
                )

                strand_code = f"{la_code}-{row.strand_code}"
                strand_id, strand_created = _get_or_create_node(
                    cur, cache, node_type="strand", code=strand_code,
                    title=row.strand_title, parent_id=la_id,
                    grade=row.grade, learning_area=row.learning_area,
                    theme_code=row.theme_code, theme_title=row.theme_title,
                    source_document=row.source_document, source_page=row.source_page,
                )
                if strand_created:
                    stats["strands_created"] += 1

                sub_strand_code = f"{la_code}-{row.sub_strand_code}"
                sub_strand_id, sub_strand_created = _get_or_create_node(
                    cur, cache, node_type="sub_strand", code=sub_strand_code,
                    title=row.sub_strand_title, parent_id=strand_id,
                    grade=row.grade, learning_area=row.learning_area,
                    theme_code=row.theme_code, theme_title=row.theme_title,
                    key_inquiry_questions=row.key_inquiry_questions,
                    core_competencies=row.core_competencies,
                    core_values=row.core_values, pcis=row.pcis,
                    source_document=row.source_document, source_page=row.source_page,
                )
                if sub_strand_created:
                    stats["sub_strands_created"] += 1

                if _insert_passage(
                    cur, curriculum_node_id=sub_strand_id, passage_type="rationale",
                    text=row.specific_outcomes,
                    source_document=row.source_document, source_page=row.source_page,
                ):
                    stats["passages_created"] += 1

                if _insert_passage(
                    cur, curriculum_node_id=sub_strand_id, passage_type="suggested_activity",
                    text=row.suggested_activities,
                    source_document=row.source_document, source_page=row.source_page,
                ):
                    stats["passages_created"] += 1

    return stats


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        raise SystemExit(
            "Usage: python -m app.ingestion.load_to_db <path-to-pdf> <learning-area> <grade> [--include-flagged]"
        )
    pdf_path, learning_area_arg, grade_arg = sys.argv[1], sys.argv[2], sys.argv[3]
    include_flagged_arg = "--include-flagged" in sys.argv[4:]

    config = load_config()
    extracted_rows = parse_pdf(pdf_path, learning_area_arg, grade_arg)
    flagged_count = sum(r.needs_review for r in extracted_rows)
    print(f"Parsed {len(extracted_rows)} sub-strand entries from {pdf_path} "
          f"({flagged_count} flagged for review)")

    result = load_rows(extracted_rows, config.db.dsn, include_flagged=include_flagged_arg)
    print(f"Loaded: {result}")
    if result["skipped_flagged"]:
        print(f"Skipped {result['skipped_flagged']} flagged entries (rerun with "
              f"--include-flagged once you've checked them against the PDF).")
