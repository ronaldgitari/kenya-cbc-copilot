"""Parses the hand-transcribed governance-corpus Markdown files into
structured rows, for Module 1 (TIMEC onboarding & governance copilot).

WHY A MARKDOWN PARSER, NOT A PDF PARSER: the base Code of Regulations for
Teachers PDF (137 pages) has a badly OCR-garbled text layer -- confirmed by
inspecting real extracted text (misread numerals/letters, missing periods).
Building a regex parser against that text would silently produce wrong
regulation numbers/citations, which is a much higher-stakes failure here than
in Module 2 (this document governs real discipline/leave/probation rules).
So the corpus was instead read page-image-by-page-image and manually
transcribed into clean Markdown at scratchpad/timec/cort_transcript.md. THIS
module parses that clean Markdown -- not the source PDF.

CONFIRMED REAL STRUCTURE of cort_transcript.md (not assumed -- grepped out of
the actual file before writing this parser):

    ## PART <roman-numeral> — <TITLE>

    **<N>. <Margin title ending in a period>.** <body text, which may
    continue on this line, on following lines, or both, up to the next
    `**<N+1>.` or the next `## PART` line>

    (A regulation whose body was flagged superseded carries an inline
    "[SUPERSEDED ...]" bracket immediately after the closing `**` of its
    title -- see Regulation 20. The bracket is stripped into its own field;
    the original 2015 body text that follows it is kept as full_text, same
    as any other regulation.)

    ## SCHEDULES ...

    **<ORDINAL> SCHEDULE<optional "(a)"/"(b)"...> (r.<ref>) — <rest of the
    paragraph, one schedule per paragraph>**

A second file with the SAME `## PART` / `**N. Title.**` conventions holds the
Code of Conduct and Ethics for Teachers, 2015 (41 regulations) once it is
transcribed -- this parser is written to the general convention, not to CORT
specifically, so it works for that file too without changes. See
`governance_instrument.py`-level config (passed in by the caller) for which
instrument a given file belongs to.
"""
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROMAN_RE = r"[IVXLCM]+"

_PART_RE = re.compile(rf"^## PART ({ROMAN_RE}) — (.+?)\s*$", re.MULTILINE)

# Anchors at the start of a line: **<digits>. <title ending in a period>.**
# then an optional inline "[SUPERSEDED ...]" bracket, then whatever remains
# on that line (which is the start of the body, may be empty).
_REG_RE = re.compile(
    r"^\*\*(?P<num>\d+)\.\s*(?P<title>.+?)\.\*\*"
    r"(?:\s*\[(?P<superseded>SUPERSEDED[^\]]*)\])?"
    r"[ \t]*(?P<rest_of_line>.*)$",
    re.MULTILINE,
)

# A schedule paragraph: **<ORDINAL WORDS>(optional "(a)") SCHEDULE ... (r.<ref>)? ... — <rest>**
# The ordinal is everything before the literal word SCHEDULE; the regulation
# ref, if present, is whatever sits in the first parenthetical right after
# SCHEDULE -- this is read ONLY from the schedule's own header, which is the
# authoritative source per the numbering-mismatch finding (see migration
# 003's docstring). Any "(r.NNN)"-shaped references found later in the same
# paragraph (i.e. inside the prose, not the header) are NOT captured here.
_SCHEDULE_RE = re.compile(
    r"^\*\*(?P<ordinal>[A-Z][A-Za-z()\s]*?)\s*SCHEDULE\s*"
    # The ref itself is "r.NN" optionally followed by one level of nested
    # parens, e.g. "(r.27(2))" -- confirmed against the real transcript
    # (THIRD SCHEDULE, TWENTY THIRD SCHEDULE, etc. all nest one level).
    r"(?:\((?P<ref>r\.?[^()]*(?:\([^()]*\))?[^()]*)\))?"
    r"\s*(?:—\s*)?(?P<rest>.*)$",
    re.MULTILINE,
)

# Fallback only: used when a schedule's header carries no ref in the
# position above (confirmed real case: FIRST SCHEDULE, whose header reads
# "FIRST SCHEDULE — FORM A (r.23): ..." -- the ref sits after the form code,
# not right after the word SCHEDULE). Still scoped to the header text only
# (the `rest` capture up to the first " — " or sentence break), never to the
# full prose summary, so it can't accidentally pick up an unrelated
# regulation number mentioned later in the paragraph.
_HEADER_REF_FALLBACK_RE = re.compile(r"\(r\.?\s?\d[\d().,\s]*\)")

# Loose, NON-authoritative cross-reference finder, used only to populate
# regulatory_schedules.body_text_regulation_refs for audit purposes -- never
# to resolve which schedule a regulation's body text means.
_BODY_SCHEDULE_MENTION_RE = re.compile(r"\b(?:Regulation|Reg\.?)\s+(\d+)\b")


@dataclass
class PartBlock:
    part_number: str
    part_title: str
    body: str  # the raw text from just after this PART header to just before the next one


@dataclass
class ProvisionRow:
    part_number: str
    part_title: str
    regulation_number: int
    margin_title: str
    full_text: str
    status: str  # 'in_force' or 'superseded'
    supersession_note: str | None
    source_document: str


@dataclass
class ScheduleRow:
    ordinal: str
    header_regulation_ref: str | None
    content_summary: str
    body_text_regulation_refs: list[int] = field(default_factory=list)
    source_document: str = ""


def _split_parts(regs_section: str) -> list[PartBlock]:
    matches = list(_PART_RE.finditer(regs_section))
    if not matches:
        raise ValueError(
            "No '## PART <roman> — <title>' headers found. The file's "
            "structure doesn't match what this parser expects -- re-check "
            "the transcript's real headings before parsing (see this "
            "module's docstring for the confirmed format)."
        )
    blocks: list[PartBlock] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(regs_section)
        blocks.append(PartBlock(part_number=m.group(1), part_title=m.group(2), body=regs_section[start:end]))
    return blocks


def _parse_regulations_in_part(part: PartBlock, source_document: str) -> list[ProvisionRow]:
    matches = list(_REG_RE.finditer(part.body))
    rows: list[ProvisionRow] = []
    for i, m in enumerate(matches):
        body_start = m.end()
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(part.body)
        rest_of_line = m.group("rest_of_line") or ""
        following_lines = part.body[body_start:body_end]
        full_text = (rest_of_line + "\n" + following_lines).strip()
        status = "superseded" if m.group("superseded") else "in_force"
        rows.append(ProvisionRow(
            part_number=part.part_number,
            part_title=part.part_title,
            regulation_number=int(m.group("num")),
            margin_title=m.group("title").strip(),
            full_text=full_text,
            status=status,
            supersession_note=m.group("superseded"),
            source_document=source_document,
        ))
    return rows


def _parse_schedules(schedules_section: str, source_document: str) -> list[ScheduleRow]:
    matches = list(_SCHEDULE_RE.finditer(schedules_section))
    rows: list[ScheduleRow] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(schedules_section)
        rest_of_paragraph = schedules_section[start:end]
        full_paragraph = (m.group("rest") or "") + rest_of_paragraph
        # Strip stray closing/opening markdown bold markers left over from
        # the header line's own "**...**" span.
        content_summary = full_paragraph.replace("**", "").strip()
        refs = sorted({int(n) for n in _BODY_SCHEDULE_MENTION_RE.findall(content_summary)})
        ordinal = re.sub(r"\s+", " ", m.group("ordinal")).strip()
        header_ref = (m.group("ref") or "").strip() or None
        if header_ref is None:
            # Fallback: look only at the header line itself (up to the first
            # sentence break), not the whole paragraph -- see this regex's
            # own docstring above for why this is safe.
            header_line_only = (m.group("rest") or "").split("\n", 1)[0]
            fallback = _HEADER_REF_FALLBACK_RE.search(header_line_only)
            if fallback:
                header_ref = fallback.group(0).strip("() ")
        rows.append(ScheduleRow(
            ordinal=ordinal,
            header_regulation_ref=header_ref,
            content_summary=content_summary,
            body_text_regulation_refs=refs,
            source_document=source_document,
        ))
    return rows


def parse_transcript(path: str | Path, *, source_document: str) -> tuple[list[ProvisionRow], list[ScheduleRow]]:
    """Parses a transcript file structured per this module's docstring.

    Splits the file at the first line starting with "## SCHEDULES" (if any)
    -- everything before that is Parts/Regulations, everything after (up to
    any closing editorial notes, which the schedule regex simply won't match
    and will therefore ignore) is Schedules.
    """
    text = Path(path).read_text(encoding="utf-8")

    schedule_split = re.search(r"^## SCHEDULES", text, re.MULTILINE)
    regs_section = text[:schedule_split.start()] if schedule_split else text
    schedules_section = text[schedule_split.start():] if schedule_split else ""

    parts = _split_parts(regs_section)
    provisions: list[ProvisionRow] = []
    for part in parts:
        provisions.extend(_parse_regulations_in_part(part, source_document))

    schedules = _parse_schedules(schedules_section, source_document) if schedules_section else []

    return provisions, schedules


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.ingestion.governance_transcript_parser <path-to-transcript.md>")

    prov_rows, sched_rows = parse_transcript(sys.argv[1], source_document=Path(sys.argv[1]).name)

    print(f"Parsed {len(prov_rows)} regulations and {len(sched_rows)} schedules from {sys.argv[1]}\n")

    print("--- Regulations (first 5 and last 5) ---")
    for r in (prov_rows[:5] + (["..."] if len(prov_rows) > 10 else []) + prov_rows[-5:]):  # type: ignore
        if r == "...":
            print("...")
            continue
        flag = f"  [{r.status.upper()}]" if r.status != "in_force" else ""
        print(f"  Part {r.part_number} Reg {r.regulation_number}: {r.margin_title}{flag}")

    print(f"\n--- Schedules (first 5 and last 5 of {len(sched_rows)}) ---")
    for s in (sched_rows[:5] + (["..."] if len(sched_rows) > 10 else []) + sched_rows[-5:]):  # type: ignore
        if s == "...":
            print("...")
            continue
        print(f"  {s.ordinal} Schedule  ref={s.header_regulation_ref}  "
              f"body_mentions={s.body_text_regulation_refs}")

    # Sanity checks worth printing every run, since a silent mis-parse here
    # is exactly the failure mode this whole approach was built to avoid.
    numbers = [r.regulation_number for r in prov_rows if r.part_number]
    gaps = sorted(set(range(min(numbers), max(numbers) + 1)) - set(numbers)) if numbers else []
    print(f"\nRegulation numbers span {min(numbers)}-{max(numbers)}; missing: {gaps or 'none'}")
    superseded = [r for r in prov_rows if r.status == "superseded"]
    print(f"Superseded: {[(r.regulation_number, r.margin_title) for r in superseded]}")
