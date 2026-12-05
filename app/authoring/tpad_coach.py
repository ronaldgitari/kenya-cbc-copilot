"""The TPAD Readiness & Portfolio Coach (Module 3) -- gap-flagging and
micro-coaching, built on top of app/retrieval/tpad_retriever.py's data
access and the 5-standard/25-indicator reference data loaded by
app/ingestion/load_tpad_standards.py.

WHY THIS MODULE LOOKS DIFFERENT FROM governance_copilot.py (Module 1):
Module 1 answers a factual question against a regulatory corpus, so every
claim it makes must be grounded in a real, exact-match citation -- that's
what governance_grounding_gate.py exists to enforce. Module 3 has no
equivalent "ground truth corpus" to cite against: a teacher's self-rating is
the teacher's own data, not a fact to verify, and the model's job here is to
offer PRACTICAL, GENERIC COACHING SUGGESTIONS, never to assert anything
about what TSC rules require. So:

  - Gap-flagging (flag_gaps, detect_declining_trend, find_incomplete_ratings)
    is PURE RULE-BASED LOGIC over the teacher's own stored ratings -- no
    model call, nothing to ground, because it's just arithmetic/comparison
    on numbers the teacher entered.
  - Micro-coaching (generate_micro_coaching) DOES call the model, but its
    system prompt explicitly forbids citing TSC rules/codes or claiming to
    be official guidance -- it may only reason from the indicator's own
    printed description and whatever evidence text the teacher supplied.
    There is no grounding gate on its output because there is nothing in it
    that could be a fabricated citation; the discipline here is scope
    discipline (stay generic/practical), not citation verification.

OPEN ITEM carried over from migration 006: there is no confirmed formula for
turning a 1-5 rating into a score against an indicator's weight, so gap
severity here is based directly on the raw 1-5 rating, not a derived score.
"""
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.gateway.model_gateway import ModelGateway
from app.i18n.translate import KISWAHILI_RESPONSE_INSTRUCTION
from app.privacy.redact import redact
from app.retrieval.tpad_retriever import get_ratings, get_standards_with_indicators

_TERM_ORDER = ["T1", "T2", "T3"]

_COACHING_SYSTEM_PROMPT = """You are a supportive instructional coach helping a Kenyan teacher prepare for \
their TPAD (Teacher Performance Appraisal and Development) lesson observation. The teacher has rated \
themselves low on one specific appraisal indicator.

Rules, strictly:
1. Give 2-4 concrete, practical things the teacher could actually do before their next lesson observation \
to improve on this specific indicator. Be specific to the indicator's own wording, not generic platitudes.
2. Base suggestions ONLY on the indicator's description and any evidence notes given below -- do not invent \
or assume facts about the teacher's school, subject, or classroom beyond what's given.
3. NEVER cite a TSC regulation, circular, or code, and never claim this advice is official TSC guidance or \
policy. This is general instructional coaching, not a statement of what TSC requires.
4. Keep it brief and encouraging -- this is meant to help, not to pile on.

Indicator ({standard_title}, item {ordinal}): {description}
Teacher's self-rating this term: {rating}/5
{evidence_block}
"""


@dataclass
class GapFlag:
    indicator_id: str
    standard_number: str
    standard_title: str
    ordinal: str
    description: str
    term: str
    appraisee_rating: int
    severity: str  # 'low' or 'watch'
    note: str = ""  # e.g. flags the genuine Standard-2.0 (i)/(ii) duplication


@dataclass
class TrendFlag:
    indicator_id: str
    standard_number: str
    standard_title: str
    ordinal: str
    description: str
    ratings_by_term: dict = field(default_factory=dict)  # {'T1': 4, 'T2': 3, 'T3': 2}
    drop: int = 0


@dataclass
class CoachingResult:
    indicator_id: str
    ordinal: str
    standard_title: str
    suggestion_text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_seconds: float = 0.0


def flag_gaps(cur, appraisal_period_id: str, term: str, *, low_threshold: int = 2,
              watch_threshold: int = 3) -> list[GapFlag]:
    """Rule-based: flags every indicator whose appraisee_rating for `term` is
    at or below `watch_threshold`. `low_threshold` and below is 'low'
    severity; between low_threshold and watch_threshold (inclusive) is
    'watch'. An indicator with no self-rating yet for this term is NOT
    flagged here -- see find_incomplete_ratings() for that, a different
    signal (nothing to assess yet, not a demonstrated gap)."""
    standards = get_standards_with_indicators(cur)
    ratings = get_ratings(cur, appraisal_period_id, term=term)

    flags: list[GapFlag] = []
    for standard in standards:
        for indicator in standard.indicators:
            rating_row = ratings.get((indicator.id, term))
            if rating_row is None or rating_row["appraisee_rating"] is None:
                continue
            rating = rating_row["appraisee_rating"]
            if rating > watch_threshold:
                continue
            severity = "low" if rating <= low_threshold else "watch"
            note = ""
            if indicator.duplicate_of_id is not None:
                note = (
                    "Note: this indicator's wording is a genuine duplicate of another indicator under the same "
                    "standard in the TSC source document (not a data error here)."
                )
            flags.append(GapFlag(
                indicator_id=indicator.id, standard_number=standard.standard_number,
                standard_title=standard.title, ordinal=indicator.ordinal, description=indicator.description,
                term=term, appraisee_rating=rating, severity=severity, note=note,
            ))
    return flags


def find_incomplete_ratings(cur, appraisal_period_id: str, term: str) -> list[dict]:
    """Returns every indicator with no appraisee_rating recorded yet for
    `term` -- drives a "finish your self-assessment" prompt, distinct from a
    demonstrated gap."""
    standards = get_standards_with_indicators(cur)
    ratings = get_ratings(cur, appraisal_period_id, term=term)
    missing = []
    for standard in standards:
        for indicator in standard.indicators:
            rating_row = ratings.get((indicator.id, term))
            if rating_row is None or rating_row["appraisee_rating"] is None:
                missing.append({
                    "indicator_id": indicator.id, "standard_number": standard.standard_number,
                    "standard_title": standard.title, "ordinal": indicator.ordinal,
                    "description": indicator.description,
                })
    return missing


def detect_declining_trend(cur, appraisal_period_id: str, *, min_drop: int = 2) -> list[TrendFlag]:
    """Rule-based: compares a teacher's own appraisee_rating for each
    indicator across whichever of T1/T2/T3 have been recorded, in order, and
    flags an indicator whose rating drops by at least `min_drop` points from
    its earliest recorded term to its latest. Needs at least two terms
    recorded for an indicator to say anything -- a single term has no trend."""
    standards = get_standards_with_indicators(cur)
    ratings = get_ratings(cur, appraisal_period_id, term=None)

    flags: list[TrendFlag] = []
    for standard in standards:
        for indicator in standard.indicators:
            by_term = {}
            for term in _TERM_ORDER:
                row = ratings.get((indicator.id, term))
                if row is not None and row["appraisee_rating"] is not None:
                    by_term[term] = row["appraisee_rating"]
            if len(by_term) < 2:
                continue
            recorded_terms = [t for t in _TERM_ORDER if t in by_term]
            earliest, latest = by_term[recorded_terms[0]], by_term[recorded_terms[-1]]
            drop = earliest - latest
            if drop >= min_drop:
                flags.append(TrendFlag(
                    indicator_id=indicator.id, standard_number=standard.standard_number,
                    standard_title=standard.title, ordinal=indicator.ordinal, description=indicator.description,
                    ratings_by_term=by_term, drop=drop,
                ))
    return flags


def generate_micro_coaching(gateway: ModelGateway, gap: GapFlag, evidence_notes: list[str] | None = None,
                             *, language: str = "en") -> CoachingResult:
    """Calls the model gateway for 2-4 practical, specific coaching
    suggestions for one flagged indicator. No grounding gate -- see module
    docstring for why this is a scope-discipline prompt, not a citation one.

    `language`: "en" (default) or "sw". Unlike the grounded modules
    (governance_copilot, authoring_copilot), this asks the model to respond
    in Kiswahili directly rather than translating afterward -- there's no
    citation here to protect by generating in English first (see this
    module's own docstring and app/i18n/translate.py's)."""
    evidence_block = ""
    if evidence_notes:
        # Redacted here, at the gateway boundary -- these are the teacher's
        # own free-text notes (see app/privacy/redact.py's own docstring),
        # which could easily name a colleague or a learner.
        joined = "\n".join(f"- {redact(n)}" for n in evidence_notes)
        evidence_block = f"\nTeacher's own notes on this indicator:\n{joined}\n"

    system_prompt = _COACHING_SYSTEM_PROMPT.format(
        standard_title=gap.standard_title, ordinal=gap.ordinal, description=gap.description,
        rating=gap.appraisee_rating, evidence_block=evidence_block,
    )
    if language == "sw":
        system_prompt += KISWAHILI_RESPONSE_INSTRUCTION
    response = gateway.complete(system_prompt, "Give me suggestions to improve on this indicator.")

    return CoachingResult(
        indicator_id=gap.indicator_id, ordinal=gap.ordinal, standard_title=gap.standard_title,
        suggestion_text=response.text, input_tokens=response.input_tokens,
        output_tokens=response.output_tokens, latency_seconds=response.latency_seconds,
    )


if __name__ == "__main__":
    import argparse

    import psycopg

    from app.config import load_config

    parser = argparse.ArgumentParser(description="Run TPAD gap-flagging for a teacher's appraisal period.")
    parser.add_argument("appraisal_period_id")
    parser.add_argument("term", choices=_TERM_ORDER)
    parser.add_argument("--coach", action="store_true", help="Also generate micro-coaching for each 'low' gap")
    args = parser.parse_args()

    config = load_config()

    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            gaps = flag_gaps(cur, args.appraisal_period_id, args.term)
            incomplete = find_incomplete_ratings(cur, args.appraisal_period_id, args.term)
            trends = detect_declining_trend(cur, args.appraisal_period_id)

    print(f"Gaps flagged ({args.term}): {len(gaps)}")
    for g in gaps:
        print(f"  [{g.severity.upper()}] {g.standard_title} ({g.ordinal}): rated {g.appraisee_rating}/5")
        print(f"      {g.description}")
        if g.note:
            print(f"      {g.note}")

    print(f"\nIncomplete self-assessment ({args.term}): {len(incomplete)} indicator(s) not yet rated")

    print(f"\nDeclining-trend flags: {len(trends)}")
    for t in trends:
        print(f"  {t.standard_title} ({t.ordinal}): {t.ratings_by_term} -- dropped {t.drop} point(s)")

    if args.coach and gaps:
        gw = ModelGateway(config.gateway)
        low_gaps = [g for g in gaps if g.severity == "low"]
        print(f"\nGenerating micro-coaching for {len(low_gaps)} 'low' gap(s)...")
        for g in low_gaps:
            result = generate_micro_coaching(gw, g)
            print(f"\n--- {g.standard_title} ({g.ordinal}) ---")
            print(result.suggestion_text)
