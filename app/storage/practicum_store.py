"""Data-access layer for the practicum logbook (Module 4) --
practicum_logbook_entries / practicum_logbook_comments, from
app/db/migrations/007_module4_practicum_hub.sql.

Mirrors plan_store.py's shape: no real auth system yet, so trainee/mentor
identity is just a users row looked up/created by name (get_or_create_teacher
from plan_store.py already does this generically via its `role` parameter --
reused here rather than duplicated, just called with role='ttc_trainee' /
'jss_intern' / 'mentor' / 'principal' as appropriate).

An entry's `status` workflow is simple by design (submitted -> reviewed /
needs_revision) -- there's no grading rubric behind it (see migration 007's
own note on why), just a remote-review state a mentor sets after reading the
entry and its comment thread.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


def create_logbook_entry(cur, *, trainee_id: str, entry_type: str, title: str,
                          mentor_id: str | None = None, lesson_plan_id: str | None = None,
                          simulation_session_id: str | None = None) -> str:
    """entry_type must be 'lesson_plan_review', 'simulation_transcript', or
    'general_note' (DB CHECK enforces this too). Pass lesson_plan_id for the
    first, simulation_session_id for the second -- neither is required for
    'general_note'."""
    cur.execute(
        """
        INSERT INTO practicum_logbook_entries
            (trainee_id, mentor_id, entry_type, title, lesson_plan_id, simulation_session_id)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (trainee_id, mentor_id, entry_type, title, lesson_plan_id, simulation_session_id),
    )
    return str(cur.fetchone()[0])


def assign_mentor(cur, entry_id: str, mentor_id: str) -> None:
    cur.execute(
        "UPDATE practicum_logbook_entries SET mentor_id = %s WHERE id = %s",
        (mentor_id, entry_id),
    )


def set_entry_status(cur, entry_id: str, status: str) -> None:
    """status must be 'submitted', 'reviewed', or 'needs_revision'."""
    if status in ("reviewed", "needs_revision"):
        cur.execute(
            "UPDATE practicum_logbook_entries SET status = %s, reviewed_at = now() WHERE id = %s",
            (status, entry_id),
        )
    else:
        cur.execute(
            "UPDATE practicum_logbook_entries SET status = %s WHERE id = %s",
            (status, entry_id),
        )


def add_comment(cur, entry_id: str, author_id: str, comment_text: str) -> str:
    cur.execute(
        """
        INSERT INTO practicum_logbook_comments (entry_id, author_id, comment_text)
        VALUES (%s, %s, %s)
        RETURNING id
        """,
        (entry_id, author_id, comment_text),
    )
    return str(cur.fetchone()[0])


def get_entries_for_trainee(cur, trainee_id: str, limit: int = 50) -> list[dict]:
    cur.execute(
        """
        SELECT id, entry_type, title, status, lesson_plan_id, simulation_session_id, submitted_at, reviewed_at
        FROM practicum_logbook_entries
        WHERE trainee_id = %s ORDER BY submitted_at DESC LIMIT %s
        """,
        (trainee_id, limit),
    )
    return [_entry_row_to_dict(r) for r in cur.fetchall()]


def get_entries_for_mentor(cur, mentor_id: str | None = None, *, status: str | None = None,
                            limit: int = 50) -> list[dict]:
    """mentor_id=None does NOT mean "no mentor assigned" -- it means "don't
    filter on mentor at all", so it returns entries regardless of who (if
    anyone) is assigned. That's exactly what the Admin audit view wants
    (mentor_id=None, no status filter = everything, across every mentor).

    It is the WRONG call for an "unassigned submissions" queue: an entry
    keeps status='submitted' even after assign_mentor() gives it a mentor
    (assigning doesn't touch status), so mentor_id=None, status='submitted'
    also matches entries someone has already picked up but not yet
    reviewed. Use get_unassigned_entries() below for a true unassigned
    queue instead."""
    query = (
        "SELECT e.id, e.entry_type, e.title, e.status, e.lesson_plan_id, e.simulation_session_id, "
        "e.submitted_at, e.reviewed_at, e.trainee_id, u.full_name, u.role FROM practicum_logbook_entries e "
        "JOIN users u ON u.id = e.trainee_id WHERE 1=1"
    )
    params: list = []
    if mentor_id is not None:
        query += " AND e.mentor_id = %s"
        params.append(mentor_id)
    if status is not None:
        query += " AND e.status = %s"
        params.append(status)
    query += " ORDER BY e.submitted_at DESC LIMIT %s"
    params.append(limit)
    cur.execute(query, tuple(params))
    out = []
    for r in cur.fetchall():
        d = _entry_row_to_dict(r[:8])
        d["trainee_id"] = str(r[8])
        d["trainee_name"] = r[9]
        d["trainee_role"] = r[10]  # the submitting author's "title" (ttc_trainee/jss_intern/etc.)
        out.append(d)
    return out


def get_unassigned_entries(cur, *, status: str | None = None, limit: int = 50) -> list[dict]:
    """Entries with NO mentor assigned yet (e.mentor_id IS NULL) -- the real
    "review queue" for a mentor deciding what to pick up. This is the fix
    for the bug where an entry stayed visible under "Unassigned submissions"
    after a mentor clicked "Assign to me": that UI was calling
    get_entries_for_mentor(mentor_id=None, status="submitted"), which (per
    that function's own docstring above) does not filter on mentor at all,
    so an entry that had just been assigned -- still status='submitted' --
    kept matching. This function filters mentor_id IS NULL explicitly."""
    query = (
        "SELECT e.id, e.entry_type, e.title, e.status, e.lesson_plan_id, e.simulation_session_id, "
        "e.submitted_at, e.reviewed_at, e.trainee_id, u.full_name, u.role FROM practicum_logbook_entries e "
        "JOIN users u ON u.id = e.trainee_id WHERE e.mentor_id IS NULL"
    )
    params: list = []
    if status is not None:
        query += " AND e.status = %s"
        params.append(status)
    query += " ORDER BY e.submitted_at DESC LIMIT %s"
    params.append(limit)
    cur.execute(query, tuple(params))
    out = []
    for r in cur.fetchall():
        d = _entry_row_to_dict(r[:8])
        d["trainee_id"] = str(r[8])
        d["trainee_name"] = r[9]
        d["trainee_role"] = r[10]
        out.append(d)
    return out


def get_comments(cur, entry_id: str) -> list[dict]:
    cur.execute(
        """
        SELECT c.id, c.author_id, u.full_name, u.role, c.comment_text, c.created_at
        FROM practicum_logbook_comments c
        JOIN users u ON u.id = c.author_id
        WHERE c.entry_id = %s ORDER BY c.created_at
        """,
        (entry_id,),
    )
    return [
        {"id": str(r[0]), "author_id": str(r[1]), "author_name": r[2], "author_role": r[3],
         "comment_text": r[4], "created_at": r[5]}
        for r in cur.fetchall()
    ]


def _entry_row_to_dict(r) -> dict:
    return {
        "id": str(r[0]), "entry_type": r[1], "title": r[2], "status": r[3],
        "lesson_plan_id": str(r[4]) if r[4] else None,
        "simulation_session_id": str(r[5]) if r[5] else None,
        "submitted_at": r[6], "reviewed_at": r[7],
    }
