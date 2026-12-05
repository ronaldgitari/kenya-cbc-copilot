"""The authoring co-pilot: the piece that was blocked on the model gateway's
billing issue. Everything else in this pipeline (ingestion, retrieval, the
grounding gate) exists to feed and check what this module does.

The flow, per request:
  1. RETRIEVE: semantic search over curriculum_passages for content relevant
     to the teacher's query (reuses curriculum_retriever.search_passages --
     nothing new here, it's the same function already tested).
  2. PROMPT: build a system prompt that (a) hands the model ONLY the
     retrieved passages, each labelled with its real KICD code, and (b)
     instructs it to cite that exact code whenever it uses one, and never
     invent a code that wasn't given to it.
  3. GENERATE: call the model gateway.
  4. GROUND: run the output through grounding_gate.check_grounding(). If a
     citation is fabricated, retry ONCE with a corrective prompt that names
     the exact fabricated code(s) and restates the valid ones -- this is the
     MVP Plan's "justification, not withholding" Socratic behaviour applied
     to the model itself, not just the teacher. If it still fails, the
     result is marked NOT grounded and returned as such; it is never
     silently cleaned up or presented as if it passed.

A drafted section that fails grounding is still returned (with
`result.grounded = False`) rather than raised as an exception -- the caller
(the Streamlit UI) decides how to show a failure to a teacher. Use
grounding_gate.assert_grounded() directly if a hard stop is what's wanted
instead (e.g. in an automated batch job).
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.gateway.model_gateway import ModelGateway
from app.grounding.grounding_gate import GroundingResult, check_grounding
from app.i18n.translate import translate_to_kiswahili
from app.privacy.redact import redact
from app.retrieval.curriculum_retriever import search_passages

_SYSTEM_PROMPT_TEMPLATE = """You are helping a Kenyan CBC (Competency-Based Curriculum) teacher draft \
part of a lesson plan. You are given REAL excerpts from the official KICD curriculum design, each \
labelled with its exact citation code.

Rules, strictly:
1. Base your draft ONLY on the excerpts below. Do not introduce outcomes, activities, or competencies \
that are not grounded in them.
2. Whenever you reference a specific curriculum excerpt, cite its code EXACTLY as given, in this \
literal format: a code like {example_code} written inline in your text.
3. Never invent a code. If none of the excerpts fit what's being asked, say so plainly instead of \
guessing at a code.

Curriculum excerpts:
{context_block}
"""


@dataclass
class DraftResult:
    draft_text: str
    grounded: bool
    grounding: GroundingResult
    attempts: int
    retrieved_codes: list = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_seconds: float = 0.0


def _build_context_block(passages: list[dict]) -> str:
    blocks = []
    for p in passages:
        blocks.append(
            f"[{p['code']}] {p['title']} (Theme {p['theme_code']}: {p['theme_title']}, "
            f"{p['passage_type']})\n{p['passage_text']}"
        )
    return "\n\n".join(blocks)


def draft_section(cur, gateway: ModelGateway, query: str, *, top_k: int = 3,
                   grade_level: str | None = None, learning_area_name: str | None = None,
                   max_attempts: int = 2, language: str = "en") -> DraftResult:
    """Retrieves relevant curriculum content, drafts a section with it, and
    grounds the result before returning. `cur` is a psycopg cursor (shared
    with retrieval and grounding -- no separate connection opened here).

    `language`: "en" (default) or "sw" -- see governance_copilot.answer_question's
    identical parameter for why grounding always happens against the English
    draft, with "sw" only translating the already-grounded result afterward.
    """
    passages = search_passages(
        cur, query, top_k=top_k, grade_level=grade_level, learning_area_name=learning_area_name,
    )
    if not passages:
        empty_grounding = check_grounding(cur, "", require_at_least_one=True)
        return DraftResult(
            draft_text="", grounded=False, grounding=empty_grounding, attempts=0, retrieved_codes=[],
        )

    retrieved_codes = [p["code"] for p in passages]
    context_block = _build_context_block(passages)
    example_code = retrieved_codes[0]
    system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(example_code=example_code, context_block=context_block)
    # Redacted here, at the gateway boundary, not before retrieval above --
    # search_passages() embeds `query` with a local sentence-transformers
    # model (see curriculum_retriever.py's docstring), which never leaves
    # this service, so there's nothing to scrub for that call. See
    # app/privacy/redact.py's own docstring for why this is the right place.
    user_prompt = redact(query)

    total_in = total_out = 0
    total_latency = 0.0
    grounding_result = None
    draft_text = ""

    for attempt in range(1, max_attempts + 1):
        response = gateway.complete(system_prompt, user_prompt)
        draft_text = response.text
        total_in += response.input_tokens
        total_out += response.output_tokens
        total_latency += response.latency_seconds

        grounding_result = check_grounding(cur, draft_text, require_at_least_one=True)
        if grounding_result.ok:
            break

        if attempt < max_attempts:
            # Corrective retry: name the exact problem rather than just
            # asking again -- this is the "why this activity?" Socratic
            # pattern applied to the model's own citations.
            fabricated = grounding_result.fabricated_codes
            correction = (
                f"Your previous draft was rejected: "
                + (f"it cited code(s) {fabricated} which do NOT exist. " if fabricated else "")
                + (f"it cited no curriculum code at all. " if not grounding_result.citations else "")
                + f"Only these codes are valid: {retrieved_codes}. Redraft, using only those, "
                  f"in the exact format {example_code}."
            )
            user_prompt = f"{redact(query)}\n\n[System correction]: {correction}"

    if language == "sw" and draft_text:
        draft_text = translate_to_kiswahili(gateway, draft_text)

    return DraftResult(
        draft_text=draft_text,
        grounded=grounding_result.ok,
        grounding=grounding_result,
        attempts=attempt,
        retrieved_codes=retrieved_codes,
        input_tokens=total_in,
        output_tokens=total_out,
        latency_seconds=total_latency,
    )


if __name__ == "__main__":
    import argparse

    import psycopg

    from app.config import load_config

    parser = argparse.ArgumentParser(description="Draft a grounded lesson-plan section.")
    parser.add_argument("query", help='e.g. "a short activity on introducing yourself politely"')
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--grade", help='e.g. "Grade 7"')
    parser.add_argument("--learning-area", help='e.g. "English"')
    args = parser.parse_args()

    config = load_config()
    gw = ModelGateway(config.gateway)

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            result = draft_section(
                cur, gw, args.query, top_k=args.top_k,
                grade_level=args.grade, learning_area_name=args.learning_area,
            )

    print(f"Grounded: {result.grounded} (attempts: {result.attempts})")
    print(f"Retrieved codes offered: {result.retrieved_codes}")
    print(f"Tokens: in={result.input_tokens} out={result.output_tokens}  Latency: {result.latency_seconds:.2f}s")
    print("---")
    print(result.draft_text)
    print("---")
    for c in result.grounding.citations:
        print(f"  [{'OK' if c.verified else 'FABRICATED'}] {c.code}")
