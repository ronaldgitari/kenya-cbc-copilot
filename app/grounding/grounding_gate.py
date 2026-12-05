"""The grounding gate: the thing standing between whatever the model
generates and whatever a teacher sees.

The whole point of building curriculum_hierarchy/curriculum_passages with
REAL KICD codes (not invented ones -- see pdf_parser.py and load_to_db.py's
docstrings), and sba_rubric_sets/sba_rubric_criteria with a deterministic
SBA citation code (see sba_parser.py and load_sba_to_db.py's docstrings),
was so a generated lesson plan or SBA rubric's citations could be checked
against something real. This module is that check, for BOTH citation
schemes. It does exactly one thing, strictly:

    Every code that looks like a citation in the model's output text gets
    looked up by EXACT match against the table its own scheme belongs to
    (curriculum_hierarchy for a KICD code, sba_rubric_criteria for an SBA
    code). If it's not there, the citation is fabricated -- no fuzzy
    matching, no "close enough", no benefit of the doubt. A model that
    writes "G7-ENG-1.1.9" when only "G7-ENG-1.1.1" exists has hallucinated,
    even though it's one digit off and even though it's clearly *trying*
    to cite something real.

This is deliberately independent of the model gateway, so it can be built
and unit-tested right now even with a billing issue unresolved -- feed it
fake model output strings and it behaves exactly the same as it will on
real ones later.
"""
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.retrieval.curriculum_retriever import get_node_by_code
from app.retrieval.sba_retriever import get_sba_criterion_by_code

# Two distinct citation schemes, each checked by exact match against its
# own table:
#   - KICD curriculum codes, e.g. "G7-ENG-1.1.1" -- the document's OWN
#     numbering (see load_to_db.py's _abbrev()/code-building logic).
#   - SBA rubric codes -- KNEC scoring guides carry no numbering of their
#     own, so this project assigns a deterministic code built from real
#     document fields, in one of TWO forms depending on the source
#     document's shape (see sba_parser.py / load_sba_to_db.py's
#     docstrings for the real documents each shape was built against):
#       - task-based:   "SBA-G8-ENG-T1-COMMUNICATION" (grade, subject,
#         task number, criterion name)
#       - strand-based:  "SBA-G8-SST-STRAND-PEOPLE-AND-RELATIONSHIPS"
#         (grade, subject, literal "STRAND", criterion/strand name) --
#         used when the source document has no task concept at all (e.g.
#         Grade 8 Social Studies, found 2026-12-03).
# The "SBA-" prefix keeps both SBA forms unambiguous against a KICD code:
# a KICD-shaped match can never occur inside a real SBA code (its segment
# after the subject abbreviation is always "T<digits>" or the literal
# "STRAND", never pure digits with a dot), so combining all three into one
# pattern needs no extra care -- just try all three at every position.
_KICD_CITATION_RE = re.compile(r"\bG\d+-[A-Z]{2,4}-\d+(?:\.\d+)+\b")
_SBA_CITATION_RE = re.compile(r"\bSBA-G\d+-[A-Z]{2,6}-(?:T\d+|STRAND)-[A-Z0-9]+(?:-[A-Z0-9]+)*\b")
_CITATION_RE = re.compile(f"{_SBA_CITATION_RE.pattern}|{_KICD_CITATION_RE.pattern}")


@dataclass
class Citation:
    code: str
    verified: bool
    node: dict | None = None  # the real row (curriculum_hierarchy or sba_rubric_criteria), if verified


@dataclass
class GroundingResult:
    ok: bool
    citations: list[Citation] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def fabricated_codes(self) -> list[str]:
        return [c.code for c in self.citations if not c.verified]

    @property
    def verified_codes(self) -> list[str]:
        return [c.code for c in self.citations if c.verified]


def extract_citation_codes(text: str) -> list[str]:
    """Pulls every citation-shaped code (KICD, task-based SBA, or
    strand-based SBA) out of `text`, in order of first appearance,
    de-duplicated. Doesn't verify anything yet."""
    seen: list[str] = []
    for m in _CITATION_RE.finditer(text):
        code = m.group(0)
        if code not in seen:
            seen.append(code)
    return seen


def _lookup(cur, code: str) -> dict | None:
    """Dispatches to the right exact-match table by the code's own prefix.
    Both SBA code forms (task-based and strand-based) share the same
    sba_rubric_criteria lookup -- get_sba_criterion_by_code() matches on
    the `code` column exactly, regardless of which form produced it."""
    if code.startswith("SBA-"):
        return get_sba_criterion_by_code(cur, code)
    return get_node_by_code(cur, code)


def check_grounding(cur, text: str, *, require_at_least_one: bool = True) -> GroundingResult:
    """Runs the grounding gate over a piece of generated text.

    `cur` is an open psycopg cursor (so this can run inside the same
    transaction/connection as whatever else the caller is doing -- it
    doesn't open its own connection).

    `require_at_least_one`: a lesson plan or SBA rubric that cites NOTHING
    from the curriculum/scoring guide is exactly as untrustworthy as one
    that cites a fabricated code -- it's ungrounded either way. Set False
    only for content that's allowed to stand on its own (e.g. a generic
    greeting).
    """
    codes = extract_citation_codes(text)
    citations = [Citation(code=code, verified=False) for code in codes]
    for citation in citations:
        node = _lookup(cur, citation.code)
        if node is not None:
            citation.verified = True
            citation.node = node

    reasons: list[str] = []
    fabricated = [c.code for c in citations if not c.verified]
    if fabricated:
        reasons.append(
            f"Fabricated citation(s), not found in curriculum_hierarchy or "
            f"sba_rubric_criteria: {fabricated}"
        )
    if require_at_least_one and not codes:
        reasons.append("No KICD or SBA citations found at all -- content is ungrounded.")

    return GroundingResult(ok=not reasons, citations=citations, reasons=reasons)


class GroundingError(Exception):
    """Raised by assert_grounded() -- use this to hard-stop a pipeline from
    ever handing ungrounded/fabricated content to a teacher."""


def assert_grounded(cur, text: str, *, require_at_least_one: bool = True) -> GroundingResult:
    result = check_grounding(cur, text, require_at_least_one=require_at_least_one)
    if not result.ok:
        raise GroundingError("; ".join(result.reasons))
    return result


def format_report(result: GroundingResult) -> str:
    lines = [f"Grounding check: {'PASS' if result.ok else 'FAIL'}"]
    if result.citations:
        lines.append(f"  Citations found: {len(result.citations)}")
        for c in result.citations:
            mark = "OK" if c.verified else "FABRICATED"
            title = f" — {c.node['title']}" if c.node else ""
            lines.append(f"    [{mark}] {c.code}{title}")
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
        description="Run the grounding gate over a piece of text (file or stdin)."
    )
    parser.add_argument("file", nargs="?", help="Text file to check; omit to read stdin")
    parser.add_argument("--allow-no-citations", action="store_true",
                         help="Don't fail on content with zero citations")
    args = parser.parse_args()

    input_text = Path(args.file).read_text() if args.file else sys.stdin.read()

    config = load_config()
    with psycopg.connect(config.db.dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            outcome = check_grounding(cur, input_text, require_at_least_one=not args.allow_no_citations)
            print(format_report(outcome))
            sys.exit(0 if outcome.ok else 1)
