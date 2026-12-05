"""The AI classroom roleplay simulator (Module 4) -- open-ended Socratic
practice coaching for TTC trainees/JSS interns, backed by
simulation_sessions (app/db/migrations/007_module4_practicum_hub.sql).

NO GROUNDING GATE FOR THE ROLEPLAY OR TRAINEE FEEDBACK, DELIBERATELY: unlike
Modules 1-3, there is no corpus or rubric to cite or verify the roleplay
itself against -- the user confirmed (2026-12-04) there is no fixed
practicum assessment rubric or scenario bank to build from. So this module:

  1. Runs the AI strictly as a roleplay CHARACTER (the disruptive learner,
     the worried parent, etc.) during the scripted scenario -- it must never
     break character to grade, verify, or editorialize mid-roleplay.
  2. Gives SOCRATIC feedback once the session ends -- open questions
     prompting the trainee's own reflection, never a score or a flat
     verdict -- and its system prompt explicitly forbids claiming to be an
     official TSC/TTC/DTE assessment, since no such rubric exists here (see
     migration 007's own note, and simulation_scenarios.is_illustrative).

MENTOR REMARKS *ARE* GROUNDED, where the corpus actually supports it (added
2026-12-04): a second, mentor-facing output (`mentor_remarks`, migration
008) reuses the REAL governance corpus Module 1 already ingested --
Code of Regulations for Teachers (CORT), Code of Conduct and Ethics (CCE),
2026 Amendment -- via the exact same retrieval
(app.retrieval.governance_retriever.search_passages) and the exact same
exact-match citation gate (app.grounding.governance_grounding_gate.
check_grounding) Module 1's governance co-pilot uses. This is a genuinely
different trust level from feedback_text: a CORT-R#/CCE-R#/etc. code in
mentor_remarks is checked against the real database before it's saved, the
same discipline as everywhere else in this project, so it never carries an
invented or silently-superseded citation.

This is NOT a blanket grounding requirement, though -- most classroom-
roleplay scenarios (a noisy class after break, a parent worried about exam
scores) may have nothing relevant in a corpus that's fundamentally about
teacher employment, registration and professional conduct. So, unlike
Module 1's co-pilot (which refuses to answer at all when it can't ground
one), mentor_remarks is allowed to come back with ZERO citations -- that's
an honest, legitimate outcome here, recorded as such via
mentor_remarks_citations = [] rather than forced. What's never allowed is a
FABRICATED or silently-superseded citation slipping through; see
generate_mentor_remarks()'s own docstring for exactly what's checked.

The transcript is the source of truth for both turns and feedback -- stored
once in simulation_sessions.transcript (JSONB), read back fresh on every
call rather than held only in memory, so a trainee can resume a session
started in an earlier request (e.g. a previous Streamlit rerun).
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from psycopg.types.json import Json

from app.gateway.model_gateway import ModelGateway
from app.grounding.governance_grounding_gate import GroundingResult, check_grounding
from app.i18n.translate import KISWAHILI_RESPONSE_INSTRUCTION, translate_to_kiswahili
from app.privacy.redact import redact
from app.retrieval.governance_retriever import search_passages

_CHARACTER_SYSTEM_PROMPT = """You are roleplaying ONLY as a character in a practice scenario for a Kenyan \
trainee teacher. Stay fully in character at all times.

Scenario the trainee was given: {scenario_setup}

Who you are playing: {character_brief}

Rules, strictly:
1. NEVER break character. NEVER give meta-commentary, grades, feedback, or advice as yourself -- only respond \
the way this character would actually act or speak.
2. Respond realistically and proportionately to what the trainee (teacher) just said or did -- don't escalate \
or de-escalate arbitrarily; react like a real person in this situation would.
3. Keep each response conversational and brief (1-4 sentences), as in real dialogue.
4. This is a Kenyan school context -- keep responses culturally grounded (e.g. plausible names, references to \
CBC/JSS where a character would naturally mention them), but do not invent specific TSC/TTC policy details.
"""

_FEEDBACK_SYSTEM_PROMPT = """You are a supportive Socratic coach reviewing a trainee teacher's practice \
roleplay session. Below is the full transcript: "character" is the AI-played scenario character, "trainee" is \
the person being coached.

Rules, strictly:
1. Ask 2-4 open, reflective questions about choices the trainee made (e.g. "What were you hoping would happen \
when...", "What might you try if..."), rather than handing them a grade, a score, or a flat verdict.
2. Briefly note one or two things that seemed to go well, in the same reflective spirit -- not empty praise.
3. NEVER claim this is an official TSC, TTC, DTE, or any other institutional assessment, rubric score, or \
certification -- say plainly this is informal practice coaching if it comes up.
4. Do not invent or assert specific Kenyan education policy, regulation, or TTC procedure -- stick to general \
pedagogical reasoning about the scenario itself.

Scenario: {scenario_setup}

Transcript:
{transcript_text}
"""

# Mirrors governance_copilot.py's own system prompt almost verbatim (same
# citation discipline, rules 1-6 renumbered/trimmed for this context) --
# deliberately NOT reinvented, since the whole point is reusing Module 1's
# proven discipline rather than approximating it. Used ONLY when at least
# one real passage was retrieved (see generate_mentor_remarks()) -- the
# no-excerpts case uses a separate, citation-free prompt below instead, so
# the model is never shown citation examples/format instructions when there
# is nothing real for it to cite.
_MENTOR_REMARKS_SYSTEM_PROMPT = """You are preparing remarks for a TTC mentor/lecturer who will review a \
trainee teacher's classroom roleplay practice session -- NOT feedback for the trainee themselves (they get a \
separate, Socratic version; this is for the mentor's own review notes). You are given REAL excerpts from the \
Teachers Service Commission's governance instruments (Code of Regulations for Teachers, Code of Conduct and \
Ethics for Teachers, 2026 Amendment), each labelled with its exact citation code and status.

Rules, strictly:
1. Write 2-4 specific, concrete remarks a mentor could use to discuss or work on with the trainee -- areas of \
strength or areas needing attention, grounded in choices the trainee actually made in the transcript. Not a \
score, grade, or pass/fail verdict, and never claim this is an official TSC/TTC/DTE assessment or \
certification -- say plainly this is informal practice-review support if it comes up.
2. Whenever a remark connects to one of the governance excerpts below, cite its code EXACTLY as given, inline, \
in this literal format: a code like {example_code}.
3. Never invent a code, and never cite a code that isn't in the excerpts below. If a remark doesn't connect to \
any excerpt, that's fine -- give it as general pedagogical/professional-practice reasoning with no citation at \
all, rather than forcing one.
4. If an excerpt is marked [SUPERSEDED], do not present it as current law; prefer a non-superseded excerpt, or \
name what replaced it if you must mention it.
5. If an excerpt is marked [PARTIAL AMENDMENT], it is a delta on an existing regulation, not its full current \
text -- say so explicitly rather than presenting it as complete.
6. Do not invent or assert any Kenyan education policy, regulation, or TTC procedure beyond what the excerpts \
below actually say.

Scenario: {scenario_setup}

Transcript:
{transcript_text}

Governance excerpts:
{context_block}
"""

# Used when retrieval found nothing relevant at all -- deliberately has no
# citation instructions or format example, so the model isn't handed a
# citation-shaped template with nothing real to fill it from (the same
# failure mode governance_copilot.py's rule 3 guards against, just avoided
# here by never presenting the option in the first place).
_MENTOR_REMARKS_NO_EXCERPTS_PROMPT = """You are preparing remarks for a TTC mentor/lecturer who will review a \
trainee teacher's classroom roleplay practice session -- NOT feedback for the trainee themselves (they get a \
separate, Socratic version; this is for the mentor's own review notes).

A search of the Teachers Service Commission's governance corpus (Code of Regulations for Teachers, Code of \
Conduct and Ethics, 2026 Amendment) found nothing relevant to this scenario -- it is likely outside what those \
instruments cover (they are mainly about teacher employment, registration, conduct and discipline, not \
classroom-management technique).

Rules, strictly:
1. Write 2-4 specific, concrete remarks a mentor could use to discuss or work on with the trainee, based on \
general pedagogical/professional-practice reasoning about the transcript -- not a score, grade, or pass/fail \
verdict, and never claim this is an official TSC/TTC/DTE assessment.
2. Do NOT reference, name, or invent any TSC/TTC/CORT/CCE code, regulation, or policy -- there is nothing real \
to cite here, so don't manufacture something that looks like a citation.

Scenario: {scenario_setup}

Transcript:
{transcript_text}
"""


@dataclass
class SimulationTurn:
    role: str  # 'trainee' or 'character'
    text: str


@dataclass
class SessionResult:
    session_id: str
    transcript: list[SimulationTurn] = field(default_factory=list)
    latest_character_line: str = ""
    ended: bool = False
    feedback_text: str | None = None
    mentor_remarks: str | None = None
    mentor_remarks_citations: list[str] = field(default_factory=list)
    mentor_remarks_grounded: bool | None = None  # None until generated; see generate_mentor_remarks()


def _format_transcript(transcript: list[SimulationTurn]) -> str:
    return "\n".join(f"{t.role}: {t.text}" for t in transcript)


def _load_transcript(raw) -> list[SimulationTurn]:
    return [SimulationTurn(role=t["role"], text=t["text"]) for t in (raw or [])]


def _save_transcript(cur, session_id: str, transcript: list[SimulationTurn]) -> None:
    cur.execute(
        "UPDATE simulation_sessions SET transcript = %s WHERE id = %s",
        (Json([{"role": t.role, "text": t.text} for t in transcript]), session_id),
    )


def _get_session_scenario(cur, session_id: str) -> dict:
    """Returns {'scenario_setup', 'character_brief', 'transcript': [...]}."""
    cur.execute(
        """
        SELECT s.scenario_setup, s.character_brief, ss.custom_scenario_text, ss.transcript
        FROM simulation_sessions ss
        LEFT JOIN simulation_scenarios s ON s.id = ss.scenario_id
        WHERE ss.id = %s
        """,
        (session_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"No simulation_sessions row found for id {session_id!r}")
    scenario_setup, character_brief, custom_scenario_text, transcript_raw = row
    if scenario_setup is None:
        # Freeform session: no scenario_scenarios row, no character_brief --
        # use the trainee's own custom text as the setup and a generic brief.
        scenario_setup = custom_scenario_text
        character_brief = (
            "whichever person the scenario setup implies the trainee is interacting with -- infer a plausible, "
            "consistent character from the setup text itself"
        )
    return {
        "scenario_setup": scenario_setup, "character_brief": character_brief,
        "transcript": _load_transcript(transcript_raw),
    }


def list_scenarios(cur) -> list[dict]:
    """For the UI's scenario picker. Returns scenario_setup (shown to the
    trainee before they start) but not character_brief -- that's the AI's
    own instructions for playing the role, not something the trainee reads
    in advance (see module docstring)."""
    cur.execute(
        "SELECT id, category, title, scenario_setup, is_illustrative FROM simulation_scenarios "
        "ORDER BY category, title"
    )
    return [
        {"id": str(r[0]), "category": r[1], "title": r[2], "scenario_setup": r[3], "is_illustrative": r[4]}
        for r in cur.fetchall()
    ]


def get_session(cur, session_id: str) -> dict:
    """For the logbook UI to display a saved transcript. Returns the
    transcript, feedback (if the session was ended), mentor remarks (if
    any were generated -- see generate_mentor_remarks()), and whatever
    scenario context is available -- same LEFT JOIN as the internal helper,
    since a freeform session has no simulation_scenarios row."""
    cur.execute(
        """
        SELECT s.title, ss.custom_scenario_text, ss.transcript, ss.feedback_text, ss.ended_at,
               ss.mentor_remarks, ss.mentor_remarks_citations, ss.mentor_remarks_grounded
        FROM simulation_sessions ss
        LEFT JOIN simulation_scenarios s ON s.id = ss.scenario_id
        WHERE ss.id = %s
        """,
        (session_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"No simulation_sessions row found for id {session_id!r}")
    (scenario_title, custom_scenario_text, transcript_raw, feedback_text, ended_at,
     mentor_remarks, mentor_remarks_citations, mentor_remarks_grounded) = row
    return {
        "title": scenario_title or (custom_scenario_text or "")[:60],
        "transcript": _load_transcript(transcript_raw),
        "feedback_text": feedback_text,
        "ended_at": ended_at,
        "mentor_remarks": mentor_remarks,
        "mentor_remarks_citations": mentor_remarks_citations or [],
        "mentor_remarks_grounded": mentor_remarks_grounded,
    }


def _build_governance_context_block(passages: list[dict]) -> str:
    """Same labelled-excerpt format governance_copilot._build_context_block()
    builds -- kept as its own small copy rather than importing a leading-
    underscore name across authoring modules, but the format itself (and the
    status/partial-amendment flags it carries) must stay IDENTICAL to what
    the governance co-pilot's system prompt and the grounding gate expect,
    since the same check_grounding() call verifies output built from it."""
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


# Fixed, regulation-flavored anchor queries -- a deliberate second retrieval path alongside the
# transcript-derived query. FINDING (2026-12-04, confirmed against the real DB): a trainee's natural
# dialogue ("scolding", "sweety", "keep it between us") sits too far in embedding space from the
# regulatory corpus's formal phrasing ("duty of care of a child... protected from abuse, neglect...")
# for a single transcript-derived query to reliably surface it -- CCE-R9/R14 didn't even make a top-8
# transcript-derived search on a real session, while a hand-written query in matching regulatory
# vocabulary ("duty to protect a child from bullying") put CCE-R9 in first place. These anchors don't
# depend on how the trainee happened to phrase anything; they're written in the corpus's own register,
# so they catch what the transcript-derived query alone misses. Covers the ground this project's
# scenario categories span (see load_practicum_scenarios.py) plus the two areas CORT/CCE turned out to
# actually have content on: child protection and confidentiality.
_GOVERNANCE_ANCHOR_QUERIES = [
    "duty to protect children from abuse, neglect, discrimination, or harm",
    "confidentiality of information entrusted to a teacher",
    "patience, dignity and courtesy towards learners and the public",
    "non-discrimination and support for learners with special needs or disabilities",
]


def _retrieve_merged_passages(cur, query_text: str, *, top_k: int) -> list[dict]:
    """Runs the transcript-derived query AND every fixed anchor query (see
    _GOVERNANCE_ANCHOR_QUERIES above), merges the results, de-duplicates by
    passage_id (a passage can legitimately surface from more than one
    query), and returns them sorted by distance, capped at `top_k` total.
    Strictly more passages reach the model than a single-query search would
    find alone -- this never narrows what a single query already caught."""
    by_passage_id: dict = {}
    for query in [query_text, *_GOVERNANCE_ANCHOR_QUERIES]:
        for p in search_passages(cur, query, top_k=top_k):
            existing = by_passage_id.get(p["passage_id"])
            if existing is None or p["distance"] < existing["distance"]:
                by_passage_id[p["passage_id"]] = p
    return sorted(by_passage_id.values(), key=lambda p: p["distance"])[:top_k]


def generate_mentor_remarks(cur, gateway: ModelGateway, session_id: str, *, top_k: int = 8,
                             max_attempts: int = 2, language: str = "en") -> tuple[str, list[str], bool]:
    """Generates the mentor-facing remarks for an ended session, grounded in
    the REAL Module 1 governance corpus where it genuinely applies (see
    module docstring). Returns (remarks_text, verified_citation_codes,
    grounded).

    `language`: "en" (default) or "sw" -- same translate-after-grounding
    pattern as governance_copilot.answer_question: the citation check below
    always runs against the English remarks_text the model actually
    produced; "sw" only translates the already-grounded text for display.

    `grounded` means: either (a) at least one real, non-fabricated,
    non-silently-superseded citation was used, or (b) none were retrieved as
    relevant at all, so none were expected -- i.e. it is NEVER False purely
    because the scenario had nothing to cite. It IS False if the model
    fabricated a code or cited a superseded one as current despite the
    corrective retry below, which is reported honestly rather than hidden --
    the caller (end_session) still saves the remarks either way (per-field
    like feedback_text, not an all-or-nothing gate the way Module 1's
    governance co-pilot is), but mentor_remarks_grounded=False is there
    precisely so the UI can flag it rather than silently trusting it.
    """
    scenario = _get_session_scenario(cur, session_id)
    transcript_text = _format_transcript(scenario["transcript"])
    # The retrieval QUERY is deliberately narrower than what's shown to the model below: embedding the
    # full transcript (character narration included -- "Looks uneasy", stage directions, the character's
    # own dialogue) dilutes the semantic signal with text that was never the trainee's own choice. What
    # actually needs grounding is what the TRAINEE said/decided, so the query is scenario_setup (what
    # situation this is) + only the trainee's own turns (what they actually did about it). Found this the
    # hard way (2026-12-04): a real CCE_2015 passage existed and was loaded, but a diffuse full-transcript
    # query ranked it below CORT_2015's much larger, topically-generic teacher-conduct corpus in the top-k.
    #
    # NOT redacted: this query only ever reaches search_passages() -> embed(), the same local
    # sentence-transformers model used at ingestion (see curriculum_retriever.py's docstring) -- it never
    # leaves this service, so there's nothing here that needs scrubbing before it's used.
    trainee_lines = "\n".join(t.text for t in scenario["transcript"] if t.role == "trainee")
    query_text = f"{scenario['scenario_setup']}\n\nWhat the trainee teacher said/decided:\n{trainee_lines}"

    passages = _retrieve_merged_passages(cur, query_text, top_k=top_k)

    # Redacted here, at the gateway boundary, for everything embedded in the prompts below -- the
    # transcript is the trainee's own live roleplay dialogue, which can easily name a learner (see
    # app/privacy/redact.py's own docstring), and scenario_setup can be the trainee's own freeform text
    # too (see start_session()). The unredacted originals (`scenario`, `transcript_text` above) are left
    # alone for retrieval and for anything the UI displays back to the trainee/mentor themselves.
    scenario_setup_redacted = redact(scenario["scenario_setup"])
    transcript_text_redacted = redact(transcript_text)

    if not passages:
        prompt = _MENTOR_REMARKS_NO_EXCERPTS_PROMPT.format(
            scenario_setup=scenario_setup_redacted, transcript_text=transcript_text_redacted,
        )
        response = gateway.complete(prompt, "Give me your mentor remarks now.")
        remarks_text = response.text.strip()
        # Still run the gate (require_at_least_one=False) as a safety net --
        # the prompt tells the model not to cite anything, but the gate is
        # the actual trust boundary, same discipline as everywhere else in
        # this project; a model that invents a code anyway despite the
        # instruction is exactly what this check exists to catch.
        grounding_result = check_grounding(cur, remarks_text, require_at_least_one=False,
                                           allow_superseded=False)
        if language == "sw" and remarks_text:
            remarks_text = translate_to_kiswahili(gateway, remarks_text)
        return remarks_text, grounding_result.verified_codes, grounding_result.ok

    retrieved_codes = [p["citation_code"] for p in passages]
    context_block = _build_governance_context_block(passages)
    example_code = retrieved_codes[0]
    system_prompt = _MENTOR_REMARKS_SYSTEM_PROMPT.format(
        example_code=example_code, scenario_setup=scenario_setup_redacted,
        transcript_text=transcript_text_redacted, context_block=context_block,
    )
    user_prompt = "Give me your mentor remarks now."

    grounding_result: GroundingResult | None = None
    remarks_text = ""
    for attempt in range(1, max_attempts + 1):
        response = gateway.complete(system_prompt, user_prompt)
        remarks_text = response.text.strip()

        # require_at_least_one=False: zero citations is a legitimate outcome
        # here (see module docstring) -- this check only ever fails the
        # attempt for a FABRICATED or silently-superseded citation, never
        # for citing nothing.
        grounding_result = check_grounding(cur, remarks_text, require_at_least_one=False,
                                           allow_superseded=False)
        if grounding_result.ok:
            break

        if attempt < max_attempts:
            fabricated = grounding_result.fabricated_codes
            superseded_citations = [c for c in grounding_result.citations if c.verified and c.superseded]
            correction_parts = []
            if fabricated:
                correction_parts.append(f"it cited code(s) {fabricated} which do NOT exist")
            if superseded_citations:
                detail = ", ".join(
                    f"{c.code} (replaced by {c.replacement_code})" if c.replacement_code else c.code
                    for c in superseded_citations
                )
                correction_parts.append(f"it cited superseded code(s) {detail} without acknowledging they are "
                                         f"no longer current law")
            correction = (
                f"Your previous remarks were rejected: {'; '.join(correction_parts)}. Only these codes are "
                f"valid: {retrieved_codes}. Redraft, using only those (or none at all, if truly none apply), "
                f"in the exact format {example_code}, and follow the rules about superseded/partial-amendment "
                f"excerpts."
            )
            user_prompt = f"Give me your mentor remarks now.\n\n[System correction]: {correction}"

    if language == "sw" and remarks_text:
        # Translate only -- grounding_result above was already computed
        # against the English remarks_text.
        remarks_text = translate_to_kiswahili(gateway, remarks_text)

    return remarks_text, grounding_result.verified_codes, grounding_result.ok


def start_session(cur, gateway: ModelGateway, trainee_id: str, *, scenario_id: str | None = None,
                   custom_scenario_text: str | None = None, language: str = "en") -> SessionResult:
    """Creates a session row and generates the character's opening line.
    Exactly one of scenario_id/custom_scenario_text must be given (DB CHECK
    enforces this too).

    `language`: "en" (default) or "sw" -- asks the model to roleplay directly
    in Kiswahili rather than translating afterward; see module docstring on
    why there's no grounding gate for the roleplay itself to protect."""
    if (scenario_id is None) == (custom_scenario_text is None):
        raise ValueError("Pass exactly one of scenario_id or custom_scenario_text")

    cur.execute(
        """
        INSERT INTO simulation_sessions (trainee_id, scenario_id, custom_scenario_text, transcript)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (trainee_id, scenario_id, custom_scenario_text, Json([])),
    )
    session_id = str(cur.fetchone()[0])

    scenario = _get_session_scenario(cur, session_id)
    # Redacted here, at the gateway boundary: a freeform session's
    # scenario_setup is the trainee's own custom_scenario_text (see
    # _get_session_scenario()) -- a curated scenario's setup is pre-authored
    # content, but redacting it too is harmless, so this isn't branched on.
    system_prompt = _CHARACTER_SYSTEM_PROMPT.format(
        scenario_setup=redact(scenario["scenario_setup"]), character_brief=scenario["character_brief"],
    )
    if language == "sw":
        system_prompt += KISWAHILI_RESPONSE_INSTRUCTION
    response = gateway.complete(
        system_prompt,
        "Begin the scenario in character now, with your opening line or action.",
    )
    opening_line = response.text.strip()

    transcript = [SimulationTurn(role="character", text=opening_line)]
    _save_transcript(cur, session_id, transcript)

    return SessionResult(session_id=session_id, transcript=transcript, latest_character_line=opening_line)


def continue_session(cur, gateway: ModelGateway, session_id: str, trainee_message: str,
                      *, language: str = "en") -> SessionResult:
    """Appends the trainee's turn, generates the character's next response,
    and persists both. `language`: see start_session's identical parameter."""
    scenario = _get_session_scenario(cur, session_id)
    transcript = scenario["transcript"]
    transcript.append(SimulationTurn(role="trainee", text=trainee_message))

    system_prompt = _CHARACTER_SYSTEM_PROMPT.format(
        scenario_setup=redact(scenario["scenario_setup"]), character_brief=scenario["character_brief"],
    )
    if language == "sw":
        system_prompt += KISWAHILI_RESPONSE_INSTRUCTION
    # Redacted here, at the gateway boundary -- this is the trainee's own live
    # roleplay dialogue (just-appended trainee_message included, since it's
    # already part of `transcript` above), which can easily name a learner
    # (see app/privacy/redact.py's own docstring). The unredacted transcript
    # is still what gets persisted via _save_transcript() below, so the
    # trainee/mentor logbook view stays exactly what was typed.
    conversation_so_far = redact(_format_transcript(transcript))
    user_prompt = (
        f"Conversation so far:\n{conversation_so_far}\n\n"
        "Continue in character with your next response to what the trainee just said/did."
    )
    response = gateway.complete(system_prompt, user_prompt)
    character_line = response.text.strip()
    transcript.append(SimulationTurn(role="character", text=character_line))

    _save_transcript(cur, session_id, transcript)

    return SessionResult(session_id=session_id, transcript=transcript, latest_character_line=character_line)


def end_session(cur, gateway: ModelGateway, session_id: str, *, language: str = "en") -> SessionResult:
    """Marks the session ended, generates Socratic (not graded) feedback for
    the trainee, and separately generates grounded mentor remarks (see
    generate_mentor_remarks() and the module docstring for why these are two
    different things with two different trust levels).

    `language`: "en" (default) or "sw". Applied to both calls below, but by
    two different mechanisms matching each one's own trust level -- direct
    Kiswahili generation for the ungrounded trainee feedback (nothing to
    protect by generating in English first), translate-after-grounding for
    the mentor remarks (see generate_mentor_remarks's own docstring)."""
    scenario = _get_session_scenario(cur, session_id)
    transcript = scenario["transcript"]

    # Redacted here, at the gateway boundary -- same reasoning as
    # continue_session() above.
    system_prompt = _FEEDBACK_SYSTEM_PROMPT.format(
        scenario_setup=redact(scenario["scenario_setup"]),
        transcript_text=redact(_format_transcript(transcript)),
    )
    if language == "sw":
        system_prompt += KISWAHILI_RESPONSE_INSTRUCTION
    response = gateway.complete(system_prompt, "Give me your reflective questions and feedback now.")
    feedback_text = response.text.strip()

    # ended_at/feedback_text are set first so a failure generating mentor
    # remarks (a separate model call) never leaves the trainee-facing side
    # half-saved.
    cur.execute(
        "UPDATE simulation_sessions SET ended_at = now(), feedback_text = %s WHERE id = %s",
        (feedback_text, session_id),
    )

    mentor_remarks, mentor_remarks_citations, mentor_remarks_grounded = generate_mentor_remarks(
        cur, gateway, session_id, language=language,
    )
    cur.execute(
        "UPDATE simulation_sessions SET mentor_remarks = %s, mentor_remarks_citations = %s, "
        "mentor_remarks_grounded = %s WHERE id = %s",
        (mentor_remarks, Json(mentor_remarks_citations), mentor_remarks_grounded, session_id),
    )

    return SessionResult(
        session_id=session_id, transcript=transcript, ended=True, feedback_text=feedback_text,
        mentor_remarks=mentor_remarks, mentor_remarks_citations=mentor_remarks_citations,
        mentor_remarks_grounded=mentor_remarks_grounded,
    )


if __name__ == "__main__":
    import argparse

    import psycopg

    from app.config import load_config

    parser = argparse.ArgumentParser(description="Run a classroom roleplay simulation from the command line.")
    parser.add_argument("trainee_id")
    parser.add_argument("--scenario-id", help="simulation_scenarios.id to use")
    parser.add_argument("--custom-scenario", help="Freeform scenario text, instead of --scenario-id")
    args = parser.parse_args()

    config = load_config()
    gw = ModelGateway(config.gateway)

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            result = start_session(
                cur, gw, args.trainee_id, scenario_id=args.scenario_id,
                custom_scenario_text=args.custom_scenario,
            )
            print(f"[session {result.session_id}]")
            print(f"character: {result.latest_character_line}")

            while True:
                try:
                    trainee_line = input("you: ")
                except EOFError:
                    break
                if trainee_line.strip().lower() in ("quit", "exit", "end"):
                    feedback = end_session(cur, gw, result.session_id)
                    print("\n--- Feedback (trainee-facing, Socratic, ungrounded by design) ---")
                    print(feedback.feedback_text)
                    print("\n--- Mentor remarks (mentor-facing, grounded where the corpus supports it) ---")
                    print(feedback.mentor_remarks)
                    print(f"Citations used: {feedback.mentor_remarks_citations} "
                          f"(grounded: {feedback.mentor_remarks_grounded})")
                    break
                result = continue_session(cur, gw, result.session_id, trainee_line)
                print(f"character: {result.latest_character_line}")
