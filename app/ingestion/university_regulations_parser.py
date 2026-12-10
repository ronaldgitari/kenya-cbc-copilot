"""Parses the 2026 draft Universities (General) Regulations PDF DIRECTLY --
unlike governance_transcript_parser.py (which reads a hand-transcribed
Markdown file), this document's own PDF text layer is genuinely clean, so
no manual transcription step is needed (confirmed 2026-12-10: checked with
pdfplumber, pdftotext, and visual inspection -- this is NOT the situation
the 2014 Universities Regulations were in, which really were an unreadable
scan).

REAL STRUCTURE CONFIRMED (not assumed) by inspecting actual word x/y
positions on real pages of the source PDF, 2026-12-10:

  Two-column legislative layout for Parts/Regulations (pages ~5-57):
    - A narrow MARGIN column (word x0 roughly 110-210) carries the
      "shoulder note" -- a short title beside each regulation, e.g.
      "Citation." or "Technical Peer Review Inspection Committee." It can
      also carry a stray cross-reference like "Cap. 214" partway down a
      long regulation (confirmed on a real page) -- NOT part of the
      regulation's title, so only margin words within ~40pt of a
      regulation's own first line are kept as its margin_title; anything
      further down is deliberately ignored (the margin text is a display
      label only, never the grounding key -- the real citation is the
      regulation NUMBER + its full body text from the BODY column).
    - A BODY column (word x0 >= ~210, including indented lettered/numbered
      sub-clauses which sit further right still) carries the regulation
      number + full legal text. A new regulation is recognized by a body
      line starting "<N>. " where N is exactly one more than the last
      regulation number seen -- not just any line matching that shape --
      since sub-clauses like "(1)" or "(a)" are parenthesized, never bare
      "N.", so this is a safe, confirmed-real anchor, not a guess.
    - PART headers are their own thing: a body-column line (or multi-line
      run of ALL-CAPS lines) starting literally "PART ". CONFIRMED REAL
      INCONSISTENCY in this draft: Part 1's header uses an arabic numeral
      ("PART 1- PRELIMINARY") while every other Part uses a roman numeral
      with an em dash ("PART II—ESTABLISHMENT AND ACCREDITATION..."). This
      parser keeps whatever numeral the document itself actually prints
      for each Part (never forces one convention) -- the same "cite
      exactly what's really there" discipline the rest of this project
      follows for every other source document.

  Schedules (pages ~58 onward) are single-column and structurally a very
  different kind of document per schedule -- First Schedule is an
  application FORM, Second Schedule ("Universities Standards") is itself a
  ~100+ page technical-standards document with its own internal Parts/
  tables/field-classification tables, Third Schedule is a short fee list.
  Consistent with how this project already treats CORT's schedules (coarse,
  non-authoritative passages, never exact-match citation targets the way
  regulations are), this parser captures each schedule's own header +
  opening material as a representative content_summary -- NOT the complete
  text of a 100+ page schedule like the Second one, which would need its
  own dedicated structure to parse properly (a real future task, not
  something to fake tonight with an oversized single text blob).

OUTPUT: the exact same ProvisionRow / ScheduleRow dataclasses
governance_transcript_parser.py defines, so load_governance_to_db.py's
existing load_parsed_governance_corpus() can load this document's rows with
NO changes to any DB-writing code -- only the parsing differs.
"""
import re
from pathlib import Path

import pdfplumber

from app.ingestion.governance_transcript_parser import ProvisionRow, ScheduleRow

# Confirmed on real pages (2026-12-10): margin shoulder-notes sit left of
# this x-position; the regulation number + body text sit at or past it
# (lettered/numbered sub-clauses indent further right still, but never
# left of this line). 225, not 210: a wrapped margin title's second line
# can run as far right as x0=211 (confirmed real case: "Objects of" / "the"
# wrapping before "4." at x0=253) -- 210 misclassified that trailing "the"
# as body text, which broke the regulation-boundary regex by putting a
# stray word before the "4." it was meant to anchor on.
_MARGIN_BODY_SPLIT_X = 225

# A margin note found further than this many PDF points below a
# regulation's own first line is NOT that regulation's title (see module
# docstring's "Cap. 214" finding) -- it's ignored.
_MARGIN_TITLE_WINDOW_PT = 40

_PART_HEADER_RE = re.compile(r"^PART\s+([IVXLCM]+|\d+)[\s—-]+(.*)$")
_REG_START_RE = re.compile(r"^(\d+)\.\s*(.*)$")

_SCHEDULE_ORDINALS = ["First", "Second", "Third", "Fourth", "Fifth"]


def _words_by_line(page):
    """Groups a page's words into lines (same rounded `top`), each line
    split into (margin_text, body_text) -- returns a list of
    (top, margin_text, body_text) tuples in reading order."""
    words = page.extract_words()
    lines: dict[int, list] = {}
    for w in words:
        lines.setdefault(round(w["top"]), []).append(w)
    out = []
    for top in sorted(lines):
        line_words = sorted(lines[top], key=lambda w: w["x0"])
        # Skip the page-footer page-number (confirmed real, consistent
        # position: a single bare number at top=751 on every page) -- left
        # unfiltered it was leaking mid-sentence into whatever regulation's
        # body happened to be open across that page break.
        if len(line_words) == 1 and top > 740 and line_words[0]["text"].isdigit():
            continue
        margin = " ".join(w["text"] for w in line_words if w["x0"] < _MARGIN_BODY_SPLIT_X)
        body = " ".join(w["text"] for w in line_words if w["x0"] >= _MARGIN_BODY_SPLIT_X)
        out.append((top, margin.strip(), body.strip()))
    return out


def _find_schedules_start_page(pdf) -> int:
    """First page (0-indexed) whose text contains a real schedule header
    (not a Table-of-Contents mention, which always shares a page with the
    literal words "TABLE OF CONTENTS")."""
    for i, page in enumerate(pdf.pages):
        text = page.extract_text() or ""
        if "TABLE OF CONTENTS" in text:
            continue
        if re.search(r"^(FIRST|SECOND|THIRD)\s+SCHEDULE\b", text, re.MULTILINE):
            return i
    raise ValueError("No real (non-TOC) schedule header found -- check the PDF structure again before assuming "
                      "this split point still holds.")


def _find_regulations_start_page(pdf) -> int:
    """First page (0-indexed) that holds real regulation content, skipping the
    front-matter "ARRANGEMENT OF REGULATIONS" table of contents (confirmed
    real case: pages 1-4 of the 2026 draft are pure TOC and, left unskipped,
    their "<N>-<title>" entries get misread as margin shoulder-notes and
    dumped wholesale onto Regulation 1). Anchored on the enacting clause
    ("IN EXERCISE of the powers...") that Kenyan statutory instruments place
    immediately before Part I / Regulation 1 -- confirmed to appear exactly
    once in the real 2026 draft, on the true content-start page."""
    for i, page in enumerate(pdf.pages):
        text = page.extract_text() or ""
        if re.search(r"IN EXERCISE of the powers", text, re.IGNORECASE):
            return i
    raise ValueError("No enacting clause (\"IN EXERCISE of the powers...\") found -- check the PDF structure "
                      "again before assuming this split point still holds.")


def parse_university_regulations(path: str | Path, *, source_document: str) -> tuple[list[ProvisionRow], list[ScheduleRow]]:
    with pdfplumber.open(path) as pdf:
        schedules_start = _find_schedules_start_page(pdf)
        regulations_start = _find_regulations_start_page(pdf)

        # --- Parts & Regulations -------------------------------------------------
        current_part_number = None
        current_part_title_lines: list[str] = []
        in_part_header = False
        provisions: list[ProvisionRow] = []
        last_reg_number = 0  # the last regulation number actually ACCEPTED (not just buffered)

        reg_number = None
        reg_margin_lines: list[str] = []
        reg_body_lines: list[str] = []
        reg_start_top = None
        reg_page = None
        last_margin_top = None  # top of the last margin line accepted for the current regulation
        # Margin (shoulder-note) text seen that didn't belong to the regulation
        # that was open at the time -- see the module docstring for why: a
        # title's lines don't reliably share a rounded 'top' with the body
        # line they describe, so a title's opening line(s) often arrive while
        # the PREVIOUS regulation is still "current" (wrong page, or too far
        # past that regulation's own start-top window). Rather than drop that
        # text, it's held here and handed to whichever regulation starts next
        # -- but ONLY if it's on the SAME page as that next regulation's own
        # start (confirmed real case: a stray "Cap. 210." cross-reference can
        # sit deep inside an earlier regulation's body, a full page or more
        # before the next regulation begins -- same-page is what separates
        # that from a genuine title that started wrapping just ahead of its
        # number, which was confirmed to always share a page with it).
        pending_margin_lines: list[tuple[int, str]] = []  # (page_index, text)

        def _flush_regulation():
            # Writes out whatever is currently buffered. Does NOT touch
            # last_reg_number -- that's updated the moment a new regulation is
            # ACCEPTED (see below), not when the previous one is flushed;
            # updating it here instead created a chicken-and-egg deadlock
            # (the acceptance check needs the new value before this function
            # would ever run).
            nonlocal reg_number, reg_margin_lines, reg_body_lines
            if reg_number is None:
                return
            # Known, deliberate limitation (display-only field, not used for
            # citation grounding -- see module docstring): a stray
            # cross-reference like "Cap. 210." occasionally lands in the
            # margin column right at a regulation boundary and gets
            # misattributed as part of a title (confirmed real cases:
            # regulations 12 and 53). Strip a leading "Cap. ..." fragment
            # when one slipped in; anything else is left as captured rather
            # than guessed at further.
            cleaned_margin = [m for m in reg_margin_lines if not re.match(r"^Cap\.?\s*[\dA-Z]+\.?$", m)]
            provisions.append(ProvisionRow(
                part_number=current_part_number,
                part_title=" ".join(current_part_title_lines).strip(),
                regulation_number=reg_number,
                margin_title=" ".join(cleaned_margin).strip() or f"Regulation {reg_number}.",
                full_text=" ".join(reg_body_lines).strip(),
                status="in_force",
                supersession_note=None,
                source_document=source_document,
            ))
            reg_number, reg_margin_lines, reg_body_lines = None, [], []

        for page_index in range(regulations_start, schedules_start):
            page = pdf.pages[page_index]
            for top, margin, body in _words_by_line(page):
                part_match = _PART_HEADER_RE.match(body) if body else None
                is_allcaps_continuation = (
                    in_part_header and bool(body) and body == body.upper() and not _REG_START_RE.match(body)
                )

                if part_match:
                    _flush_regulation()
                    current_part_number = part_match.group(1)
                    current_part_title_lines = [part_match.group(2)]
                    in_part_header = True
                    # Any stray margin-zone text seen before this Part header
                    # (confirmed real case: the enacting-clause preamble on
                    # the same page as Part I has words landing in the
                    # margin column) is front matter, never a regulation
                    # title -- a real title always comes AFTER its Part
                    # header, never before.
                    pending_margin_lines = []
                    continue
                if is_allcaps_continuation:
                    current_part_title_lines.append(body)
                    continue
                in_part_header = False

                # A new regulation is recognized ONLY when the number is exactly the
                # next one expected -- see module docstring on why this (not just the
                # "<N>. " shape alone) is the safe anchor.
                reg_match = _REG_START_RE.match(body) if body else None
                if reg_match and int(reg_match.group(1)) == last_reg_number + 1:
                    _flush_regulation()
                    reg_number = int(reg_match.group(1))
                    last_reg_number = reg_number
                    reg_page = page_index
                    reg_start_top = top
                    reg_body_lines = [reg_match.group(2)] if reg_match.group(2) else []
                    carried = [text for pg, text in pending_margin_lines if pg == page_index]
                    reg_margin_lines = carried + ([margin] if margin else [])
                    pending_margin_lines = []
                    # Window is measured from the start, but a long wrapped
                    # title's own consecutive lines can still land here (see
                    # the rolling check below) -- this is just this
                    # regulation's own first-line anchor point.
                    last_margin_top = (reg_margin_lines and top) or reg_start_top
                    continue

                # Continuation of the current regulation's body/margin.
                if reg_number is not None:
                    if body:
                        reg_body_lines.append(body)
                    if margin:
                        # A wrapped title can run to any number of lines, so
                        # don't cap total distance from the regulation's
                        # start -- instead require each successive margin
                        # line to follow closely after the PREVIOUS one
                        # (confirmed real case: a 5-line title whose last
                        # line landed 41pt after the start, just past a fixed
                        # 40pt window, each line itself only ~10pt from the
                        # last).
                        if page_index == reg_page and (top - last_margin_top) <= _MARGIN_TITLE_WINDOW_PT:
                            reg_margin_lines.append(margin)
                            last_margin_top = top
                        else:
                            # Belongs to whichever regulation starts next, not
                            # this one (either the page already turned, or
                            # it's too far past this regulation's own start to
                            # be its title -- a stray cross-reference deep in
                            # the body, or the NEXT regulation's title
                            # beginning to wrap ahead of its number).
                            pending_margin_lines.append((page_index, margin))
                elif margin:
                    # No regulation open yet at all (e.g. between a Part
                    # header and its first regulation) -- still hold it.
                    pending_margin_lines.append((page_index, margin))
        _flush_regulation()

        # --- Schedules (coarse -- see module docstring) --------------------------
        # Real start page of each ordinal's content (skipping any TOC mention).
        ordinal_start_pages: dict[str, int] = {}
        for i in range(schedules_start, len(pdf.pages)):
            text = pdf.pages[i].extract_text() or ""
            if "TABLE OF CONTENTS" in text:
                continue
            m = re.search(r"^(FIRST|SECOND|THIRD|FOURTH|FIFTH)\s+SCHEDULE\b", text, re.MULTILINE)
            if m:
                ordinal = m.group(1).title()
                if ordinal not in ordinal_start_pages:
                    ordinal_start_pages[ordinal] = i

        ordered = sorted(ordinal_start_pages.items(), key=lambda kv: kv[1])
        schedules: list[ScheduleRow] = []
        for idx, (ordinal, start_page) in enumerate(ordered):
            end_page = ordered[idx + 1][1] if idx + 1 < len(ordered) else len(pdf.pages)
            chunks = []
            total_chars = 0
            for p in range(start_page, end_page):
                t = pdf.pages[p].extract_text() or ""
                chunks.append(t)
                total_chars += len(t)
                if total_chars > 6000:  # representative excerpt, not the whole schedule -- see module docstring
                    break
            summary = "\n".join(chunks)[:6000]
            schedules.append(ScheduleRow(
                ordinal=ordinal,
                header_regulation_ref=None,
                content_summary=summary,
                body_text_regulation_refs=[],
                source_document=source_document,
            ))

    return provisions, schedules


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.ingestion.university_regulations_parser <path-to-pdf>")
    path = sys.argv[1]
    provisions, schedules = parse_university_regulations(path, source_document=Path(path).name)

    print(f"Parsed {len(provisions)} regulations and {len(schedules)} schedules from {path}\n")
    print("--- Regulations (first 5 and last 5) ---")
    for r in (provisions[:5] + provisions[-5:] if len(provisions) > 10 else provisions):
        print(f"  Part {r.part_number} Reg {r.regulation_number}: {r.margin_title!r}")

    print(f"\n--- Schedules ({len(schedules)}) ---")
    for s in schedules:
        print(f"  {s.ordinal} Schedule -- {len(s.content_summary)} chars captured")

    numbers = [r.regulation_number for r in provisions]
    if numbers:
        gaps = sorted(set(range(min(numbers), max(numbers) + 1)) - set(numbers))
        print(f"\nRegulation numbers span {min(numbers)}-{max(numbers)}; missing: {gaps or 'none'}")
