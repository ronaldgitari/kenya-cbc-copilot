"""The trainer-authored, knowledge-base-grounded Training Simulator
(migration 018) -- the second mode inside the renamed "Training Simulator"
tab, alongside the original freeform classroom roleplay simulator
(app.authoring.classroom_simulator, unchanged).

WHY THIS IS A SEPARATE MODULE, NOT A ROLEPLAY VARIANT: the roleplay
simulator deliberately has no grounding gate (there is no fixed practicum
rubric to check a roleplay character's lines against -- see
classroom_simulator.py's own docstring). This module is the opposite case:
a trainer scopes a scenario to specific already-ingested governance/
regulatory instrument(s) (training_scenario_instruments), and EVERY question
the AI poses and EVERY piece of feedback it gives on a trainee's answer is
run through the exact same trust boundary Module 1 uses --
app.retrieval.governance_retriever.search_passages() for retrieval,
app.grounding.governance_grounding_gate.check_grounding() for the citation
check -- nothing new is invented at the grounding layer, only the prompts
and the question-by-question flow are new here.

FLOW: a trainer creates a scenario (create_scenario) scoped to N whole
instruments with a fixed number of questions and one due date, and pushes
it to one or more existing trainees (assign_scenario) -- one
training_scenario_assignments row per trainee. A trainee works through their
assignment one question at a time (get_or_start_question ->
submit_answer -> ... -> completed): the AI poses a question grounded in the
scenario's scope, the trainee answers in free text, the AI gives grounded
feedback on that answer, then the next question is generated, until
num_questions is reached and the assignment is marked 'completed'. Both the
question text and the feedback text are checked by check_grounding()
independently (same corrective-retry pattern as governance_copilot
.answer_question) before either is shown or saved -- a question or a piece
of feedback that cites a fabricated or silently-superseded code is retried,
never shown as-is.

LANGUAGE, THROUGHOUT: every system prompt here explicitly asks for clear,
plain, non-technical language -- this is read by both experienced staff and
people with no background in the subject, during a live training event, so
jargon that Module 1's teacher-facing co-pilot can get away with is
deliberately dialled back further here.

"Overdue" is never stored -- see migration 018's own note on why it's
computed in application code (_assignment_status_label below) instead.

PERFORMANCE SUMMARY (migration 019, added 2026-12-14): once an assignment
is completed, both the trainer and the trainee can see the SAME grounded
synthesis -- overall how the trainee did, and specific areas to work on --
generated once (lazily, on first view by either party -- see
get_or_generate_summary) and cached on training_scenario_assignments rather
than regenerated every time someone opens it. Mirrors
classroom_simulator.generate_mentor_remarks()'s own grounding discipline
(require_at_least_one=False -- a scenario where every answer was already
spot-on may legitimately need no new citation beyond what each per-question
feedback already cited), but unlike that module's two-audience split
(ungrounded trainee feedback vs. grounded mentor remarks), THIS summary is
grounded for both audiences -- there is no separate, lower-trust version for
the trainee, since the whole point of this module (unlike the roleplay
simulator) is that nothing shown to either party is left ungrounded.
"""
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from psycopg.types.json import Json

from app.gateway.model_gateway import ModelGateway
from app.grounding.governance_grounding_gate import GroundingResult, check_grounding
from app.i18n.translate import translate_to_kiswahili
from app.privacy.redact import redact
from app.retrieval.governance_retriever import search_passages

_QUESTION_SYSTEM_PROMPT = """You are writing ONE assessment question for a training event run by a Kenyan \
organization's trainer. The person answering may be completely new to this subject, or very experienced -- \
write in clear, plain, everyday language with NO jargon, legal phrasing, or unexplained abbreviations, so \
either kind of person understands exactly what is being asked.

Training objective: {title}
What this training is about: {description}

You are given REAL excerpts from the organization's own governance/regulatory documents. Base your question \
ONLY on these excerpts -- do not test anything that isn't actually in them.

Rules, strictly:
1. Write exactly ONE question that tests real understanding of a specific point in the excerpts below -- not \
a yes/no question, and not a question that can be answered without having understood the point (e.g. prefer \
"what should a teacher do if..." over "is there a rule about...").
2. Cite the excerpt your question is drawn from EXACTLY as given, inline, in this literal format: a code like \
{example_code}.
3. Never invent a code, and never cite a code that isn't in the excerpts below.
4. If an excerpt is marked [SUPERSEDED], do not base a question on it as if it were current -- use a \
non-superseded excerpt instead.
5. Do not repeat the topic of any question already asked in this scenario (listed below, if any).
6. Output ONLY the question itself -- no preamble, no "Question 1:", no answer key.

Questions already asked in this scenario (do not repeat their topic):
{previous_questions}

Governance excerpts:
{context_block}
"""

_FEEDBACK_SYSTEM_PROMPT = """You are giving feedback to someone during a training event, on their answer to \
one assessment question. They may be completely new to this subject or very experienced -- write in clear, \
plain, everyday language with NO jargon, legal phrasing, or unexplained abbreviations.

Question they were asked: {question_text}
Their answer: {answer_text}

You are given REAL excerpts from the organization's own governance/regulatory documents that the question was \
drawn from. Base your feedback ONLY on these excerpts.

Rules, strictly:
1. Say plainly whether their answer is correct, partly correct, or incorrect, and explain why in simple terms \
-- this is feedback on their understanding and approach, not a pass/fail score.
2. Whenever you state something from a specific excerpt, cite its code EXACTLY as given, inline, in this \
literal format: a code like {example_code}.
3. Never invent a code, and never cite a code that isn't in the excerpts below.
4. If an excerpt is marked [SUPERSEDED], do not present it as current -- say so if you must mention it.
5. Keep it encouraging and constructive, even when the answer was wrong -- this is coaching during training, \
not a final judgement.

Governance excerpts:
{context_block}
"""

# Shown to BOTH the trainer and the trainee once a scenario is completed --
# see module docstring on why this (unlike classroom_simulator's mentor
# remarks) has no separate, lower-trust version for either audience.
_SUMMARY_SYSTEM_PROMPT = """You are writing a short performance summary after someone finished a training \
scenario made up of several questions. This will be read by BOTH the trainer AND the trainee themselves -- \
write in clear, plain, everyday language with NO jargon, legal phrasing, or unexplained abbreviations, and \
keep it respectful and constructive (the trainee reads this too).

Training objective: {title}
What this training was about: {description}

Here is the full attempt -- every question asked, what they answered, and the feedback already given on each:
{transcript_text}

You are given REAL excerpts from the organization's own governance/regulatory documents this scenario was \
scoped to. Base anything you cite ONLY on these excerpts.

Rules, strictly:
1. Write a short overall summary (1-2 sentences) of how they did, then 2-4 specific, concrete areas to work \
on with them -- or, if they answered everything well, say so plainly and name what they clearly understood \
well instead of inventing a weakness.
2. Whenever a remark connects to one of the governance excerpts below, cite its code EXACTLY as given, \
inline, in this literal format: a code like {example_code}.
3. Never invent a code, and never cite a code that isn't in the excerpts below. If a remark doesn't connect \
to any excerpt, that's fine -- give it as general reasoning with no citation, rather than forcing one.
4. If an excerpt is marked [SUPERSEDED], do not present it as current -- say so if you must mention it.
5. This is coaching, not a score or a pass/fail verdict -- never present it as one.

Governance excerpts:
{context_block}
"""

# Used when retrieval found nothing relevant at all -- same reasoning as
# classroom_simulator._MENTOR_REMARKS_NO_EXCERPTS_PROMPT (shouldn't really
# happen here, since the scenario was scoped to instruments that DID ground
# every question/feedback already, but kept as an honest fallback rather
# than handing the model a citation-shaped template with nothing to fill it
# from).
_SUMMARY_NO_EXCERPTS_PROMPT = """You are writing a short performance summary after someone finished a \
training scenario made up of several questions. This will be read by BOTH the trainer AND the trainee \
themselves -- write in clear, plain, everyday language, and keep it respectful and constructive.

Training objective: {title}
What this training was about: {description}

Here is the full attempt -- every question asked, what they answered, and the feedback already given on each:
{transcript_text}

Rules, strictly:
1. Write a short overall summary (1-2 sentences) of how they did, then 2-4 specific, concrete areas to work \
on with them, based on the attempt above -- or, if they answered everything well, say so plainly.
2. Do NOT reference, name, or invent any citation code or regulation -- there is nothing real to cite here, \
so don't manufacture something that looks like one.
3. This is coaching, not a score or a pass/fail verdict -- never present it as one.
"""


@dataclass
class QuestionResult:
    assignment_id: str
    question_number: int
    total_questions: int
    question_text: str
    citations: list[str] = field(default_factory=list)
    grounded: bool = True
    completed: bool = False  # True only when the assignment was already fully completed (no new question)


@dataclass
class FeedbackResult:
    feedback_text: str
    citations: list[str] = field(default_factory=list)
    grounded: bool = True
    completed: bool = False           # True once this was the last question
    next_question: QuestionResult | None = None


def _build_context_block(passages: list[dict]) -> str:
    """Same labelled-excerpt format governance_copilot._build_context_block()
    builds -- kept as its own copy (see classroom_simulator.py's identical
    choice and comment) since the format itself must stay identical to what
    check_grounding() expects."""
    blocks = []
    for p in passages:
        flags = []
        if p.get("status") == "superseded":
            if p.get("replacement_citation_code"):
                flags.append(f"SUPERSEDED, replaced by {p['replacement_citation_code']}")
            else:
                flags.append("SUPERSEDED")
        if p.get("is_partial_amendment"):
            flags.append("PARTIAL AMENDMENT")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        if p.get("kind") == "schedule":
            locator = f"({p['instrument_short_name']}, schedule)"
        else:
            locator = f"({p['instrument_short_name']}, Reg {p['regulation_number']})"
        blocks.append(f"[{p['citation_code']}]{flag_str} {p['margin_title']} {locator}\n{p['passage_text']}")
    return "\n\n".join(blocks)


def _retrieve_scoped_passages(cur, query_text: str, instrument_short_names: list[str], *, top_k: int) -> list[dict]:
    """Runs search_passages() once per instrument in scope and merges the
    results, de-duplicated by passage_id, sorted by distance, capped at
    top_k total -- search_passages() itself only ever filters to ONE
    instrument at a time, so a multi-instrument scope (training_scenario_
    instruments can list more than one) is merged here the same way
    classroom_simulator._retrieve_merged_passages() merges across queries."""
    by_passage_id: dict = {}
    for short_name in instrument_short_names:
        for p in search_passages(cur, query_text, top_k=top_k, instrument_short_name=short_name):
            existing = by_passage_id.get(p["passage_id"])
            if existing is None or p["distance"] < existing["distance"]:
                by_passage_id[p["passage_id"]] = p
    return sorted(by_passage_id.values(), key=lambda p: p["distance"])[:top_k]


def create_scenario(cur, *, trainer_id: str, title: str, description: str, num_questions: int,
                     due_date: date, instrument_short_names: list[str]) -> str:
    """Creates a training_scenarios row scoped to the given (already-
    ingested) instruments. Does not assign it to anyone -- see
    assign_scenario()."""
    if not instrument_short_names:
        raise ValueError("A scenario must be scoped to at least one knowledge-base instrument.")
    cur.execute(
        "INSERT INTO training_scenarios (created_by, title, description, num_questions, due_date) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (trainer_id, title.strip(), description.strip(), num_questions, due_date),
    )
    scenario_id = str(cur.fetchone()[0])
    cur.execute(
        "SELECT id FROM regulatory_instruments WHERE short_name = ANY(%s)",
        (instrument_short_names,),
    )
    instrument_ids = [str(r[0]) for r in cur.fetchall()]
    for instrument_id in instrument_ids:
        cur.execute(
            "INSERT INTO training_scenario_instruments (scenario_id, instrument_id) VALUES (%s, %s)",
            (scenario_id, instrument_id),
        )
    return scenario_id


def assign_scenario(cur, scenario_id: str, trainee_ids: list[str]) -> list[str]:
    """Pushes an existing scenario to one or more trainees -- one assignment
    row each, idempotent (re-assigning someone already assigned is a no-op,
    not a duplicate/error) since a trainer may re-open this tab and push to
    an overlapping list."""
    assignment_ids = []
    for trainee_id in trainee_ids:
        cur.execute(
            "INSERT INTO training_scenario_assignments (scenario_id, trainee_id) VALUES (%s, %s) "
            "ON CONFLICT (scenario_id, trainee_id) DO UPDATE SET scenario_id = EXCLUDED.scenario_id "
            "RETURNING id",
            (scenario_id, trainee_id),
        )
        assignment_ids.append(str(cur.fetchone()[0]))
    return assignment_ids


def list_trainees(cur) -> list[dict]:
    """Existing trainees a trainer can pick from (for v1 -- see module
    docstring: no security-group targeting yet). Same two roles the
    roleplay simulator's own "Your role" field offers."""
    cur.execute(
        "SELECT id, full_name, role FROM users WHERE role IN ('ttc_trainee', 'jss_intern') "
        "ORDER BY full_name"
    )
    return [{"id": str(r[0]), "full_name": r[1], "role": r[2]} for r in cur.fetchall()]


def list_scenarios_by_trainer(cur, trainer_id: str) -> list[dict]:
    """For the authoring tab's own "scenarios I've created" view -- each
    with how many trainees it's been pushed to and a simple completion
    count, so a trainer can see at a glance whether anyone still needs a
    nudge, without opening each trainee's view."""
    cur.execute(
        """
        SELECT s.id, s.title, s.description, s.num_questions, s.due_date, s.created_at,
               COUNT(a.id) AS assigned_count,
               COUNT(a.id) FILTER (WHERE a.status = 'completed') AS completed_count
        FROM training_scenarios s
        LEFT JOIN training_scenario_assignments a ON a.scenario_id = s.id
        WHERE s.created_by = %s
        GROUP BY s.id
        ORDER BY s.created_at DESC
        """,
        (trainer_id,),
    )
    return [
        {
            "id": str(r[0]), "title": r[1], "description": r[2], "num_questions": r[3],
            "due_date": r[4], "created_at": r[5], "assigned_count": r[6], "completed_count": r[7],
        }
        for r in cur.fetchall()
    ]


def _assignment_status_label(status: str, due_date: date) -> str:
    """'pending' / 'in_progress' / 'completed' are the stored states;
    'overdue' is derived here, never stored -- see module docstring."""
    if status != "completed" and due_date < date.today():
        return "overdue"
    return status


def list_assigned_scenarios(cur, trainee_id: str) -> list[dict]:
    """For the trainee-facing "Assigned scenario" picker -- each scenario
    pushed to this trainee, with a computed display status (pending /
    in_progress / completed / overdue)."""
    cur.execute(
        """
        SELECT a.id, s.id, s.title, s.description, s.num_questions, s.due_date, s.created_at, a.status
        FROM training_scenario_assignments a
        JOIN training_scenarios s ON s.id = a.scenario_id
        WHERE a.trainee_id = %s
        ORDER BY s.due_date ASC, s.created_at DESC
        """,
        (trainee_id,),
    )
    rows = []
    for r in cur.fetchall():
        (assignment_id, scenario_id, title, description, num_questions, due_date, created_at, status) = r
        rows.append({
            "assignment_id": str(assignment_id), "scenario_id": str(scenario_id), "title": title,
            "description": description, "num_questions": num_questions, "due_date": due_date,
            "created_at": created_at, "status": status,
            "display_status": _assignment_status_label(status, due_date),
        })
    return rows


def _load_assignment(cur, assignment_id: str) -> dict:
    cur.execute(
        """
        SELECT a.scenario_id, a.trainee_id, a.status, s.title, s.description, s.num_questions
        FROM training_scenario_assignments a
        JOIN training_scenarios s ON s.id = a.scenario_id
        WHERE a.id = %s
        """,
        (assignment_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"No training_scenario_assignments row found for id {assignment_id!r}")
    scenario_id, trainee_id, status, title, description, num_questions = row
    cur.execute(
        "SELECT ri.short_name FROM training_scenario_instruments tsi "
        "JOIN regulatory_instruments ri ON ri.id = tsi.instrument_id WHERE tsi.scenario_id = %s",
        (scenario_id,),
    )
    instrument_short_names = [r[0] for r in cur.fetchall()]
    return {
        "scenario_id": str(scenario_id), "trainee_id": str(trainee_id), "status": status,
        "title": title, "description": description, "num_questions": num_questions,
        "instrument_short_names": instrument_short_names,
    }


def _generate_question(cur, gateway: ModelGateway, scenario: dict, previous_questions: list[str],
                        *, top_k: int = 6, max_attempts: int = 2,
                        language: str = "en") -> tuple[str, list[str], bool]:
    """Retrieves passages scoped to the scenario's instruments, generates
    ONE grounded question, and verifies its citation(s) before returning.
    Returns (question_text, verified_citation_codes, grounded)."""
    query_text = f"{scenario['title']}\n\n{scenario['description']}"
    passages = _retrieve_scoped_passages(
        cur, query_text, scenario["instrument_short_names"], top_k=top_k,
    )
    if not passages:
        # Shouldn't happen for an instrument that was actually ingested -- fail loudly rather than
        # save a blank/ungrounded question, same discipline as governance_copilot.answer_question's
        # empty-passages case (which returns grounded=False rather than asking anyway).
        raise RuntimeError(
            f"No passages found for instrument(s) {scenario['instrument_short_names']!r} -- cannot "
            f"generate a grounded question for this scenario."
        )

    retrieved_codes = [p["citation_code"] for p in passages]
    context_block = _build_context_block(passages)
    example_code = retrieved_codes[0]
    previous_block = "\n".join(f"- {q}" for q in previous_questions) or "(none yet)"
    system_prompt = _QUESTION_SYSTEM_PROMPT.format(
        example_code=example_code, title=redact(scenario["title"]),
        description=redact(scenario["description"]), previous_questions=previous_block,
        context_block=context_block,
    )
    user_prompt = "Write the question now."

    grounding_result: GroundingResult | None = None
    question_text = ""
    for attempt in range(1, max_attempts + 1):
        response = gateway.complete(system_prompt, user_prompt)
        question_text = response.text.strip()
        grounding_result = check_grounding(cur, question_text, require_at_least_one=True,
                                           allow_superseded=False)
        if grounding_result.ok:
            break
        if attempt < max_attempts:
            fabricated = grounding_result.fabricated_codes
            correction_parts = []
            if fabricated:
                correction_parts.append(f"it cited code(s) {fabricated} which do NOT exist")
            if not grounding_result.citations:
                correction_parts.append("it cited no code at all")
            correction = (
                f"Your previous question was rejected: {'; '.join(correction_parts)}. "
                f"Only these codes are valid: {retrieved_codes}. Rewrite the question using one of them, "
                f"in the exact format {example_code}."
            )
            user_prompt = f"Write the question now.\n\n[System correction]: {correction}"

    if language == "sw" and question_text:
        question_text = translate_to_kiswahili(gateway, question_text)

    return question_text, grounding_result.verified_codes, grounding_result.ok


def _generate_feedback(cur, gateway: ModelGateway, question_text: str, answer_text: str,
                        instrument_short_names: list[str], *, top_k: int = 6, max_attempts: int = 2,
                        language: str = "en") -> tuple[str, list[str], bool]:
    """Retrieves passages for THIS question+answer pair fresh (not reused
    from question generation -- see module docstring), generates grounded
    feedback, and verifies it before returning."""
    query_text = f"{question_text}\n\nTheir answer: {answer_text}"
    passages = _retrieve_scoped_passages(cur, query_text, instrument_short_names, top_k=top_k)
    if not passages:
        # Same reasoning as _generate_question's identical guard above.
        raise RuntimeError(
            f"No passages found for instrument(s) {instrument_short_names!r} -- cannot generate "
            f"grounded feedback for this answer."
        )

    retrieved_codes = [p["citation_code"] for p in passages]
    context_block = _build_context_block(passages)
    example_code = retrieved_codes[0]
    system_prompt = _FEEDBACK_SYSTEM_PROMPT.format(
        example_code=example_code, question_text=redact(question_text),
        answer_text=redact(answer_text), context_block=context_block,
    )
    user_prompt = "Give your feedback now."

    grounding_result: GroundingResult | None = None
    feedback_text = ""
    for attempt in range(1, max_attempts + 1):
        response = gateway.complete(system_prompt, user_prompt)
        feedback_text = response.text.strip()
        grounding_result = check_grounding(cur, feedback_text, require_at_least_one=True,
                                           allow_superseded=False)
        if grounding_result.ok:
            break
        if attempt < max_attempts:
            fabricated = grounding_result.fabricated_codes
            correction_parts = []
            if fabricated:
                correction_parts.append(f"it cited code(s) {fabricated} which do NOT exist")
            if not grounding_result.citations:
                correction_parts.append("it cited no code at all")
            correction = (
                f"Your previous feedback was rejected: {'; '.join(correction_parts)}. "
                f"Only these codes are valid: {retrieved_codes}. Rewrite it using one of them, "
                f"in the exact format {example_code}."
            )
            user_prompt = f"Give your feedback now.\n\n[System correction]: {correction}"

    if language == "sw" and feedback_text:
        feedback_text = translate_to_kiswahili(gateway, feedback_text)

    return feedback_text, grounding_result.verified_codes, grounding_result.ok


def _save_question(cur, assignment_id: str, question_number: int, question_text: str,
                    citations: list[str], grounded: bool) -> None:
    cur.execute(
        "INSERT INTO training_scenario_responses "
        "(assignment_id, question_number, question_text, question_citations, question_grounded) "
        "VALUES (%s, %s, %s, %s, %s)",
        (assignment_id, question_number, question_text, Json(citations), grounded),
    )


def get_or_start_question(cur, gateway: ModelGateway, assignment_id: str, *,
                           language: str = "en") -> QuestionResult:
    """Returns the current open (unanswered) question for this assignment,
    generating and saving question #1 if nothing has been asked yet, or
    resuming the same unanswered question if the trainee left mid-question
    (e.g. a previous Streamlit rerun) -- same resume-from-the-DB pattern as
    classroom_simulator's transcript. Returns completed=True (with no new
    question) if every question has already been answered."""
    assignment = _load_assignment(cur, assignment_id)
    if assignment["status"] == "completed":
        return QuestionResult(
            assignment_id=assignment_id, question_number=assignment["num_questions"],
            total_questions=assignment["num_questions"], question_text="", completed=True,
        )

    cur.execute(
        "SELECT question_number, question_text, question_citations, question_grounded, trainee_answer "
        "FROM training_scenario_responses WHERE assignment_id = %s ORDER BY question_number DESC LIMIT 1",
        (assignment_id,),
    )
    row = cur.fetchone()
    if row is not None and row[4] is None:
        # Resume the same unanswered question rather than generating a new one.
        q_num, q_text, q_citations, q_grounded, _ = row
        return QuestionResult(
            assignment_id=assignment_id, question_number=q_num,
            total_questions=assignment["num_questions"], question_text=q_text,
            citations=q_citations or [], grounded=q_grounded,
        )

    # Nothing open -- generate question #1 (row is None) and mark the
    # assignment in_progress.
    cur.execute(
        "UPDATE training_scenario_assignments SET status = 'in_progress', "
        "started_at = COALESCE(started_at, now()) WHERE id = %s AND status = 'pending'",
        (assignment_id,),
    )
    question_text, citations, grounded = _generate_question(cur, gateway, assignment, [], language=language)
    _save_question(cur, assignment_id, 1, question_text, citations, grounded)
    return QuestionResult(
        assignment_id=assignment_id, question_number=1, total_questions=assignment["num_questions"],
        question_text=question_text, citations=citations, grounded=grounded,
    )


def submit_answer(cur, gateway: ModelGateway, assignment_id: str, answer_text: str, *,
                   language: str = "en") -> FeedbackResult:
    """Grades (via grounded feedback, not a score) the current open
    question's answer, then either generates the next question or marks the
    assignment completed if this was the last one."""
    assignment = _load_assignment(cur, assignment_id)
    cur.execute(
        "SELECT question_number, question_text FROM training_scenario_responses "
        "WHERE assignment_id = %s AND trainee_answer IS NULL "
        "ORDER BY question_number DESC LIMIT 1",
        (assignment_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"No open question to answer for assignment {assignment_id!r}")
    question_number, question_text = row

    feedback_text, feedback_citations, feedback_grounded = _generate_feedback(
        cur, gateway, question_text, answer_text, assignment["instrument_short_names"], language=language,
    )

    cur.execute(
        "UPDATE training_scenario_responses SET trainee_answer = %s, feedback_text = %s, "
        "feedback_citations = %s, feedback_grounded = %s, answered_at = now() "
        "WHERE assignment_id = %s AND question_number = %s",
        (answer_text, feedback_text, Json(feedback_citations), feedback_grounded,
         assignment_id, question_number),
    )

    if question_number >= assignment["num_questions"]:
        cur.execute(
            "UPDATE training_scenario_assignments SET status = 'completed', completed_at = now() WHERE id = %s",
            (assignment_id,),
        )
        return FeedbackResult(
            feedback_text=feedback_text, citations=feedback_citations, grounded=feedback_grounded,
            completed=True, next_question=None,
        )

    cur.execute(
        "SELECT question_text FROM training_scenario_responses WHERE assignment_id = %s ORDER BY question_number",
        (assignment_id,),
    )
    previous_questions = [r[0] for r in cur.fetchall()]
    next_text, next_citations, next_grounded = _generate_question(
        cur, gateway, assignment, previous_questions, language=language,
    )
    next_number = question_number + 1
    _save_question(cur, assignment_id, next_number, next_text, next_citations, next_grounded)

    return FeedbackResult(
        feedback_text=feedback_text, citations=feedback_citations, grounded=feedback_grounded,
        completed=False,
        next_question=QuestionResult(
            assignment_id=assignment_id, question_number=next_number,
            total_questions=assignment["num_questions"], question_text=next_text,
            citations=next_citations, grounded=next_grounded,
        ),
    )


def list_assignments_for_scenario(cur, scenario_id: str) -> list[dict]:
    """For the trainer's own scenario-review view -- every trainee this
    scenario was pushed to, with their status, so a trainer can see at a
    glance who still needs a nudge before opening anyone's own transcript."""
    cur.execute(
        """
        SELECT a.id, u.full_name, a.status, a.started_at, a.completed_at, s.due_date
        FROM training_scenario_assignments a
        JOIN users u ON u.id = a.trainee_id
        JOIN training_scenarios s ON s.id = a.scenario_id
        WHERE a.scenario_id = %s
        ORDER BY u.full_name
        """,
        (scenario_id,),
    )
    rows = []
    for assignment_id, full_name, status, started_at, completed_at, due_date in cur.fetchall():
        rows.append({
            "assignment_id": str(assignment_id), "trainee_name": full_name, "status": status,
            "display_status": _assignment_status_label(status, due_date),
            "started_at": started_at, "completed_at": completed_at,
        })
    return rows


def get_assignment_transcript(cur, assignment_id: str) -> dict:
    """The full Q&A + feedback history for one trainee's attempt, for
    BOTH the trainer's review view and the trainee's own "review my
    results" view (same data, same trust level -- see module docstring).
    Does NOT generate the summary -- see get_or_generate_summary() for
    that; this is a pure read."""
    assignment = _load_assignment(cur, assignment_id)
    cur.execute(
        "SELECT a.status, a.started_at, a.completed_at, a.summary_text, a.summary_citations, "
        "a.summary_grounded, u.full_name "
        "FROM training_scenario_assignments a JOIN users u ON u.id = a.trainee_id WHERE a.id = %s",
        (assignment_id,),
    )
    status, started_at, completed_at, summary_text, summary_citations, summary_grounded, trainee_name = \
        cur.fetchone()
    cur.execute(
        "SELECT question_number, question_text, question_citations, trainee_answer, "
        "feedback_text, feedback_citations, feedback_grounded "
        "FROM training_scenario_responses WHERE assignment_id = %s ORDER BY question_number",
        (assignment_id,),
    )
    responses = [
        {
            "question_number": r[0], "question_text": r[1], "question_citations": r[2] or [],
            "trainee_answer": r[3], "feedback_text": r[4], "feedback_citations": r[5] or [],
            "feedback_grounded": r[6],
        }
        for r in cur.fetchall()
    ]
    return {
        "assignment_id": assignment_id, "trainee_name": trainee_name, "status": status,
        "started_at": started_at, "completed_at": completed_at, "title": assignment["title"],
        "description": assignment["description"], "num_questions": assignment["num_questions"],
        "responses": responses, "summary_text": summary_text, "summary_citations": summary_citations or [],
        "summary_grounded": summary_grounded,
    }


def _format_attempt_transcript(responses: list[dict]) -> str:
    blocks = []
    for r in responses:
        blocks.append(
            f"Q{r['question_number']}: {r['question_text']}\n"
            f"Their answer: {r['trainee_answer']}\n"
            f"Feedback already given: {r['feedback_text']}"
        )
    return "\n\n".join(blocks)


def get_or_generate_summary(cur, gateway: ModelGateway, assignment_id: str, *, top_k: int = 8,
                             max_attempts: int = 2, language: str = "en") -> tuple[str, list[str], bool]:
    """Returns the cached performance summary for a COMPLETED assignment,
    generating and caching it on first call if none exists yet. Always
    stores/grounds the English text (see module docstring); `language="sw"`
    only translates the cached text for display each time, same
    translate-after-grounding pattern as everywhere else.

    Raises ValueError if the assignment isn't completed yet -- there's
    nothing to summarize before every question has an answer."""
    transcript = get_assignment_transcript(cur, assignment_id)
    if transcript["status"] != "completed":
        raise ValueError(f"Assignment {assignment_id!r} is not completed yet -- no summary to generate.")

    if transcript["summary_text"]:
        summary_text = transcript["summary_text"]
        if language == "sw":
            summary_text = translate_to_kiswahili(gateway, summary_text)
        return summary_text, transcript["summary_citations"], bool(transcript["summary_grounded"])

    assignment = _load_assignment(cur, assignment_id)
    transcript_text = _format_attempt_transcript(transcript["responses"])
    query_text = f"{assignment['title']}\n\n{assignment['description']}\n\n{transcript_text}"
    passages = _retrieve_scoped_passages(cur, query_text, assignment["instrument_short_names"], top_k=top_k)

    title_r = redact(assignment["title"])
    description_r = redact(assignment["description"])
    transcript_text_r = redact(transcript_text)

    if not passages:
        prompt = _SUMMARY_NO_EXCERPTS_PROMPT.format(
            title=title_r, description=description_r, transcript_text=transcript_text_r,
        )
        response = gateway.complete(prompt, "Write the performance summary now.")
        summary_text = response.text.strip()
        grounding_result = check_grounding(cur, summary_text, require_at_least_one=False, allow_superseded=False)
        _save_summary(cur, assignment_id, summary_text, grounding_result.verified_codes, grounding_result.ok)
        if language == "sw" and summary_text:
            summary_text = translate_to_kiswahili(gateway, summary_text)
        return summary_text, grounding_result.verified_codes, grounding_result.ok

    retrieved_codes = [p["citation_code"] for p in passages]
    context_block = _build_context_block(passages)
    example_code = retrieved_codes[0]
    system_prompt = _SUMMARY_SYSTEM_PROMPT.format(
        example_code=example_code, title=title_r, description=description_r,
        transcript_text=transcript_text_r, context_block=context_block,
    )
    user_prompt = "Write the performance summary now."

    grounding_result: GroundingResult | None = None
    summary_text = ""
    for attempt in range(1, max_attempts + 1):
        response = gateway.complete(system_prompt, user_prompt)
        summary_text = response.text.strip()
        grounding_result = check_grounding(cur, summary_text, require_at_least_one=False, allow_superseded=False)
        if grounding_result.ok:
            break
        if attempt < max_attempts:
            fabricated = grounding_result.fabricated_codes
            correction_parts = []
            if fabricated:
                correction_parts.append(f"it cited code(s) {fabricated} which do NOT exist")
            correction = (
                f"Your previous summary was rejected: {'; '.join(correction_parts)}. "
                f"Only these codes are valid: {retrieved_codes}. Rewrite it using only those (or none at "
                f"all, if truly none apply), in the exact format {example_code}."
            )
            user_prompt = f"Write the performance summary now.\n\n[System correction]: {correction}"

    _save_summary(cur, assignment_id, summary_text, grounding_result.verified_codes, grounding_result.ok)

    if language == "sw" and summary_text:
        summary_text = translate_to_kiswahili(gateway, summary_text)

    return summary_text, grounding_result.verified_codes, grounding_result.ok


def _save_summary(cur, assignment_id: str, summary_text: str, citations: list[str], grounded: bool) -> None:
    cur.execute(
        "UPDATE training_scenario_assignments SET summary_text = %s, summary_citations = %s, "
        "summary_grounded = %s WHERE id = %s",
        (summary_text, Json(citations), grounded, assignment_id),
    )
