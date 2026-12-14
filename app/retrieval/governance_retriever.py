"""Retrieval layer for the TIMEC onboarding & governance co-pilot (Module 1).

Mirrors app/retrieval/curriculum_retriever.py's split for the exact same
reason Module 2 split it: grounding and relevance-finding are different jobs
and must not be confused.

  1. EXACT-MATCH lookup by citation_code (`get_provision_by_code`,
     `get_schedule_by_code`). This is the grounding primitive -- before the
     model's output is trusted, every CORT-R#/CCE-R#/CORT26-R#/*-SCH# code it
     claims to cite gets checked against this function. If the code doesn't
     exist, the citation is fabricated, full stop -- same discipline as
     Module 2's get_node_by_code, no fuzzy matching.

  2. SEMANTIC search over regulatory_passages (`search_passages`), using the
     same local sentence-transformers model the governance ingestion pipeline
     used (all-MiniLM-L6-v2, 384-dim, via app/ingestion/embedder.py) -- for
     *finding* relevant regulation text to ground an answer on (e.g. "what's
     the probation period for a contractual teacher?"), never itself a
     citation; only codes it returns, verified through #1, may end up cited.

A third, cruder mode (`search_provisions_by_title`) is a plain keyword search
over margin titles -- useful when you already roughly know which rule you
want (e.g. "probation") and don't need semantic search's overhead.

SCHEDULES ARE SEPARATE FROM PROVISIONS (see migration 003's own docstring on
why): `get_schedule_by_code` and `search_schedules_by_keyword` look them up by
their own citation_code / content_summary, never by a regulation's in-text
reference to a schedule name (that reference is unreliable -- see the
documented schedule-numbering-drift finding in cort_transcript.md).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import psycopg

from app.config import load_config
from app.ingestion.embedder import embed

_PROVISION_COLUMNS = """
    id, instrument_id, node_type, parent_id, part_number, part_title,
    regulation_number, margin_title, full_text, citation_code, status,
    amends_provision_id, superseded_by_provision_id, supersession_note,
    is_partial_amendment, source_document, source_page
"""
_PROVISION_FIELD_NAMES = [c.strip() for c in _PROVISION_COLUMNS.strip().split(",")]

# status/superseded_by_provision_id/supersession_note added by migration 005
# -- see that migration's own note on why CORT-SCH1/SCH2 now resolve as
# superseded rather than silently reading as current.
_SCHEDULE_COLUMNS = """
    id, instrument_id, schedule_ordinal, schedule_title, form_code,
    header_regulation_ref, body_text_regulation_refs, content_summary,
    citation_code, status, superseded_by_provision_id, supersession_note,
    source_document, source_page
"""
_SCHEDULE_FIELD_NAMES = [c.strip() for c in _SCHEDULE_COLUMNS.strip().split(",")]


def _row_to_dict(columns: list, row: tuple) -> dict:
    return dict(zip(columns, row))


def get_citation_code_by_id(cur, provision_id: str | None) -> str | None:
    """Resolves a regulatory_provisions.id to its citation_code, or None.

    Added after a stress-test finding (2026-12-04): CORT-R20's
    superseded_by_provision_id was correctly populated all along (pointing at
    CORT26-R20), but nothing ever read it -- every caller only ever surfaced
    the free-text supersession_note, which for this row was a generic
    placeholder that didn't name the replacement. The FK is the source of
    truth; this is the one place that resolves it, so get_provision_by_code,
    get_schedule_by_code, and search_passages can all attach a real
    `replacement_citation_code` instead of depending on whoever wrote the note
    to have typed the code in by hand -- the exact kind of silent-drift risk
    this project's citation discipline exists to avoid (same reasoning as
    migration 005's is_partial_amendment column)."""
    if provision_id is None:
        return None
    cur.execute("SELECT citation_code FROM regulatory_provisions WHERE id = %s", (provision_id,))
    row = cur.fetchone()
    return row[0] if row else None


def get_provision_by_code(cur, citation_code: str) -> dict | None:
    """THE grounding check for regulations/parts. Returns the real row for an
    exact citation_code (e.g. "CORT-R61", "CORT26-R20"), or None if it
    doesn't exist -- in which case whatever cited it is wrong.

    If the row is superseded, also attaches `replacement_citation_code`
    (resolved from superseded_by_provision_id via get_citation_code_by_id) --
    None if the row isn't superseded or has no replacement linked.

    Also attaches `instrument_short_name`/`instrument_full_title` (added
    2026-12-14 for the training-scenario citation display, which names the
    source document, not just its code) -- purely additive, every existing
    caller (check_grounding, the UI's _render_citation_clauses,
    build_timec_checklist.py) only ever reads specific keys it already knew
    about, so this doesn't change their behaviour."""
    cur.execute(
        f"SELECT {', '.join('p.' + c for c in _PROVISION_FIELD_NAMES)}, i.short_name, i.full_title "
        f"FROM regulatory_provisions p JOIN regulatory_instruments i ON i.id = p.instrument_id "
        f"WHERE p.citation_code = %s",
        (citation_code,),
    )
    row = cur.fetchone()
    if not row:
        return None
    node = _row_to_dict(_PROVISION_FIELD_NAMES + ["instrument_short_name", "instrument_full_title"], row)
    node["replacement_citation_code"] = get_citation_code_by_id(cur, node.get("superseded_by_provision_id"))
    return node


def get_schedule_by_code(cur, citation_code: str) -> dict | None:
    """THE grounding check for schedules (e.g. "CORT-SCH48"). Same exact-match
    discipline as get_provision_by_code -- never resolve a schedule by a
    regulation's prose reference to it. Also attaches
    `replacement_citation_code`, same as get_provision_by_code -- a
    schedule's superseded_by_provision_id points at a regulatory_provisions
    row (migration 005's clause-numbering note explains why), so the same
    resolver works unchanged. Also attaches `instrument_short_name`/
    `instrument_full_title` -- see get_provision_by_code's identical note."""
    cur.execute(
        f"SELECT {', '.join('s.' + c for c in _SCHEDULE_FIELD_NAMES)}, i.short_name, i.full_title "
        f"FROM regulatory_schedules s JOIN regulatory_instruments i ON i.id = s.instrument_id "
        f"WHERE s.citation_code = %s",
        (citation_code,),
    )
    row = cur.fetchone()
    if not row:
        return None
    node = _row_to_dict(_SCHEDULE_FIELD_NAMES + ["instrument_short_name", "instrument_full_title"], row)
    node["replacement_citation_code"] = get_citation_code_by_id(cur, node.get("superseded_by_provision_id"))
    return node


def search_provisions_by_title(cur, keyword: str, *, instrument_short_name: str | None = None,
                                limit: int = 10) -> list[dict]:
    """Plain ILIKE search over margin titles. Quick, no embeddings involved."""
    cur.execute(
        f"""SELECT {_PROVISION_COLUMNS} FROM regulatory_provisions p
            JOIN regulatory_instruments i ON i.id = p.instrument_id
            WHERE p.node_type = 'regulation' AND p.margin_title ILIKE %s
              AND (%s::text IS NULL OR i.short_name = %s)
            ORDER BY i.short_name, p.regulation_number LIMIT %s""",
        (f"%{keyword}%", instrument_short_name, instrument_short_name, limit),
    )
    return [_row_to_dict(_PROVISION_FIELD_NAMES, row) for row in cur.fetchall()]


def search_schedules_by_keyword(cur, keyword: str, *, instrument_short_name: str | None = None,
                                 limit: int = 10) -> list[dict]:
    """Plain ILIKE search over a schedule's content_summary/schedule_title.
    Same caveat as above: this finds candidates, it never resolves which
    schedule a regulation's body text means."""
    cur.execute(
        f"""SELECT {_SCHEDULE_COLUMNS} FROM regulatory_schedules s
            JOIN regulatory_instruments i ON i.id = s.instrument_id
            WHERE (s.content_summary ILIKE %s OR s.schedule_title ILIKE %s)
              AND (%s::text IS NULL OR i.short_name = %s)
            ORDER BY i.short_name, s.citation_code LIMIT %s""",
        (f"%{keyword}%", f"%{keyword}%", instrument_short_name, instrument_short_name, limit),
    )
    return [_row_to_dict(_SCHEDULE_FIELD_NAMES, row) for row in cur.fetchall()]


def search_passages(cur, query_text: str, *, top_k: int = 5,
                     instrument_short_name: str | None = None) -> list[dict]:
    """Semantic search: embeds `query_text` with the SAME local model used at
    ingestion time, then ranks stored passages by vector distance (pgvector's
    `<->`, matching the ivfflat/vector_l2_ops index from migration 003).

    Since migration 004, a passage may originate from EITHER a regulation
    (`regulatory_provisions`) or a schedule (`regulatory_schedules`) -- added
    after a real retrieval gap found in live use: a question whose actual
    answer lives in a schedule (e.g. the Twelfth Schedule's contractual
    probation period) used to be unreachable here entirely, because only
    regulations were ever embedded. This query LEFT JOINs both and coalesces
    whichever one is set; `kind` tells the caller which ('provision' or
    'schedule'). A schedule-origin row has no `regulation_number`/
    `is_partial_amendment` of its own (those come back NULL/false) --
    `margin_title` is backfilled from the schedule's own title/ordinal so
    callers always get a readable label. `status` comes from whichever table
    the row originated in -- since migration 005, a schedule can be
    'superseded' too (e.g. CORT-SCH1/SCH2 after the 2026 Amendment replaced
    them), not just a regulation.

    Returns each passage joined with its real citation_code -- that code is
    what a citation would reference, but still run it through
    get_provision_by_code()/get_schedule_by_code() before trusting it in
    output; this function's job is relevance, not verification.

    Each passage also carries `replacement_citation_code` (resolved from
    whichever table's superseded_by_provision_id applies, via
    get_citation_code_by_id) -- None unless the row is superseded AND has a
    replacement linked. Added 2026-12-04 so a superseded passage's real
    replacement can be named in the model's context (and in the UI) instead
    of depending on supersession_note's free text to have spelled it out --
    see get_citation_code_by_id's own docstring for the finding that prompted
    this.
    """
    query_vector = embed([query_text])[0]
    vector_literal = str(query_vector)  # pgvector accepts the bracketed "[0.1, 0.2, ...]" text form

    cur.execute(
        """SELECT pg.id, pg.passage_text, pg.source_document, pg.source_page,
                  COALESCE(p.citation_code, s.citation_code) AS citation_code,
                  COALESCE(p.margin_title, s.schedule_title,
                           s.schedule_ordinal || ' Schedule') AS margin_title,
                  p.regulation_number, COALESCE(p.status, s.status) AS status,
                  COALESCE(p.is_partial_amendment, false) AS is_partial_amendment,
                  COALESCE(p.superseded_by_provision_id, s.superseded_by_provision_id)
                      AS superseded_by_provision_id,
                  COALESCE(pi.short_name, si.short_name) AS instrument_short_name,
                  CASE WHEN p.id IS NOT NULL THEN 'provision' ELSE 'schedule' END AS kind,
                  pg.embedding <-> %s::vector AS distance
           FROM regulatory_passages pg
           LEFT JOIN regulatory_provisions p ON p.id = pg.provision_id
           LEFT JOIN regulatory_instruments pi ON pi.id = p.instrument_id
           LEFT JOIN regulatory_schedules s ON s.id = pg.schedule_id
           LEFT JOIN regulatory_instruments si ON si.id = s.instrument_id
           WHERE (%s::text IS NULL OR COALESCE(pi.short_name, si.short_name) = %s)
           ORDER BY distance ASC
           LIMIT %s""",
        (vector_literal, instrument_short_name, instrument_short_name, top_k),
    )
    columns = ["passage_id", "passage_text", "source_document", "source_page",
               "citation_code", "margin_title", "regulation_number", "status",
               "is_partial_amendment", "superseded_by_provision_id",
               "instrument_short_name", "kind", "distance"]
    passages = [_row_to_dict(columns, row) for row in cur.fetchall()]

    # Batch-resolve replacement codes (one lookup per distinct superseded
    # parent id, not per passage) rather than a lookup-per-row -- superseded
    # passages are rare, but no reason to do it one-row-at-a-time when a
    # handful of ids can be resolved together.
    pending_ids = {p["superseded_by_provision_id"] for p in passages if p["superseded_by_provision_id"]}
    resolved = {pid: get_citation_code_by_id(cur, pid) for pid in pending_ids}
    for p in passages:
        p["replacement_citation_code"] = resolved.get(p["superseded_by_provision_id"])

    return passages


def list_instruments(cur) -> list[dict]:
    """Every ingested regulatory instrument, for a UI checklist -- added for
    the training-scenario authoring tab (migration 018), where a trainer
    picks which already-ingested instrument(s) a scenario's questions may be
    grounded on. Returns short_name/full_title/citation/instrument_kind/
    in_force so the UI can show a trainer which instrument is which (e.g.
    flagging a draft/not-in-force one) without a second query."""
    cur.execute(
        "SELECT id, short_name, full_title, citation, instrument_kind, in_force "
        "FROM regulatory_instruments ORDER BY full_title"
    )
    return [
        {
            "id": str(r[0]), "short_name": r[1], "full_title": r[2],
            "citation": r[3], "instrument_kind": r[4], "in_force": r[5],
        }
        for r in cur.fetchall()
    ]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Query the ingested governance corpus "
                                                   "(CORT / Code of Conduct / amendments).")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_code = sub.add_parser("code", help="Exact-match grounding lookup by citation code "
                                          "(a regulation/part code, e.g. CORT-R61)")
    p_code.add_argument("code")

    p_sched = sub.add_parser("schedule-code", help="Exact-match grounding lookup for a schedule code "
                                                    "(e.g. CORT-SCH48)")
    p_sched.add_argument("code")

    p_title = sub.add_parser("title", help="Keyword search over regulation margin titles")
    p_title.add_argument("keyword")
    p_title.add_argument("--instrument", help='e.g. "CORT_2015"')
    p_title.add_argument("--limit", type=int, default=10)

    p_sched_kw = sub.add_parser("schedule-search", help="Keyword search over schedule content")
    p_sched_kw.add_argument("keyword")
    p_sched_kw.add_argument("--instrument")
    p_sched_kw.add_argument("--limit", type=int, default=10)

    p_search = sub.add_parser("search", help="Semantic search over embedded regulation passages")
    p_search.add_argument("query", help='Natural-language question, e.g. "probation period for '
                                         'contractual teachers"')
    p_search.add_argument("--top-k", type=int, default=5)
    p_search.add_argument("--instrument", help='e.g. "CORT_2015"')

    args = parser.parse_args()
    config = load_config()

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            if args.mode == "code":
                node = get_provision_by_code(cur, args.code)
                if node is None:
                    print(f"NOT FOUND: '{args.code}' does not exist in regulatory_provisions. "
                          f"Any citation using this code is fabricated.")
                else:
                    print(f"Code: {node['citation_code']}  ({node['node_type']})")
                    status_line = f"Status: {node['status']}"
                    if node.get("replacement_citation_code"):
                        status_line += f"  — replaced by {node['replacement_citation_code']}"
                    elif node['supersession_note']:
                        status_line += f"  — {node['supersession_note']}"
                    print(status_line)
                    if node['is_partial_amendment']:
                        print("NOTE: partial amendment -- not the full current text of the regulation it touches.")
                    print(f"Part: {node['part_number']} {node['part_title'] or ''}")
                    if node['regulation_number'] is not None:
                        print(f"Regulation {node['regulation_number']}: {node['margin_title']}")
                    print(f"Text: {node['full_text'][:300]}"
                          f"{'...' if len(node['full_text']) > 300 else ''}")
                    print(f"Source: {node['source_document']} p.{node['source_page']}")

            elif args.mode == "schedule-code":
                sched = get_schedule_by_code(cur, args.code)
                if sched is None:
                    print(f"NOT FOUND: '{args.code}' does not exist in regulatory_schedules. "
                          f"Any citation using this code is fabricated.")
                else:
                    print(f"Code: {sched['citation_code']}")
                    sched_status_line = f"Status: {sched['status']}"
                    if sched.get("replacement_citation_code"):
                        sched_status_line += f"  — replaced by {sched['replacement_citation_code']}"
                    elif sched['supersession_note']:
                        sched_status_line += f"  — {sched['supersession_note']}"
                    print(sched_status_line)
                    print(f"{sched['schedule_ordinal']} Schedule  (header ref: "
                          f"{sched['header_regulation_ref']})")
                    print(f"{sched['content_summary'][:300]}"
                          f"{'...' if len(sched['content_summary']) > 300 else ''}")
                    print(f"Source: {sched['source_document']} p.{sched['source_page']}")

            elif args.mode == "title":
                results = search_provisions_by_title(cur, args.keyword, instrument_short_name=args.instrument,
                                                       limit=args.limit)
                print(f"{len(results)} match(es) for '{args.keyword}':")
                for n in results:
                    print(f"  {n['citation_code']}  Reg {n['regulation_number']}: {n['margin_title']}"
                          f"  [{n['status']}]")

            elif args.mode == "schedule-search":
                results = search_schedules_by_keyword(cur, args.keyword, instrument_short_name=args.instrument,
                                                        limit=args.limit)
                print(f"{len(results)} match(es) for '{args.keyword}':")
                for s in results:
                    print(f"  {s['citation_code']}  {s['schedule_ordinal']} Schedule")

            elif args.mode == "search":
                results = search_passages(cur, args.query, top_k=args.top_k, instrument_short_name=args.instrument)
                print(f"Top {len(results)} passage(s) for: \"{args.query}\"")
                for r in results:
                    print("---")
                    status_str = f"[{r['status']}] " if r['status'] else ""
                    print(f"[{r['distance']:.4f}] {r['citation_code']} ({r['kind']}) — {r['margin_title']}  "
                          f"{status_str}({r['instrument_short_name']})")
                    print(f"  {r['passage_text'][:200]}{'...' if len(r['passage_text']) > 200 else ''}")
