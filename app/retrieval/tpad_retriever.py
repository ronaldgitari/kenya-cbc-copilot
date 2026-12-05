"""Data-access layer for Module 3 (TPAD Readiness & Portfolio Coach) --
reads/writes the tpad_* tables from app/db/migrations/006_tpad_module3_schema.sql.

Named "retriever" for consistency with governance_retriever.py /
curriculum retrieval, but there's no semantic search here: the TPAD
reference data (5 standards, 25 indicators) is small and fixed, so every
lookup below is a plain, exact query -- no embeddings, no top_k, no
grounding gate. The citation-discipline this project applies elsewhere
(exact-match codes, never fuzzy) has no real analogue here because nothing
in Module 3 is being cited back to a teacher as "the rule" -- it's the
teacher's own self-assessment data.

`cur` is a psycopg cursor throughout, same connection-sharing convention as
the rest of the project.
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


@dataclass
class Indicator:
    id: str
    standard_id: str
    ordinal: str
    description: str
    weight: float
    duplicate_of_id: str | None = None


@dataclass
class Standard:
    id: str
    standard_number: str
    title: str
    indicator_weight: float
    max_score: int | None
    indicators: list[Indicator] = field(default_factory=list)


def get_standards_with_indicators(cur) -> list[Standard]:
    """Returns all 5 TPAD standards, each with its indicators attached in
    printed (ordinal) order. This is reference data -- same result every
    call, barring a re-run of load_tpad_standards.py -- so a caller building
    a self-assessment form can just iterate this directly."""
    cur.execute(
        """
        SELECT id, standard_number, title, indicator_weight, max_score
        FROM tpad_standards
        ORDER BY standard_number
        """
    )
    standards: dict[str, Standard] = {}
    order: list[str] = []
    for row in cur.fetchall():
        sid, standard_number, title, indicator_weight, max_score = row
        standards[sid] = Standard(
            id=sid, standard_number=str(standard_number), title=title,
            indicator_weight=float(indicator_weight), max_score=max_score,
        )
        order.append(sid)

    cur.execute(
        """
        SELECT id, standard_id, ordinal, description, weight, duplicate_of_id
        FROM tpad_indicators
        ORDER BY standard_id, ordinal
        """
    )
    for row in cur.fetchall():
        iid, standard_id, ordinal, description, weight, duplicate_of_id = row
        if standard_id not in standards:
            continue
        standards[standard_id].indicators.append(
            Indicator(id=iid, standard_id=standard_id, ordinal=ordinal, description=description,
                      weight=float(weight), duplicate_of_id=duplicate_of_id)
        )

    return [standards[sid] for sid in order]


def get_or_create_appraisal_period(cur, teacher_id: str, *, tsc_no: str | None = None,
                                    designation: str | None = None, institution: str | None = None,
                                    zone: str | None = None, sub_county: str | None = None,
                                    county: str | None = None, period_start=None, period_end=None) -> str:
    """Finds the teacher's open appraisal period for this period_start/end, or
    creates one. Kept simple (no "current period" global concept) since the
    form itself is scoped by an explicit From/To date range, not a implicit
    "this school year" the code would have to infer."""
    cur.execute(
        """
        SELECT id FROM tpad_appraisal_periods
        WHERE teacher_id = %s AND period_start IS NOT DISTINCT FROM %s AND period_end IS NOT DISTINCT FROM %s
        """,
        (teacher_id, period_start, period_end),
    )
    row = cur.fetchone()
    if row:
        return row[0]

    cur.execute(
        """
        INSERT INTO tpad_appraisal_periods
            (teacher_id, tsc_no, designation, institution, zone, sub_county, county, period_start, period_end)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (teacher_id, tsc_no, designation, institution, zone, sub_county, county, period_start, period_end),
    )
    return cur.fetchone()[0]


def get_latest_appraisal_period_id(cur, teacher_id: str) -> str | None:
    """Returns the most recently CREATED appraisal period for this teacher
    (by created_at, not by period_start/end -- a teacher could back-date a
    period), or None if they have none yet. Added for the Holton/CIPP Input/
    Product telemetry signals (app/evaluation/telemetry.py), which need
    'whatever appraisal period this trainee is currently working in' without
    the caller having to already know its id -- get_or_create_appraisal_period()
    above isn't used for this because it CREATES a period on a date mismatch,
    which would silently split a trainee's TPAD data across two periods
    instead of reading whichever one they're already using."""
    cur.execute(
        "SELECT id FROM tpad_appraisal_periods WHERE teacher_id = %s ORDER BY created_at DESC LIMIT 1",
        (teacher_id,),
    )
    row = cur.fetchone()
    return str(row[0]) if row else None


def upsert_rating(cur, appraisal_period_id: str, indicator_id: str, term: str, *,
                   appraisee_rating: int | None = None, appraiser_rating: int | None = None,
                   agreed_rating: int | None = None) -> None:
    """Upserts one indicator's rating for one term. Pass only the field(s)
    being set -- COALESCE keeps whatever was already stored for the others,
    so a teacher's self-assessment pass doesn't clobber an appraiser rating
    recorded separately (or vice versa)."""
    cur.execute(
        """
        INSERT INTO tpad_ratings (appraisal_period_id, indicator_id, term,
                                   appraisee_rating, appraiser_rating, agreed_rating)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (appraisal_period_id, indicator_id, term) DO UPDATE SET
            appraisee_rating = COALESCE(EXCLUDED.appraisee_rating, tpad_ratings.appraisee_rating),
            appraiser_rating = COALESCE(EXCLUDED.appraiser_rating, tpad_ratings.appraiser_rating),
            agreed_rating = COALESCE(EXCLUDED.agreed_rating, tpad_ratings.agreed_rating),
            updated_at = now()
        """,
        (appraisal_period_id, indicator_id, term, appraisee_rating, appraiser_rating, agreed_rating),
    )


def get_ratings(cur, appraisal_period_id: str, term: str | None = None) -> dict[tuple[str, str], dict]:
    """Returns {(indicator_id, term): {appraisee_rating, appraiser_rating, agreed_rating}}
    for the given period, optionally restricted to one term."""
    if term is None:
        cur.execute(
            """
            SELECT indicator_id, term, appraisee_rating, appraiser_rating, agreed_rating
            FROM tpad_ratings WHERE appraisal_period_id = %s
            """,
            (appraisal_period_id,),
        )
    else:
        cur.execute(
            """
            SELECT indicator_id, term, appraisee_rating, appraiser_rating, agreed_rating
            FROM tpad_ratings WHERE appraisal_period_id = %s AND term = %s
            """,
            (appraisal_period_id, term),
        )
    out = {}
    for indicator_id, t, appraisee, appraiser, agreed in cur.fetchall():
        out[(indicator_id, t)] = {
            "appraisee_rating": appraisee, "appraiser_rating": appraiser, "agreed_rating": agreed,
        }
    return out


def add_evidence_note(cur, appraisal_period_id: str, indicator_id: str, term: str, note_text: str) -> str:
    cur.execute(
        """
        INSERT INTO tpad_evidence_notes (appraisal_period_id, indicator_id, term, note_text)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (appraisal_period_id, indicator_id, term, note_text),
    )
    return cur.fetchone()[0]


def get_evidence_notes(cur, appraisal_period_id: str, indicator_id: str | None = None,
                        term: str | None = None) -> list[dict]:
    query = (
        "SELECT id, indicator_id, term, note_text, created_at FROM tpad_evidence_notes "
        "WHERE appraisal_period_id = %s"
    )
    params: list = [appraisal_period_id]
    if indicator_id is not None:
        query += " AND indicator_id = %s"
        params.append(indicator_id)
    if term is not None:
        query += " AND term = %s"
        params.append(term)
    query += " ORDER BY created_at"
    cur.execute(query, tuple(params))
    return [
        {"id": r[0], "indicator_id": r[1], "term": r[2], "note_text": r[3], "created_at": r[4]}
        for r in cur.fetchall()
    ]


def upsert_learner_progress(cur, appraisal_period_id: str, term: str, subject: str, class_form: str, *,
                             previous_year_mean=None, target_mean_score=None, current_term_mean=None,
                             deviation=None) -> str:
    cur.execute(
        """
        INSERT INTO tpad_learner_progress
            (appraisal_period_id, term, subject, class_form, previous_year_mean, target_mean_score,
             current_term_mean, deviation)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (appraisal_period_id, term, subject, class_form, previous_year_mean, target_mean_score,
         current_term_mean, deviation),
    )
    return cur.fetchone()[0]


def get_learner_progress(cur, appraisal_period_id: str, term: str | None = None) -> list[dict]:
    if term is None:
        cur.execute(
            """
            SELECT subject, class_form, previous_year_mean, target_mean_score, current_term_mean, deviation, term
            FROM tpad_learner_progress WHERE appraisal_period_id = %s ORDER BY term, subject
            """,
            (appraisal_period_id,),
        )
    else:
        cur.execute(
            """
            SELECT subject, class_form, previous_year_mean, target_mean_score, current_term_mean, deviation, term
            FROM tpad_learner_progress WHERE appraisal_period_id = %s AND term = %s ORDER BY subject
            """,
            (appraisal_period_id, term),
        )
    return [
        {
            "subject": r[0], "class_form": r[1], "previous_year_mean": r[2], "target_mean_score": r[3],
            "current_term_mean": r[4], "deviation": r[5], "term": r[6],
        }
        for r in cur.fetchall()
    ]
