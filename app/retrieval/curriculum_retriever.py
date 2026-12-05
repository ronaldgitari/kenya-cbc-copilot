"""Retrieval layer for the CBC Lesson & SBA Co-Pilot.

Two deliberately different lookup modes, because they serve two different
jobs in the "Author" pipeline stage (see the big-picture diagram):

  1. EXACT-MATCH lookup by KICD code (`get_node_by_code`). This is the
     grounding primitive the MVP Plan's section 7 hinges on: before the
     model's output is trusted, every code it claims to cite gets checked
     against this function. If the code doesn't exist, the citation is
     fabricated -- full stop, no fuzzy matching, no "close enough".

  2. SEMANTIC search over the embedded passages (`search_passages`), using
     the same local sentence-transformers model the ingestion pipeline used
     to build the stored vectors (all-MiniLM-L6-v2, 384-dim) -- a query
     embedded with a different model wouldn't live in the same vector space
     and the distances would be meaningless. This is for *finding* relevant
     curriculum content to ground a lesson plan on (e.g. "what does the
     curriculum say about introducing yourself politely?"); it's a starting
     point for a human or a model to read, never itself a citation -- only
     the codes it returns, verified through #1, may end up in a citation.

A third, cruder mode (`search_nodes_by_title`) is a plain keyword search
over titles -- useful for a quick lookup when you already roughly know the
Strand/Sub-strand name and don't need semantic search's overhead.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import psycopg

from app.config import load_config
from app.ingestion.embedder import embed

_HIERARCHY_COLUMNS = """
    id, node_type, parent_id, code, title, grade_level, learning_area_name,
    theme_code, theme_title, key_inquiry_questions, core_competencies,
    core_values, pcis, source_document, source_page
"""
_HIERARCHY_FIELD_NAMES = [c.strip() for c in _HIERARCHY_COLUMNS.strip().split(",")]


def _row_to_dict(columns: list, row: tuple) -> dict:
    return dict(zip(columns, row))


def get_node_by_code(cur, code: str) -> dict | None:
    """THE grounding check. Returns the real node for an exact KICD code, or
    None if it doesn't exist -- in which case whatever cited it is wrong."""
    cur.execute(f"SELECT {_HIERARCHY_COLUMNS} FROM curriculum_hierarchy WHERE code = %s", (code,))
    row = cur.fetchone()
    return _row_to_dict(_HIERARCHY_FIELD_NAMES, row) if row else None


def search_nodes_by_title(cur, keyword: str, *, node_type: str = "sub_strand", limit: int = 10) -> list[dict]:
    """Plain ILIKE search over titles. Quick, no embeddings involved."""
    cur.execute(
        f"""SELECT {_HIERARCHY_COLUMNS} FROM curriculum_hierarchy
            WHERE node_type = %s AND title ILIKE %s
            ORDER BY code LIMIT %s""",
        (node_type, f"%{keyword}%", limit),
    )
    return [_row_to_dict(_HIERARCHY_FIELD_NAMES, row) for row in cur.fetchall()]


def search_passages(cur, query_text: str, *, top_k: int = 5, passage_type: str | None = None,
                     grade_level: str | None = None, learning_area_name: str | None = None) -> list[dict]:
    """Semantic search: embeds `query_text` with the SAME local model used at
    ingestion time, then ranks stored passages by vector distance (pgvector's
    `<->`, matching the ivfflat/vector_l2_ops index from the schema). Returns
    each passage joined with its curriculum node's real code/title -- that
    code is what a citation would reference, but still run it through
    get_node_by_code() before trusting it in output; this function's job is
    relevance, not verification.
    """
    query_vector = embed([query_text])[0]
    vector_literal = str(query_vector)  # pgvector accepts the bracketed "[0.1, 0.2, ...]" text form

    cur.execute(
        """SELECT p.id, p.passage_type, p.passage_text, p.source_page,
                  h.code, h.title, h.theme_code, h.theme_title,
                  h.grade_level, h.learning_area_name,
                  p.embedding <-> %s::vector AS distance
           FROM curriculum_passages p
           JOIN curriculum_hierarchy h ON h.id = p.curriculum_node_id
           WHERE (%s::text IS NULL OR p.passage_type = %s)
             AND (%s::text IS NULL OR h.grade_level = %s)
             AND (%s::text IS NULL OR h.learning_area_name = %s)
           ORDER BY distance ASC
           LIMIT %s""",
        (vector_literal,
         passage_type, passage_type,
         grade_level, grade_level,
         learning_area_name, learning_area_name,
         top_k),
    )
    columns = ["passage_id", "passage_type", "passage_text", "source_page",
               "code", "title", "theme_code", "theme_title",
               "grade_level", "learning_area_name", "distance"]
    return [_row_to_dict(columns, row) for row in cur.fetchall()]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Query the ingested KICD curriculum.")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_code = sub.add_parser("code", help="Exact-match grounding lookup by KICD code")
    p_code.add_argument("code", help='e.g. "G7-ENG-1.1.1"')

    p_title = sub.add_parser("title", help="Keyword search over Strand/Sub-strand titles")
    p_title.add_argument("keyword")
    p_title.add_argument("--limit", type=int, default=10)

    p_search = sub.add_parser("search", help="Semantic search over embedded passages")
    p_search.add_argument("query", help="Natural-language question, e.g. \"introducing yourself politely\"")
    p_search.add_argument("--top-k", type=int, default=5)
    p_search.add_argument("--passage-type", choices=["rationale", "suggested_activity",
                                                       "assessment_guidance", "sba_rubric_text"])
    p_search.add_argument("--grade", help='e.g. "Grade 7"')
    p_search.add_argument("--learning-area", help='e.g. "English"')

    args = parser.parse_args()
    config = load_config()

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            if args.mode == "code":
                node = get_node_by_code(cur, args.code)
                if node is None:
                    print(f"NOT FOUND: '{args.code}' does not exist in curriculum_hierarchy. "
                          f"Any citation using this code is fabricated.")
                else:
                    print(f"Code: {node['code']}")
                    print(f"Title: {node['title']} ({node['node_type']})")
                    print(f"Theme: {node['theme_code']} {node['theme_title']}")
                    print(f"Grade/Area: {node['grade_level']} / {node['learning_area_name']}")
                    print(f"Key Inquiry Questions: {node['key_inquiry_questions']}")
                    print(f"Core Competencies: {node['core_competencies']}")
                    print(f"Core Values: {node['core_values']}")
                    print(f"PCIs: {node['pcis']}")
                    print(f"Source: {node['source_document']} p.{node['source_page']}")

            elif args.mode == "title":
                results = search_nodes_by_title(cur, args.keyword, limit=args.limit)
                print(f"{len(results)} match(es) for '{args.keyword}':")
                for n in results:
                    print(f"  {n['code']}  {n['title']}  (theme: {n['theme_title']})")

            elif args.mode == "search":
                results = search_passages(
                    cur, args.query, top_k=args.top_k, passage_type=args.passage_type,
                    grade_level=args.grade, learning_area_name=args.learning_area,
                )
                print(f"Top {len(results)} passage(s) for: \"{args.query}\"")
                for r in results:
                    print("---")
                    print(f"[{r['distance']:.4f}] {r['code']} — {r['title']} ({r['passage_type']})")
                    print(f"  Theme: {r['theme_code']} {r['theme_title']}")
                    print(f"  {r['passage_text'][:200]}{'...' if len(r['passage_text']) > 200 else ''}")
