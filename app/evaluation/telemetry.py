"""Evaluation telemetry for Module 2 (Kraiger, Ford & Salas), targeting the
REAL evaluation_telemetry schema already in the database (an append-only
event log: one row per recorded SIGNAL, not one row per lesson plan) --
not the single-row-per-plan, fixed-column shape an earlier version of this
module assumed without ever checking the real table. That earlier
version's migration (004_add_evaluation_telemetry.sql) used CREATE TABLE IF
NOT EXISTS, which silently no-op'd against this pre-existing table instead
of erroring -- found 2026-12-04 when `evaluate-all` failed with
"column cognitive_score of relation evaluation_telemetry does not exist".
That migration file is now dead; do not apply it.

Real schema (confirmed via \\d evaluation_telemetry, 2026-12-04 -- created
by whichever earlier migration actually built this table, not
004_add_evaluation_telemetry.sql):

    id uuid, user_id uuid NOT NULL, lesson_plan_id uuid,
    scheme_of_work_id uuid, kraiger_dimension text NOT NULL
      CHECK (kraiger_dimension IN ('cognitive','skill_based','affective')),
    signal_name text NOT NULL, signal_value numeric,
    recorded_at timestamptz DEFAULT now(),
    context_signal jsonb, transfer_blocker jsonb (both reserved for
      Holton/CIPP, deferred -- see below), notes text (added by
      007_add_evaluation_telemetry_notes.sql, this session, for the one
      genuine gap: no free-text column existed for an affective comment).

No unique constraint on (lesson_plan_id, kraiger_dimension, signal_name) --
confirmed deliberate, not a missing constraint: this is an event log, so
re-running evaluate_lesson_plan() on the same plan records a NEW set of
observations rather than overwriting the old ones. That IS the actual
point of re-running it later (e.g. after a future pdf_parser fix changes
which codes exist) -- it lets a later run's cognitive signal be compared
against an earlier one to catch a plan whose citations have gone stale,
which an upsert-in-place design would have erased. So this module never
does ON CONFLICT / UPDATE -- every call is a plain INSERT.

user_id and scheme_of_work_id are read from the lesson_plans row itself
(its author_id / scheme_of_work_id columns) rather than passed in by the
caller, since lesson_plans already carries both.

MVP Plan section 6 specifies three Kraiger dimensions, built now:
  - cognitive: understanding of CBC strands and outcomes
  - skill_based: quality of the compiled scheme of work or SBA rubric
  - affective: teacher's self-reported confidence in the plan they produced
and originally deferred Holton HRD / Stufflebeam CIPP (context, readiness,
transfer) until the TIMEC/TPAD/practicum modules existed to supply that
data -- the real schema's context_signal/transfer_blocker JSONB columns
were reserved for exactly that from the start, with no fixed shape
committed at the time.

All four Holton/CIPP dimensions are now built (Context: 2026-12-04; Input/
Process/Product: 2026-12-05), each scoped deliberately narrow rather than
exhaustively:

  - context (record_context_signal): a mentor's review of a practicum
    logbook entry (Module 4) -- the supervisor check-in itself.
  - input (record_input_signal): a snapshot of a trainee's TPAD
    self-assessment standing (Module 3) at the moment they submit their
    FIRST practicum logbook entry -- "how ready were they when they
    started". Returns None (records nothing) if they have no appraisal
    period or no ratings yet -- there's no readiness to snapshot before any
    TPAD self-assessment exists.
  - product (record_product_signal): the SAME standing snapshot as input,
    but meant to be called repeatedly over time (wired to a button in the
    TPAD Self-Assessment tab) rather than once -- comparing a trainee's
    product signals against each other or against their one input baseline
    is what would show whether induction support correlates with
    improvement. Both input and product reuse _average_appraisee_rating()
    below; they differ only in WHEN they're called, not in what they
    compute.
  - process (record_process_signal): an environmental transfer blocker
    (class-size pressure, missing resources, workload) a trainee chooses to
    report. Unlike the other three, there's no existing data this reads --
    it exists purely because a trainee reported something, via a small new
    free-text box in the Practicum Logbook tab.

Schema notes: 'context' was added to kraiger_dimension's CHECK by
009_add_holton_context_signal.sql; 'input'/'process'/'product' by
010_add_holton_input_process_product_signals.sql -- all four Holton
dimensions ride in the same column as the three Kraiger ones, since this
table already doubles as a general evaluation-signal log rather than a
Kraiger-only one. practicum_logbook_entry_id (009) links a context or
process signal back to the logbook entry that produced it; new
tpad_appraisal_period_id (010) links an input or product signal back to
the appraisal period it was computed from. context_signal and
transfer_blocker (both reserved since the very first migration) are used
exactly per their names -- context_signal for context, transfer_blocker for
process -- rather than repurposed for input/product, which have no JSONB
payload of their own (signal_value, the average rating, is self-sufficient
for those two).

What each dimension actually measures, and why (read before changing the
scoring logic) -- carried over unchanged from the original design, just
re-expressed as individual signal rows instead of row-columns:

  cognitive signals: NOT a measure of the teacher's own understanding --
    the teacher hasn't written anything at the point a plan is saved, the
    co-pilot has. 'citation_verification_rate' is the fraction of
    citation-shaped codes in the plan's draft_text that verify as real,
    exact-match KICD/SBA codes, via grounding_gate.check_grounding() reused
    directly (not reimplemented), so this can never drift out of sync with
    what the grounding gate itself considers verified. Since every SAVED
    plan already passed the gate once (via authoring_copilot.py's
    self-correcting retry), this should normally read 1.0 right after a
    plan is saved -- its real value is as an ongoing INTEGRITY check,
    re-run later to catch drift (see above). 'codes_cited'/'codes_verified'
    are recorded as their own signals alongside the rate, not folded into
    it, so a later query can distinguish "0 citations" from "all citations
    verified" without re-deriving one from the other.

  skill_based signals: a first-pass structural-completeness heuristic, NOT
    a pedagogical quality judgment -- 'structural_completeness' is the
    fraction of a configurable list of expected plan components
    (_EXPECTED_SKILL_ELEMENTS) found in the draft text, case-insensitively;
    each individual element is ALSO recorded as its own
    'element_present:<name>' signal (1.0/0.0), so a later query can see
    exactly which element was missing on which plan, not just an
    aggregate score. Deliberately conservative: it can tell you a plan is
    missing an assessment section, but not whether the lesson is actually
    good. A model-graded rubric score is the natural v2 if this proves too
    coarse in practice.

  affective signal: NOT computable from stored data at all -- it's the
    teacher's own self-reported confidence, so it only exists once
    something (the Streamlit UI, eventually, or this module's CLI in the
    meantime) asks for it and calls record_affective_feedback(). Until
    that happens, no 'self_reported_confidence' signal exists for a plan
    at all -- the correct state, not a bug.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from psycopg.types.json import Json

from app.grounding.grounding_gate import check_grounding
from app.retrieval.tpad_retriever import get_latest_appraisal_period_id, get_ratings

# First-pass structural-completeness checklist for skill_based signals. Each
# key is an "expected element" of a compiled scheme of work / lesson plan;
# each value is a list of keyword variants to look for, case-insensitively,
# since KICD documents aren't consistent about phrasing (e.g. "learner is
# guided to" vs "learners are guided to"). Adjust this list freely -- it's a
# starting rubric, not a settled one.
_EXPECTED_SKILL_ELEMENTS = {
    "learning_outcome": ["learning outcome", "specific learning outcome"],
    "activity": ["activity", "activities", "learner is guided", "learners are guided"],
    "assessment": ["assessment", "assess ", "evaluate", "evaluation"],
    "materials_resources": ["materials", "resources", "resource"],
    "key_inquiry_question": ["key inquiry question", "inquiry question"],
}


def compute_cognitive(cur, draft_text: str) -> dict:
    """Fraction of citation-shaped codes in `draft_text` that verify against
    real curriculum/SBA data. require_at_least_one=False because this is a
    measurement, not a gate -- a plan citing zero codes is a valid (if
    concerning) thing to measure, not something to raise an error over."""
    result = check_grounding(cur, draft_text or "", require_at_least_one=False)
    codes_cited = len(result.citations)
    codes_verified = len(result.verified_codes)
    score = (codes_verified / codes_cited) if codes_cited else 0.0
    return {
        "cognitive_score": score,
        "cognitive_codes_cited": codes_cited,
        "cognitive_codes_verified": codes_verified,
    }


def compute_skill(draft_text: str) -> dict:
    """Structural-completeness heuristic -- see _EXPECTED_SKILL_ELEMENTS and
    the module docstring for what this is and, just as importantly, what it
    is not."""
    text_lower = (draft_text or "").lower()
    present, missing = [], []
    for element, keywords in _EXPECTED_SKILL_ELEMENTS.items():
        (present if any(kw in text_lower for kw in keywords) else missing).append(element)
    total = len(_EXPECTED_SKILL_ELEMENTS)
    score = (len(present) / total) if total else 0.0
    return {
        "skill_score": score,
        "skill_elements_present": present,
        "skill_elements_missing": missing,
    }


def _get_plan_context(cur, lesson_plan_id: str):
    """Returns (draft_text, user_id, scheme_of_work_id) for a lesson_plans
    row -- the real evaluation_telemetry schema needs user_id on every row
    (NOT NULL), which this project's lesson_plans already has as
    author_id, so it's read from there rather than asked of the caller."""
    cur.execute(
        "SELECT content, author_id, scheme_of_work_id FROM lesson_plans WHERE id = %s",
        (lesson_plan_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"No lesson_plans row with id {lesson_plan_id}")
    content, author_id, scheme_of_work_id = row
    draft_text = content.get("draft_text", "") if isinstance(content, dict) else ""
    return draft_text, author_id, scheme_of_work_id


def _insert_signal(cur, user_id, lesson_plan_id, scheme_of_work_id,
                    kraiger_dimension: str, signal_name: str, signal_value, notes=None) -> str:
    cur.execute(
        """INSERT INTO evaluation_telemetry
           (user_id, lesson_plan_id, scheme_of_work_id, kraiger_dimension,
            signal_name, signal_value, notes)
           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (user_id, lesson_plan_id, scheme_of_work_id, kraiger_dimension,
         signal_name, signal_value, notes),
    )
    return str(cur.fetchone()[0])


def evaluate_lesson_plan(cur, lesson_plan_id: str) -> dict:
    """Computes cognitive + skill_based signals for one lesson_plans row and
    records them as new rows in evaluation_telemetry (append-only -- see
    module docstring for why this does NOT upsert/overwrite a prior run)."""
    draft_text, user_id, scheme_of_work_id = _get_plan_context(cur, lesson_plan_id)

    cognitive = compute_cognitive(cur, draft_text)
    skill = compute_skill(draft_text)

    ids = [
        _insert_signal(cur, user_id, lesson_plan_id, scheme_of_work_id,
                       "cognitive", "citation_verification_rate", cognitive["cognitive_score"]),
        _insert_signal(cur, user_id, lesson_plan_id, scheme_of_work_id,
                       "cognitive", "codes_cited", cognitive["cognitive_codes_cited"]),
        _insert_signal(cur, user_id, lesson_plan_id, scheme_of_work_id,
                       "cognitive", "codes_verified", cognitive["cognitive_codes_verified"]),
        _insert_signal(cur, user_id, lesson_plan_id, scheme_of_work_id,
                       "skill_based", "structural_completeness", skill["skill_score"]),
    ]
    for element in _EXPECTED_SKILL_ELEMENTS:
        present = element in skill["skill_elements_present"]
        ids.append(_insert_signal(cur, user_id, lesson_plan_id, scheme_of_work_id,
                                   "skill_based", f"element_present:{element}", 1.0 if present else 0.0))

    return {"telemetry_ids": ids, **cognitive, **skill}


def _get_entry_context(cur, entry_id: str):
    """Returns (trainee_id, mentor_id, submitted_at, reviewed_at) for a
    practicum_logbook_entries row -- record_context_signal()'s user_id (the
    teacher being inducted, consistent with how user_id is used everywhere
    else in this module: the person the signal is ABOUT, not who triggered
    it) and its context_signal JSONB payload both come from here."""
    cur.execute(
        """SELECT trainee_id, mentor_id, submitted_at, reviewed_at
           FROM practicum_logbook_entries WHERE id = %s""",
        (entry_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"No practicum_logbook_entries row with id {entry_id}")
    return row


def record_context_signal(cur, entry_id: str, outcome: str) -> str:
    """Records a Holton/CIPP Context signal: a mentor's review of a
    practicum logbook entry (Module 4), now that Module 4 exists to supply
    this -- see this module's docstring. `outcome` must be 'reviewed' or
    'needs_revision' (the two terminal states practicum_store.
    set_entry_status() can set); call this right after that function sets
    one of those two, in the SAME transaction/cursor, not on an intermediate
    'submitted' status (there's no check-in to record yet at that point).

    Unlike the Kraiger functions above, this signal isn't a 0-1 score of
    anything -- a supervisor check-in happened or it didn't. signal_value is
    still set to 1.0 (a check-in occurred) so this slots into the same
    column every other dimension uses, rather than leaving it NULL for no
    real reason; the actual content -- who reviewed it, what they decided,
    how long it took -- lives in context_signal's JSONB payload instead.
    """
    if outcome not in ("reviewed", "needs_revision"):
        raise ValueError("outcome must be 'reviewed' or 'needs_revision'")

    trainee_id, mentor_id, submitted_at, reviewed_at = _get_entry_context(cur, entry_id)
    days_to_review = None
    if submitted_at is not None and reviewed_at is not None:
        days_to_review = round((reviewed_at - submitted_at).total_seconds() / 86400, 2)

    context_payload = Json({
        "mentor_id": str(mentor_id) if mentor_id else None,
        "review_outcome": outcome,
        "days_to_review": days_to_review,
    })

    cur.execute(
        """INSERT INTO evaluation_telemetry
           (user_id, kraiger_dimension, signal_name, signal_value,
            practicum_logbook_entry_id, context_signal)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
        (trainee_id, "context", "mentor_review_checkin", 1.0, entry_id, context_payload),
    )
    return str(cur.fetchone()[0])


def _average_appraisee_rating(cur, appraisal_period_id: str) -> float | None:
    """Average self-rating across every TPAD indicator rated so far in this
    appraisal period (any term). The same simple 'where do they currently
    stand' metric record_input_signal() and record_product_signal() both
    use -- they differ only in when they're called, not in what they
    compute. Returns None if nothing has been self-rated yet."""
    ratings = get_ratings(cur, appraisal_period_id, term=None)
    values = [r["appraisee_rating"] for r in ratings.values() if r["appraisee_rating"] is not None]
    return round(sum(values) / len(values), 2) if values else None


def record_input_signal(cur, trainee_id: str) -> str | None:
    """Records a Holton/CIPP Input signal: a snapshot of this trainee's TPAD
    self-assessment standing at the moment they begin practicum. Call this
    from the practicum logbook's entry-creation call site, guarded so it
    only fires on a trainee's FIRST entry (see streamlit_app.py's wiring) --
    repeated calls would just mean 'readiness' no longer means 'at the
    start'.

    Looks up the trainee's appraisal period itself via
    get_latest_appraisal_period_id() rather than requiring the caller to
    pass one -- the practicum logbook has no reason to already know a
    trainee's TPAD appraisal_period_id. Returns None (records nothing) if
    the trainee has no appraisal period yet, or has one but nothing rated --
    there's no readiness to snapshot in either case, not a bug."""
    appraisal_period_id = get_latest_appraisal_period_id(cur, trainee_id)
    if appraisal_period_id is None:
        return None
    avg = _average_appraisee_rating(cur, appraisal_period_id)
    if avg is None:
        return None
    cur.execute(
        """INSERT INTO evaluation_telemetry
           (user_id, kraiger_dimension, signal_name, signal_value, tpad_appraisal_period_id)
           VALUES (%s, %s, %s, %s, %s) RETURNING id""",
        (trainee_id, "input", "tpad_readiness_snapshot", avg, appraisal_period_id),
    )
    return str(cur.fetchone()[0])


def record_product_signal(cur, trainee_id: str) -> str | None:
    """Records a Holton/CIPP Product signal: the same TPAD-standing snapshot
    as record_input_signal() (see _average_appraisee_rating()), but meant to
    be called repeatedly over time -- wired to a button in the TPAD
    Self-Assessment tab, so a teacher/mentor can record a fresh snapshot
    whenever they check standing, rather than once at the start. Comparing
    a trainee's product signals against each other, or against their one
    input baseline, is what would show whether induction support correlates
    with improvement. Returns None under the same conditions as
    record_input_signal()."""
    appraisal_period_id = get_latest_appraisal_period_id(cur, trainee_id)
    if appraisal_period_id is None:
        return None
    avg = _average_appraisee_rating(cur, appraisal_period_id)
    if avg is None:
        return None
    cur.execute(
        """INSERT INTO evaluation_telemetry
           (user_id, kraiger_dimension, signal_name, signal_value, tpad_appraisal_period_id)
           VALUES (%s, %s, %s, %s, %s) RETURNING id""",
        (trainee_id, "product", "tpad_standing_snapshot", avg, appraisal_period_id),
    )
    return str(cur.fetchone()[0])


def record_process_signal(cur, trainee_id: str, blocker_text: str, categories: list[str] | None = None) -> str:
    """Records a Holton/CIPP Process signal: an environmental transfer
    blocker (class-size pressure, missing resources, workload, etc.) a
    trainee chooses to report. Unlike the other three dimensions, there is
    no existing data this reads -- it exists purely because a trainee typed
    something into the small free-text box this is wired to in the
    Practicum Logbook tab, so (unlike the others) this always records
    something; there's no 'nothing to report yet' state to return None for,
    since the caller only calls this once the trainee has actually
    submitted text.

    transfer_blocker is the JSONB column reserved for exactly this since
    the very first migration -- used by its own name here, not repurposed
    the way it would have been for input/product."""
    payload = Json({"categories": categories or [], "text": blocker_text})
    cur.execute(
        """INSERT INTO evaluation_telemetry
           (user_id, kraiger_dimension, signal_name, signal_value, transfer_blocker)
           VALUES (%s, %s, %s, %s, %s) RETURNING id""",
        (trainee_id, "process", "transfer_blocker_reported", 1.0, payload),
    )
    return str(cur.fetchone()[0])


def get_reported_blockers(cur, limit: int = 100) -> list[dict]:
    """Read-only counterpart to record_process_signal() -- Process-dimension
    transfer blockers trainees have reported, most recent first, joined
    against users for display. Added because these were write-only until
    now: recorded into evaluation_telemetry on submission, but nothing read
    them back for a mentor or admin to actually see (2026-12-05 request)."""
    cur.execute(
        """
        SELECT et.id, et.user_id, u.full_name, u.role, et.transfer_blocker, et.recorded_at
        FROM evaluation_telemetry et
        JOIN users u ON u.id = et.user_id
        WHERE et.kraiger_dimension = 'process'
        ORDER BY et.recorded_at DESC
        LIMIT %s
        """,
        (limit,),
    )
    out = []
    for r in cur.fetchall():
        payload = r[4] or {}
        out.append({
            "id": str(r[0]),
            "trainee_id": str(r[1]),
            "trainee_name": r[2],
            "trainee_role": r[3],
            "categories": payload.get("categories", []),
            "text": payload.get("text", ""),
            "recorded_at": r[5],
        })
    return out


def record_affective_feedback(cur, lesson_plan_id: str, confidence: int, comment: str = "") -> str:
    """Records a teacher's self-reported confidence (1-5) as a new
    'affective'/'self_reported_confidence' signal row, with the comment (if
    any) in the notes column. Safe to call before or after
    evaluate_lesson_plan() -- it's an independent new row either way, never
    an update to one that already exists."""
    if not 1 <= confidence <= 5:
        raise ValueError("confidence must be between 1 and 5")
    _, user_id, scheme_of_work_id = _get_plan_context(cur, lesson_plan_id)
    return _insert_signal(cur, user_id, lesson_plan_id, scheme_of_work_id,
                           "affective", "self_reported_confidence", confidence,
                           notes=comment or None)


if __name__ == "__main__":
    import argparse

    import psycopg

    from app.config import load_config

    parser = argparse.ArgumentParser(description="Compute or record evaluation telemetry signals for a lesson plan.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_evaluate = subparsers.add_parser("evaluate", help="Compute cognitive + skill_based signals for one plan")
    p_evaluate.add_argument("lesson_plan_id")

    subparsers.add_parser("evaluate-all", help="Compute cognitive + skill_based signals for every lesson plan")

    p_affective = subparsers.add_parser("affective", help="Record a teacher's self-reported confidence (1-5)")
    p_affective.add_argument("lesson_plan_id")
    p_affective.add_argument("confidence", type=int)
    p_affective.add_argument("--comment", default="")

    p_context = subparsers.add_parser(
        "context", help="Record a Holton/CIPP Context signal for a reviewed practicum logbook entry"
    )
    p_context.add_argument("entry_id")
    p_context.add_argument("outcome", choices=["reviewed", "needs_revision"])

    p_input = subparsers.add_parser(
        "input", help="Record a Holton/CIPP Input signal (TPAD readiness snapshot) for a trainee"
    )
    p_input.add_argument("trainee_id")

    p_product = subparsers.add_parser(
        "product", help="Record a Holton/CIPP Product signal (TPAD standing snapshot) for a trainee"
    )
    p_product.add_argument("trainee_id")

    p_process = subparsers.add_parser(
        "process", help="Record a Holton/CIPP Process signal (a reported transfer blocker) for a trainee"
    )
    p_process.add_argument("trainee_id")
    p_process.add_argument("blocker_text")
    p_process.add_argument("--category", action="append", dest="categories", default=[])

    args = parser.parse_args()
    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            if args.command == "evaluate":
                print(evaluate_lesson_plan(cur, args.lesson_plan_id))
            elif args.command == "evaluate-all":
                cur.execute("SELECT id FROM lesson_plans ORDER BY created_at")
                for (plan_id,) in cur.fetchall():
                    result = evaluate_lesson_plan(cur, str(plan_id))
                    print(f"{plan_id}: cognitive={result['cognitive_score']:.2f} "
                          f"({result['cognitive_codes_verified']}/{result['cognitive_codes_cited']} verified), "
                          f"skill={result['skill_score']:.2f} "
                          f"(missing: {result['skill_elements_missing'] or 'none'})")
            elif args.command == "affective":
                telemetry_id = record_affective_feedback(cur, args.lesson_plan_id, args.confidence, args.comment)
                print(f"Recorded confidence={args.confidence} for plan {args.lesson_plan_id} (signal id {telemetry_id})")
            elif args.command == "context":
                telemetry_id = record_context_signal(cur, args.entry_id, args.outcome)
                print(f"Recorded context signal (outcome={args.outcome}) for entry {args.entry_id} "
                      f"(signal id {telemetry_id})")
            elif args.command == "input":
                telemetry_id = record_input_signal(cur, args.trainee_id)
                if telemetry_id is None:
                    print(f"Nothing recorded -- trainee {args.trainee_id} has no appraisal period "
                          f"or no ratings yet.")
                else:
                    print(f"Recorded input signal for trainee {args.trainee_id} (signal id {telemetry_id})")
            elif args.command == "product":
                telemetry_id = record_product_signal(cur, args.trainee_id)
                if telemetry_id is None:
                    print(f"Nothing recorded -- trainee {args.trainee_id} has no appraisal period "
                          f"or no ratings yet.")
                else:
                    print(f"Recorded product signal for trainee {args.trainee_id} (signal id {telemetry_id})")
            elif args.command == "process":
                telemetry_id = record_process_signal(cur, args.trainee_id, args.blocker_text, args.categories)
                print(f"Recorded process signal for trainee {args.trainee_id} (signal id {telemetry_id})")
