"""The grounding gate for Module 1 (TIMEC onboarding & governance co-pilot).

Same exact discipline as app/grounding/grounding_gate.py, applied to the
governance corpus instead of the KICD curriculum:

    Every code that looks like a governance citation in the model's output
    gets looked up by EXACT match against regulatory_provisions (for
    CORT-R#/CCE-R#/CORT26-R# regulation and part codes) or
    regulatory_schedules (for *-SCH# codes). If it's not there, the citation
    is fabricated -- no fuzzy matching, no "close enough".

TWO EXTRA CHECKS THIS GATE MAKES THAT grounding_gate.py DIDN'T NEED TO:

  1. SUPERSEDED-BUT-UNFLAGGED CITATIONS. The governance corpus, unlike the
     KICD curriculum, has provisions (and, since migration 005, schedules
     too) that are real, verifiable rows AND no longer current law
     (status='superseded') -- e.g. CORT-R20, replaced by the 2026 Amendment,
     or CORT-SCH1/SCH2, wholesale-replaced by the same amendment's clauses 6
     and 7. A model citing one of these as *current* would pass a naive
     exact-match check (the code is real) while still giving the teacher
     wrong, outdated information. So this gate treats a verified-but-
     superseded citation as its own failure category, separate from (and
     reported alongside) a fabricated one, unless the caller explicitly
     allows historical citations (`allow_superseded=True`, for a co-pilot
     question that is itself historical, e.g. "what did the old rule say?").

  2. PARTIAL-AMENDMENT CITATIONS. Some 2026 Amendment rows (CORT26-R2,
     CORT26-R4, CORT26-R5 at the time this was written -- see
     amend2026_transcript.md's own numbering-scheme note) are NOT the full
     current text of the regulation they touch; they're short amending
     instructions layered on top of a CORT_2015 row. Citing one of these
     isn't fabricated or wrong, but presenting it as "the current full text
     of Regulation 3/23/25" would mislead a teacher. This gate flags such
     citations as `partial_amendment` so a caller can choose to surface a
     caveat, rather than silently trusting them as complete. Since migration
     005, this flag is read off `regulatory_provisions.is_partial_amendment`
     -- a fact about how the source document reads, stored on the row it
     describes -- rather than a hand-maintained Python allowlist kept in sync
     across files by hand (which is what this module did before 005, and
     which is exactly the silent-drift risk this project's citation
     discipline exists to avoid).
"""
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.retrieval.governance_retriever import get_provision_by_code, get_schedule_by_code

# get_provision_by_code/get_schedule_by_code already attach
# replacement_citation_code (resolved from superseded_by_provision_id) as of
# 2026-12-04 -- see governance_retriever.get_citation_code_by_id's docstring
# for the stress-test finding that prompted this: the FK was always correct
# (CORT-R20 -> CORT26-R20), but nothing read it, so a superseded citation's
# real replacement only ever showed up if whoever wrote supersession_note
# happened to name it. This gate just carries that resolved code through onto
# Citation, below, rather than re-deriving anything.

# Matches this project's governance citation scheme -- see
# load_governance_to_db.py's module docstring for the scheme itself.
# Deliberately enumerates the known instrument prefixes (CORT, CCE, CORT26)
# rather than using a generic pattern, same choice Module 2's grounding gate
# made for its own code scheme: a generic pattern risks matching incidental
# text that merely looks citation-shaped.
_CITATION_RE = re.compile(r"\b(?:CORT26|CORT|CCE)-(?:R\d+|SCH\d+[AB]?|PART-[IVXLCM]+)\b")


@dataclass
class Citation:
    code: str
    verified: bool
    kind: str | None = None  # 'provision' or 'schedule', once verified
    node: dict | None = None  # the real DB row, if verified
    superseded: bool = False
    partial_amendment: bool = False
    replacement_code: str | None = None  # resolved citation_code of the replacement, if superseded


@dataclass
class GroundingResult:
    ok: bool
    citations: list[Citation] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def fabricated_codes(self) -> list[str]:
        return [c.code for c in self.citations if not c.verified]

    @property
    def superseded_codes(self) -> list[str]:
        return [c.code for c in self.citations if c.verified and c.superseded]

    @property
    def partial_amendment_codes(self) -> list[str]:
        return [c.code for c in self.citations if c.verified and c.partial_amendment]

    @property
    def verified_codes(self) -> list[str]:
        return [c.code for c in self.citations if c.verified]


def extract_citation_codes(text: str) -> list[str]:
    """Pulls every citation-shaped code out of `text`, in order of first
    appearance, de-duplicated. Doesn't verify anything yet."""
    seen: list[str] = []
    for m in _CITATION_RE.finditer(text):
        code = m.group(0)
        if code not in seen:
            seen.append(code)
    return seen


def check_grounding(cur, text: str, *, require_at_least_one: bool = True,
                     allow_superseded: bool = False) -> GroundingResult:
    """Runs the grounding gate over a piece of generated text.

    `cur` is an open psycopg cursor (same connection-sharing convention as
    grounding_gate.py).

    `require_at_least_one`: same meaning as Module 2's gate -- an answer that
    cites nothing from the governance corpus is exactly as ungrounded as one
    that cites a fabricated code.

    `allow_superseded`: set True only when the caller's question is itself
    historical ("what did the old registration rule say before the 2026
    amendment?") -- otherwise a verified-but-superseded citation is treated as
    a grounding failure, because presenting superseded law as current is the
    failure mode this extra check exists to catch (see module docstring).
    """
    codes = extract_citation_codes(text)
    citations: list[Citation] = []
    for code in codes:
        is_schedule = "-SCH" in code
        if is_schedule:
            node = get_schedule_by_code(cur, code)
            # Since migration 005, a schedule can be superseded too (e.g.
            # CORT-SCH1/SCH2, replaced wholesale by the 2026 Amendment) --
            # same check as a provision's, just read off the schedule row.
            superseded = bool(node) and node.get("status") == "superseded"
            replacement_code = node.get("replacement_citation_code") if node else None
            citations.append(Citation(code=code, verified=node is not None, kind="schedule" if node else None,
                                       node=node, superseded=superseded, replacement_code=replacement_code))
        else:
            node = get_provision_by_code(cur, code)
            superseded = bool(node) and node.get("status") == "superseded"
            partial_amendment = bool(node) and node.get("is_partial_amendment", False)
            replacement_code = node.get("replacement_citation_code") if node else None
            citations.append(Citation(
                code=code, verified=node is not None, kind="provision" if node else None, node=node,
                superseded=superseded, partial_amendment=partial_amendment, replacement_code=replacement_code,
            ))

    reasons: list[str] = []
    fabricated = [c.code for c in citations if not c.verified]
    if fabricated:
        reasons.append(f"Fabricated citation(s), not found in regulatory_provisions/regulatory_schedules: "
                        f"{fabricated}")

    if not allow_superseded:
        superseded_citations = [c for c in citations if c.verified and c.superseded]
        if superseded_citations:
            detail = ", ".join(
                f"{c.code} (replaced by {c.replacement_code})" if c.replacement_code else c.code
                for c in superseded_citations
            )
            reasons.append(f"Citation(s) to superseded law presented without acknowledging supersession: "
                            f"{detail}.")

    if require_at_least_one and not codes:
        reasons.append("No governance citations found at all -- content is ungrounded.")

    return GroundingResult(ok=not reasons, citations=citations, reasons=reasons)


class GroundingError(Exception):
    """Raised by assert_grounded() -- use this to hard-stop a pipeline from
    ever handing ungrounded/fabricated/silently-outdated content to a
    teacher."""


def assert_grounded(cur, text: str, *, require_at_least_one: bool = True,
                     allow_superseded: bool = False) -> GroundingResult:
    result = check_grounding(cur, text, require_at_least_one=require_at_least_one,
                              allow_superseded=allow_superseded)
    if not result.ok:
        raise GroundingError("; ".join(result.reasons))
    return result


def format_report(result: GroundingResult) -> str:
    lines = [f"Grounding check: {'PASS' if result.ok else 'FAIL'}"]
    if result.citations:
        lines.append(f"  Citations found: {len(result.citations)}")
        for c in result.citations:
            if not c.verified:
                lines.append(f"    [FABRICATED] {c.code}")
                continue
            flags = []
            if c.superseded:
                flags.append(f"SUPERSEDED, replaced by {c.replacement_code}" if c.replacement_code
                              else "SUPERSEDED")
            if c.partial_amendment:
                flags.append("PARTIAL AMENDMENT -- not the full text of the regulation it touches")
            flag_str = f"  ({', '.join(flags)})" if flags else ""
            title = ""
            if c.kind == "provision" and c.node.get("margin_title"):
                title = f" — {c.node['margin_title']}"
            elif c.kind == "schedule":
                title = f" — {c.node['schedule_ordinal']} Schedule"
            lines.append(f"    [OK] {c.code}{title}{flag_str}")
    else:
        lines.append("  No citations found.")
    for reason in result.reasons:
        lines.append(f"  Reason: {reason}")
    return "\n".join(lines)


if __name__ == "__main__":
    import argparse

    import psycopg

    from app.config import load_config

    parser = argparse.ArgumentParser(
        description="Run the governance grounding gate over a piece of text (file or stdin)."
    )
    parser.add_argument("file", nargs="?", help="Text file to check; omit to read stdin")
    parser.add_argument("--allow-no-citations", action="store_true",
                         help="Don't fail on content with zero citations")
    parser.add_argument("--allow-superseded", action="store_true",
                         help="Don't fail on citations to superseded law (for historical questions)")
    args = parser.parse_args()

    input_text = Path(args.file).read_text() if args.file else sys.stdin.read()

    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            outcome = check_grounding(cur, input_text, require_at_least_one=not args.allow_no_citations,
                                       allow_superseded=args.allow_superseded)
            print(format_report(outcome))
            sys.exit(0 if outcome.ok else 1)
