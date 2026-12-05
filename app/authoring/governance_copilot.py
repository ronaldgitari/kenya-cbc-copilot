"""The TIMEC onboarding & governance co-pilot (Module 1): the piece that
turns the governance corpus, retrieval layer, and grounding gate built so far
into an actual answer for a teacher's question ("what's my probation period
if I'm on contract?", "do I need to report my spouse's teaching job?").

Mirrors app/authoring/authoring_copilot.py's exact shape -- same
retrieve -> prompt -> generate -> ground -> (retry once) pattern -- applied to
the governance corpus instead of the curriculum one. Reuses
governance_retriever.search_passages() for retrieval and
governance_grounding_gate.check_grounding() for the trust boundary; nothing
new is invented in either of those, only the prompt and the retry wiring are
new here.

TWO THINGS THIS CO-PILOT HANDLES THAT authoring_copilot.py DIDN'T NEED TO
(both come straight from governance_grounding_gate.py's own two extra
checks -- see its module docstring):

  1. SUPERSEDED LAW. A teacher asking "what are the eligibility rules for
     registration?" must not be answered with CORT-R20 (the original 2015
     text) presented as current -- it was replaced by the 2026 Amendment
     (CORT26-R20). The system prompt tells the model to prefer non-superseded
     provisions and, if it must mention a superseded one (e.g. the teacher
     asked a historical question), to say so explicitly in the answer text,
     not just rely on the gate to catch it silently. `allow_superseded` is
     exposed here exactly as it is in the grounding gate, for the same
     reason: a historical question ("what did the old rule say?") is allowed
     to cite superseded law, an eligibility question is not.

  2. PARTIAL-AMENDMENT CITATIONS. CORT26-R2/R4/R5 are deltas, not full
     restatements of the regulation they touch (see
     amend2026_transcript.md's own numbering-scheme note, and
     regulatory_provisions.is_partial_amendment since migration 005). The
     system prompt tells the model to say so whenever one of these is the
     only amendment context available, rather than presenting it as the
     complete current text of Reg 3/23/25.

Same honesty discipline as everywhere else in this project: a question the
corpus can't ground an answer to is returned as NOT grounded, never silently
padded with an unsupported answer. The grounding gate is the single source of
truth for whether a citation is real/current/complete -- this module's system
prompt asks the model to behave correctly, but it is the gate's check after
generation, not the prompt, that decides whether the result is trusted.
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.gateway.model_gateway import ModelGateway
from app.grounding.governance_grounding_gate import GroundingResult, check_grounding
from app.i18n.translate import translate_to_kiswahili
from app.privacy.redact import redact
from app.retrieval.governance_retriever import search_passages

_SYSTEM_PROMPT_TEMPLATE = """You are helping a Kenyan teacher understand the Teachers Service Commission's \
governance rules -- the Code of Regulations for Teachers, the Code of Conduct and Ethics for Teachers, and \
the 2026 Amendment to the Code of Regulations. You are given REAL excerpts from these instruments, each \
labelled with its exact citation code and its status.

Rules, strictly:
1. Base your answer ONLY on the excerpts below. Do not state a rule, number, or requirement that is not in \
them.
2. Whenever you state something from a specific excerpt, cite its code EXACTLY as given, in this literal \
format: a code like {example_code} written inline in your text.
3. Never invent a code. If none of the excerpts answer the question, say so plainly instead of guessing.
4. If an excerpt is marked [SUPERSEDED], do not present it as current law. Either prefer a non-superseded \
excerpt that covers the same point, or, if you must mention it (e.g. the teacher is asking what the OLD rule \
said), say explicitly in your answer that it is superseded and name what replaced it if that's given.
5. If an excerpt is marked [PARTIAL AMENDMENT], it is a delta on top of an existing regulation, not the \
regulation's full current text. Say so explicitly rather than presenting it as complete.
6. A "[SUPERSEDED, replaced by X]" label tells you ONLY the replacement's CODE, never its content. You may \
name that code to point the teacher at it (e.g. "CORT-R20 was superseded by CORT26-R20"), but you must NEVER \
state what X actually requires or says unless X's own full excerpt is ALSO given to you separately below. If \
it isn't, say plainly that its content isn't in the excerpts you have -- never guess, infer, or assume it \
restates the superseded excerpt unchanged.

Governance excerpts:
{context_block}
"""


@dataclass
class AnswerResult:
    answer_text: str
    grounded: bool
    grounding: GroundingResult
    attempts: int
    retrieved_codes: list = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_seconds: float = 0.0


def _build_context_block(passages: list[dict]) -> str:
    """Builds the labelled excerpt block handed to the model. Since migration
    004, `p` may come from either a regulation or a schedule (see
    governance_retriever.search_passages()'s own docstring on why) -- a
    schedule-origin passage has no regulation_number of its own, so the
    locator differs, but `status` and `is_partial_amendment` both now come
    straight from search_passages()'s own query (migration 005 added
    is_partial_amendment to regulatory_provisions and gave schedules a real
    status column too), rather than being re-derived here from a hand-kept
    list -- see this module's own docstring on why that used to be a risk.

    Since 2026-12-04, a SUPERSEDED excerpt also names its real replacement
    inline when one is known (`replacement_citation_code`, resolved from
    superseded_by_provision_id by search_passages() -- see
    governance_retriever.get_citation_code_by_id's docstring for the
    stress-test finding this closes: the FK was always correct, but nothing
    read it, so the model previously had no way to name a replacement unless
    that code also happened to appear elsewhere in the retrieved context)."""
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
        blocks.append(
            f"[{p['citation_code']}]{flag_str} {p['margin_title']} {locator}\n{p['passage_text']}"
        )
    return "\n\n".join(blocks)


def answer_question(cur, gateway: ModelGateway, question: str, *, top_k: int = 5,
                     instrument_short_name: str | None = None, allow_superseded: bool = False,
                     max_attempts: int = 2, language: str = "en") -> AnswerResult:
    """Retrieves relevant governance passages, answers the question with them,
    and grounds the result before returning. `cur` is a psycopg cursor (shared
    with retrieval and grounding -- no separate connection opened here).

    `allow_superseded`: pass True only for a deliberately historical question
    ("what did the old registration rule say before the 2026 amendment?") --
    see governance_grounding_gate.check_grounding()'s own docstring. Default
    False, because the common failure mode this whole module exists to avoid
    is answering a teacher's current-eligibility question with outdated law.

    `language`: "en" (default) or "sw". Grounding ALWAYS happens against the
    English answer the model actually produced -- `language="sw"` only
    translates the already-grounded `answer_text` for display afterward (see
    app/i18n/translate.py's docstring for why this order matters). Citations
    in `result.grounding` are computed from the English text either way.
    """
    passages = search_passages(cur, question, top_k=top_k, instrument_short_name=instrument_short_name)
    if not passages:
        empty_grounding = check_grounding(cur, "", require_at_least_one=True, allow_superseded=allow_superseded)
        return AnswerResult(
            answer_text="", grounded=False, grounding=empty_grounding, attempts=0, retrieved_codes=[],
        )

    retrieved_codes = [p["citation_code"] for p in passages]
    context_block = _build_context_block(passages)
    example_code = retrieved_codes[0]
    system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(example_code=example_code, context_block=context_block)
    # Redacted at the gateway boundary, not before retrieval above -- see
    # app/authoring/authoring_copilot.py's identical comment and
    # app/privacy/redact.py's own docstring.
    user_prompt = redact(question)

    total_in = total_out = 0
    total_latency = 0.0
    grounding_result = None
    answer_text = ""

    for attempt in range(1, max_attempts + 1):
        response = gateway.complete(system_prompt, user_prompt)
        answer_text = response.text
        total_in += response.input_tokens
        total_out += response.output_tokens
        total_latency += response.latency_seconds

        grounding_result = check_grounding(cur, answer_text, require_at_least_one=True,
                                            allow_superseded=allow_superseded)
        if grounding_result.ok:
            break

        if attempt < max_attempts:
            # Corrective retry: name the exact problem, same "why this
            # citation?" discipline authoring_copilot.py applies to the
            # model's own citations -- extended here with the two
            # governance-specific failure modes.
            fabricated = grounding_result.fabricated_codes
            superseded_citations = [c for c in grounding_result.citations if c.verified and c.superseded]
            correction_parts = []
            if fabricated:
                correction_parts.append(f"it cited code(s) {fabricated} which do NOT exist")
            if superseded_citations and not allow_superseded:
                superseded_detail = ", ".join(
                    f"{c.code} (replaced by {c.replacement_code})" if c.replacement_code else c.code
                    for c in superseded_citations
                )
                correction_parts.append(
                    f"it cited superseded code(s) {superseded_detail} without acknowledging they are no "
                    f"longer current law"
                )
            if not grounding_result.citations:
                correction_parts.append("it cited no governance code at all")
            correction = (
                f"Your previous answer was rejected: {'; '.join(correction_parts)}. "
                f"Only these codes are valid: {retrieved_codes}. Redraft, using only those, in the exact "
                f"format {example_code}, and follow rules 4-6 about superseded/partial-amendment excerpts "
                f"and about never stating a replacement code's content unless its own excerpt was given."
            )
            user_prompt = f"{redact(question)}\n\n[System correction]: {correction}"

    if language == "sw" and answer_text:
        # Translate only -- grounding_result above was already computed
        # against the English answer_text, and stays that way.
        answer_text = translate_to_kiswahili(gateway, answer_text)

    return AnswerResult(
        answer_text=answer_text,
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

    parser = argparse.ArgumentParser(description="Answer a TIMEC/governance question, grounded in the "
                                                   "ingested CORT/CCE/Amendment corpus.")
    parser.add_argument("question", help='e.g. "what is my probation period if I am on contract?"')
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--instrument", help='e.g. "CORT_2015" -- restrict retrieval to one instrument')
    parser.add_argument("--allow-superseded", action="store_true",
                         help="Allow citing superseded law (for a deliberately historical question)")
    args = parser.parse_args()

    config = load_config()
    gw = ModelGateway(config.gateway)

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            result = answer_question(
                cur, gw, args.question, top_k=args.top_k,
                instrument_short_name=args.instrument, allow_superseded=args.allow_superseded,
            )

    print(f"Grounded: {result.grounded} (attempts: {result.attempts})")
    print(f"Retrieved codes offered: {result.retrieved_codes}")
    print(f"Tokens: in={result.input_tokens} out={result.output_tokens}  Latency: {result.latency_seconds:.2f}s")
    print("---")
    print(result.answer_text)
    print("---")
    for c in result.grounding.citations:
        flags = []
        if not c.verified:
            print(f"  [FABRICATED] {c.code}")
            continue
        if c.superseded:
            flags.append(f"SUPERSEDED, replaced by {c.replacement_code}" if c.replacement_code
                          else "SUPERSEDED")
        if c.partial_amendment:
            flags.append("PARTIAL AMENDMENT")
        flag_str = f"  ({', '.join(flags)})" if flags else ""
        print(f"  [OK] {c.code}{flag_str}")
