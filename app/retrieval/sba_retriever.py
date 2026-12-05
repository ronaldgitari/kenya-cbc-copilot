"""SBA (School-Based Assessment) rubric retrieval.

Mirrors curriculum_retriever.py's exact-match grounding primitive, but for
KNEC SBA scoring guides instead of KICD curriculum designs. SBA scoring
guides carry no official numbering of their own (see sba_parser.py's
docstring), so this project assigns its own deterministic citation code
-- see load_sba_to_db.py's _make_code() -- and get_sba_criterion_by_code()
is the exact-match grounding primitive for those codes, playing the same
role get_node_by_code() plays for KICD codes.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

_CRITERION_COLUMNS = [
    "id", "code", "criterion_name", "level_4_descriptor", "level_3_descriptor",
    "level_2_descriptor", "level_1_descriptor", "grade", "learning_area",
    "section", "task_number", "task_title", "source_page",
]


def get_sba_criterion_by_code(cur, code: str) -> dict | None:
    """THE grounding check for SBA citations. Returns the real criterion
    row (joined with its parent rubric set) for an exact SBA code, or None
    if it doesn't exist -- in which case whatever cited it is fabricated.

    Returns a dict that also carries a 'title' key (= criterion_name) so
    callers already built against get_node_by_code()'s shape (grounding_
    gate.py's format_report, the Streamlit citation expander) work
    unchanged against either kind of citation.
    """
    cur.execute(
        """SELECT c.id, c.code, c.criterion_name, c.level_4_descriptor,
                  c.level_3_descriptor, c.level_2_descriptor, c.level_1_descriptor,
                  s.grade, s.learning_area, s.section, s.task_number, s.task_title,
                  c.source_page
           FROM sba_rubric_criteria c
           JOIN sba_rubric_sets s ON s.id = c.rubric_set_id
           WHERE c.code = %s""",
        (code,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    node = dict(zip(_CRITERION_COLUMNS, row))
    node["title"] = node["criterion_name"]
    return node


def search_sba_mark_bands(cur, code: str) -> list[dict]:
    """The Level -> Marks mapping for the rubric set a criterion code
    belongs to (the 'Performance Levels / Marks' table that sits alongside
    a Criteria table in the source document). Highest level first."""
    cur.execute(
        """SELECT mb.level, mb.mark_range, mb.description
           FROM sba_rubric_mark_bands mb
           JOIN sba_rubric_criteria c ON c.rubric_set_id = mb.rubric_set_id
           WHERE c.code = %s
           ORDER BY mb.level DESC""",
        (code,),
    )
    return [{"level": r[0], "mark_range": r[1], "description": r[2]} for r in cur.fetchall()]


if __name__ == "__main__":
    import argparse

    import psycopg

    from app.config import load_config

    parser = argparse.ArgumentParser(description="Exact-match lookup for an SBA rubric citation code.")
    parser.add_argument("code", help='e.g. "SBA-G8-ENG-T1-COMMUNICATION"')
    args = parser.parse_args()

    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            node = get_sba_criterion_by_code(cur, args.code)
            if node is None:
                print(f"NOT FOUND: '{args.code}' does not exist in sba_rubric_criteria. "
                      f"Any citation using this code is fabricated.")
            else:
                print(f"Code: {node['code']}")
                print(f"Criterion: {node['criterion_name']}")
                print(f"Grade/Area: {node['grade']} / {node['learning_area']}")
                print(f"Task {node['task_number']}: {node['task_title']} (Section {node['section']})")
                print(f"Level 4 (Exceeding):   {node['level_4_descriptor']}")
                print(f"Level 3 (Meeting):     {node['level_3_descriptor']}")
                print(f"Level 2 (Approaching): {node['level_2_descriptor']}")
                print(f"Level 1 (Below):       {node['level_1_descriptor']}")
                print(f"Source: p.{node['source_page']}")
                bands = search_sba_mark_bands(cur, args.code)
                if bands:
                    print("Mark bands:")
                    for b in bands:
                        print(f"  Level {b['level']}: {b['mark_range']} marks")
