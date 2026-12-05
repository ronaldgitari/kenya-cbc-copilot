"""Persists an accepted, grounded draft into lesson_plans +
document_curriculum_links (schema: 001_initial_schema.sql).

Deliberately narrow: this module only ever saves a draft that already
passed the grounding gate. There's no auth system yet (out of MVP scope --
see the handoff's deferred TIMEC/TPAD modules), so `get_or_create_teacher`
is a placeholder that looks a user up by name rather than a real login; it
exists so `author_id`'s NOT NULL/foreign-key constraint has something real
to point at, not to stand in for identity management later.

`document_curriculum_links` is what the grounding check in app/grounding/
grounding_gate.py validates against for FUTURE reads of a saved plan (e.g.
"show me everything linked to G7-ENG-1.1.1") -- it isn't re-checked here,
since by the time a draft reaches this module it has already been verified
once by the caller (the Streamlit UI only shows a Save button when
`DraftResult.grounded` is True).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from psycopg.types.json import Json

from app.retrieval.curriculum_retriever import get_node_by_code


def get_or_create_teacher(cur, full_name: str, *, role: str = "teacher") -> str:
    """Looks up a user by name, creating one if it doesn't exist. Not a real
    login system -- a stand-in until TIMEC/TPAD bring proper auth."""
    full_name = full_name.strip()
    cur.execute("SELECT id FROM users WHERE full_name = %s AND role = %s", (full_name, role))
    row = cur.fetchone()
    if row:
        return str(row[0])
    cur.execute(
        "INSERT INTO users (role, full_name) VALUES (%s, %s) RETURNING id",
        (role, full_name),
    )
    return str(cur.fetchone()[0])


def save_lesson_plan(cur, *, author_id: str, title: str, content: dict,
                      cited_codes: list[str], status: str = "draft") -> dict:
    """Saves a grounded draft as a lesson_plans row, then links it to every
    cited curriculum code via document_curriculum_links. Returns the new
    lesson_plan id plus which codes actually linked (should be all of them,
    since the caller only calls this on an already-grounded draft -- but
    verified here too rather than assumed, in case the curriculum data
    changed between grounding and saving).
    """
    cur.execute(
        """INSERT INTO lesson_plans (author_id, title, content, status)
           VALUES (%s, %s, %s, %s) RETURNING id""",
        (author_id, title, Json(content), status),
    )
    lesson_plan_id = str(cur.fetchone()[0])

    linked_codes, missing_codes = [], []
    for code in dict.fromkeys(cited_codes):  # de-dupe, keep first-seen order: no unique constraint on
                                              # document_curriculum_links, so a code cited twice in the
                                              # same draft would otherwise create duplicate link rows
        node = get_node_by_code(cur, code)
        if node is None:
            missing_codes.append(code)
            continue
        cur.execute(
            """INSERT INTO document_curriculum_links (lesson_plan_id, curriculum_node_id)
               VALUES (%s, %s)""",
            (lesson_plan_id, node["id"]),
        )
        linked_codes.append(code)

    return {"lesson_plan_id": lesson_plan_id, "linked_codes": linked_codes, "missing_codes": missing_codes}


def list_lesson_plans(cur, *, author_id: str | None = None, limit: int = 20) -> list[dict]:
    if author_id:
        cur.execute(
            """SELECT id, title, status, created_at FROM lesson_plans
               WHERE author_id = %s ORDER BY created_at DESC LIMIT %s""",
            (author_id, limit),
        )
    else:
        cur.execute(
            "SELECT id, title, status, created_at FROM lesson_plans ORDER BY created_at DESC LIMIT %s",
            (limit,),
        )
    return [{"id": str(r[0]), "title": r[1], "status": r[2], "created_at": r[3]} for r in cur.fetchall()]
