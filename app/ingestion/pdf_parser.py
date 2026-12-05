"""Parse a KICD Junior School Curriculum Design PDF (e.g. GRADE 7 ENGLISH).

Built against the real document structure, confirmed by inspection of a real
KICD curriculum design PDF (Dec 2026):

  - Learning Area and Grade are set once per document, from its cover page --
    NOT a table column. Pass them in explicitly (read them off the cover
    yourself and supply as arguments); don't try to auto-detect them.
  - "THEME X.0: NAME" headings appear in the page text, between tables, and
    group several strands. This is a real hierarchy level the earlier draft
    of this parser missed entirely.
  - Each table has exactly 5 columns, in this fixed order throughout the
    whole document: Strand | Sub strand | Specific Learning Outcomes |
    Suggested Learning Experiences | Key Inquiry Question(s).
  - Strand and Sub-strand cells carry KICD's OWN numbering as plain text,
    e.g. "1.1 Listening and Speaking" or "1.1.1 Conversational Skills: Polite
    Language (2 lessons)". Use that numbering as the real code -- never
    invent one. This replaces the earlier version's random uuid suffix,
    which would have made the exact-match grounding check meaningless.
  - After each data row, the SAME table carries extra rows that are not part
    of the 5-column structure: "Core Competencies" / "Core Competencies to
    be developed:", "Pertinent and Contemporary Issues (PCIs)", "Values:",
    "Link to other subjects:" -- each a label plus a bullet list, sometimes
    spanning what looks like the full row width. These attach to the sub-
    strand entry immediately above them, and can continue onto the next
    page WITHOUT the 5-column header repeating.

Because of that last point, this parser works row-by-row across the whole
document (not table or page at a time): it keeps a "current" sub-strand
entry open until the next real data row starts, so a label block that
spills onto the next page still attaches to the right entry.

Note on numbering schemes (added after Grade 8 Agriculture & Nutrition):
some subjects use a 2-level Strand/Sub-strand numbering scheme ("1.0"
Strand, "1.1" Sub-strand) instead of Grade 7 English's 3-level scheme
("1.1" Strand, "1.1.1" Sub-strand). `_SUBSTRAND_CODE_RE` accepts either
shape. Some subjects also carry a per-strand "Suggested Assessment
Methods" recap table that reuses the strand numbers in its own first
column with no numeric sub-strand code in the second -- the normal-row
branch below requires a real sub-strand code before treating a row as a
new entry, specifically to skip that kind of table rather than mistake it
for curriculum content.
"""
import re
from dataclasses import dataclass, field

try:
    import pdfplumber
except ImportError:
    raise SystemExit('Missing dependency. Run: pip install pdfplumber')

_THEME_RE = re.compile(r"THEME\s+([\d.]+)\s*:\s*(.+)", re.IGNORECASE)
# Code/title separator is inconsistent in the source document: usually a
# space ("1.1 Listening"), but sometimes a trailing period before the space
# ("3.2.1. Reading"), a colon ("7.3.1: Personal..."), or nothing at all
# ("7.2.1Intensive..."). Accept any of those. `\.+` (not `\.`) also absorbs
# an occasional doubled dot inside the code itself (e.g. "11..4.1").
_CODE_TITLE_RE = re.compile(r"^(\d+(?:\.+\d+)*)[.:]?\s*(.*)$", re.DOTALL)
_LESSONS_RE = re.compile(r"\(\s*(\d+)\s*lessons?\s*\)", re.IGNORECASE)

_LABEL_PATTERNS = {
    "core_competencies": re.compile(r"core compet", re.IGNORECASE),
    "pcis": re.compile(r"pertinent and contemporary", re.IGNORECASE),
    "core_values": re.compile(r"^values\s*:?", re.IGNORECASE),
    "link_to_other_subjects": re.compile(r"link to other subjects", re.IGNORECASE),
}


@dataclass
class CurriculumRow:
    learning_area: str
    grade: str
    theme_code: str = ""
    theme_title: str = ""
    strand_code: str = ""
    strand_title: str = ""
    sub_strand_code: str = ""
    sub_strand_title: str = ""
    lesson_count: int | None = None
    specific_outcomes: str = ""
    suggested_activities: str = ""
    needs_review: bool = False
    key_inquiry_questions: list = field(default_factory=list)
    core_competencies: list = field(default_factory=list)
    core_competencies_text: str = ""
    pcis: list = field(default_factory=list)
    pcis_text: str = ""
    core_values: list = field(default_factory=list)
    values_text: str = ""
    link_to_other_subjects: str = ""
    source_document: str = ""
    source_page: int = 0


def _clean(text) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


_BULLET_MARKER_RE = re.compile(r"^\s*(?:[a-z]\)|\d+[.)]|[-•]|)\s*")


def _split_bullets(text: str) -> list:
    """Splits on bullet markers, not on every line break. pdfplumber reflows
    a single wrapped sentence across several lines (e.g. "...self-" then
    "introduction with peers." on the next line with no marker) -- those
    must be rejoined into one bullet, not treated as two."""
    if not text:
        return []
    out: list = []
    current: str | None = None
    for raw_line in re.split(r"\n", text):
        line = raw_line.strip()
        if not line:
            continue
        m = _BULLET_MARKER_RE.match(line)
        if m:
            if current is not None:
                out.append(current.strip())
            current = line[m.end():].strip()
        else:
            # Continuation of the previous bullet's wrapped text, or (if no
            # bullet marker has appeared yet) a run-on single bullet.
            current = f"{current} {line}".strip() if current is not None else line
    if current is not None:
        out.append(current.strip())
    return out


def _parse_code_title(cell_text: str):
    """'1.1.1 Conversational Skills: Polite Language\n\n(2 lessons)' ->
    code='1.1.1', title='Conversational Skills: Polite Language', lessons=2."""
    text = cell_text or ""
    lessons = None
    m = _LESSONS_RE.search(text)
    if m:
        lessons = int(m.group(1))
        text = _LESSONS_RE.sub("", text)
    text = _clean(text)
    m = _CODE_TITLE_RE.match(text)
    if m:
        code = re.sub(r"\.{2,}", ".", m.group(1))  # normalize an occasional doubled dot
        return code, _clean(m.group(2)), lessons
    return "", text, lessons


_STRAND_CODE_RE = re.compile(r"^\d+\.\d+$")
_SUBSTRAND_CODE_RE = re.compile(r"^\d+\.\d+(?:\.\d+)?$")


def _classify_label_row(cell_text: str):
    """Does this row's text start with one of the known section labels?
    Returns (field_name, body_text) or (None, None)."""
    text = (cell_text or "").strip()
    first_line, _, rest = text.partition("\n")
    for field_name, pattern in _LABEL_PATTERNS.items():
        if pattern.search(first_line):
            return field_name, rest if rest else text[len(first_line):].strip()
    return None, None


def parse_pdf(path: str, learning_area: str, grade: str) -> list:
    """Returns a list of CurriculumRow, one per sub-strand entry.

    `learning_area` and `grade` come from the document's cover page -- read
    them yourself and pass them in (e.g. parse_pdf(path, "English", "7")).
    """
    results: list = []
    current: CurriculumRow | None = None
    theme_code, theme_title = "", ""

    def finalize():
        nonlocal current
        if current is not None:
            results.append(current)
            current = None

    with pdfplumber.open(path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            page_text = page.extract_text() or ""
            for m in _THEME_RE.finditer(page_text):
                title_raw = m.group(2)
                if re.search(r"\.{3,}", title_raw):
                    continue  # a Table of Contents line, not a real section heading
                theme_code, theme_title = m.group(1), _clean(title_raw)

            for table in page.extract_tables() or []:
                for raw_row in table:
                    # Keep an un-collapsed copy for label/body splitting --
                    # _clean() flattens the "Core Competencies\n* body text"
                    # newline into a space, which erases the one thing
                    # _classify_label_row() uses to tell label from body.
                    raw_cells = [(c or "").strip() for c in raw_row]
                    cells = [_clean(c) for c in raw_row]
                    non_empty = [c for c in cells if c]
                    if not non_empty:
                        continue

                    # Skip the repeated header row, 5-column or (see below) wide.
                    if cells and cells[0].lower().startswith("strand"):
                        continue

                    # A handful of pages (seen at 66, 126-130 in the Grade 7
                    # English document) have a stray extra gridline that
                    # splits the normal 5 logical columns into 7-12 physical
                    # ones, AND shifts body text across that extra boundary
                    # inconsistently with where the header text itself sits.
                    # Column-position-based mapping (cells[0..4]) is not
                    # reliable there. Rather than guess a split for Outcomes/
                    # Activities/KIQ and risk inserting wrong text under a
                    # real, citable Strand/Sub-strand code, pull out the two
                    # codes (which stay clean even on these pages) and keep
                    # the rest as one unsplit blob, flagged for manual review.
                    if len(raw_row) > 6:
                        wide_strand_code = wide_strand_title = ""
                        wide_sub_code = wide_sub_title = ""
                        wide_lessons = None
                        rest_idx = None
                        for idx, c in enumerate(cells):
                            if not c:
                                continue
                            code, title, lessons = _parse_code_title(c)
                            if not wide_strand_code and _STRAND_CODE_RE.match(code):
                                wide_strand_code, wide_strand_title = code, title
                                continue
                            if wide_strand_code and not wide_sub_code and _SUBSTRAND_CODE_RE.match(code):
                                wide_sub_code, wide_sub_title, wide_lessons = code, title, lessons
                                rest_idx = idx + 1
                                break
                        if wide_strand_code and wide_sub_code:
                            finalize()
                            rest_text = " ".join(c for c in cells[rest_idx:] if c)
                            current = CurriculumRow(
                                learning_area=learning_area, grade=grade,
                                theme_code=theme_code, theme_title=theme_title,
                                strand_code=wide_strand_code, strand_title=wide_strand_title,
                                sub_strand_code=wide_sub_code, sub_strand_title=wide_sub_title,
                                lesson_count=wide_lessons,
                                specific_outcomes=rest_text,
                                needs_review=True,
                                source_document=path, source_page=page_num,
                            )
                            continue
                        # A continuation row of the same anomalous wide table
                        # (no new Strand/Sub-strand code in this row): fall
                        # through to the same label/continuation handling
                        # used for normal-width rows, via `cells`/`raw_cells`
                        # already computed above.

                    # A normal data row: first column (Strand) parses to a real
                    # "N.N" code, e.g. "1.1 Listening and Speaking" -- never a
                    # bare index number like "1." from an unrelated table. Also
                    # require a real second column: a handful of pages (the
                    # same ones with the wide-table anomaly above) additionally
                    # emit degenerate 1-column "echo" tables that repeat
                    # fragments of a code/title already captured elsewhere
                    # (e.g. a lone row reading just "13.3 Grammar"). A genuine
                    # data row always has Strand and Sub-strand side by side in
                    # two columns; a 1-column row can never actually hold both,
                    # so it can't be a real new entry -- without this guard
                    # such a row would be mistaken for one, prematurely
                    # closing out the entry actually in progress and seeding a
                    # garbage duplicate from the echoed fragment.
                    strand_code, strand_title, _ = _parse_code_title(cells[0] if cells else "")
                    if strand_code and re.match(r"^\d+\.\d+", strand_code) and len(cells) >= 2:
                        sub_code, sub_title, lessons = _parse_code_title(cells[1] if len(cells) > 1 else "")
                        if not sub_code:
                            # A strand-numbered row with no numeric sub-strand
                            # code in column 2 isn't a real Strand/Sub-strand
                            # data row -- every genuine one has both, per the
                            # document's own 5-column structure. Seen in
                            # practice: a per-strand "Suggested Assessment
                            # Methods" recap table that reuses the same
                            # strand numbers ("1.0", "2.0"...) in its own
                            # first column. Skip it rather than corrupting
                            # whatever entry is still open, or manufacturing
                            # a bogus flagged entry for it.
                            continue
                        finalize()
                        current = CurriculumRow(
                            learning_area=learning_area, grade=grade,
                            theme_code=theme_code, theme_title=theme_title,
                            strand_code=strand_code, strand_title=strand_title,
                            sub_strand_code=sub_code, sub_strand_title=sub_title,
                            lesson_count=lessons,
                            specific_outcomes=cells[2] if len(cells) > 2 else "",
                            suggested_activities=cells[3] if len(cells) > 3 else "",
                            key_inquiry_questions=_split_bullets(cells[4] if len(cells) > 4 else ""),
                            source_document=path, source_page=page_num,
                        )
                        continue

                    # Otherwise: a label block (Core Competencies / PCIs /
                    # Values / Link to other subjects), possibly continuing
                    # onto a new page -- attaches to `current` if one is open.
                    if current is None:
                        continue  # stray text before any entry has started
                    # Use the un-collapsed cells here so the label/body
                    # newline survives for _classify_label_row() to split on.
                    raw_non_empty = [c for c in raw_cells if c]
                    combined_raw = "\n".join(raw_non_empty)
                    field_name, body_raw = _classify_label_row(combined_raw)
                    body = _clean(body_raw)
                    if field_name == "core_competencies":
                        current.core_competencies_text = (current.core_competencies_text + " " + body).strip()
                        current.core_competencies = (current.core_competencies + _split_bullets(body_raw)) if body else current.core_competencies
                    elif field_name == "pcis":
                        current.pcis_text = (current.pcis_text + " " + body).strip()
                        current.pcis = (current.pcis + _split_bullets(body_raw)) if body else current.pcis
                    elif field_name == "core_values":
                        current.values_text = (current.values_text + " " + body).strip()
                        current.core_values = (current.core_values + _split_bullets(body_raw)) if body else current.core_values
                    elif field_name == "link_to_other_subjects":
                        current.link_to_other_subjects = (current.link_to_other_subjects + " " + body).strip()
                    else:
                        # Unrecognized continuation text -- most commonly the
                        # tail of "Suggested Learning Experiences" wrapping
                        # onto a new page/table under its own cell. Append it
                        # there rather than silently dropping it.
                        combined_clean = " ".join(c for c in cells if c)
                        if combined_clean:
                            current.suggested_activities = (current.suggested_activities + " " + combined_clean).strip()

    finalize()

    # Final safety net, independent of *why* a row was malformed: the
    # grounding check this whole pipeline exists for only works if every
    # stored passage carries a real, citable KICD code. Rather than enumerate
    # every possible PDF-extraction quirk (stray overlapping text layers,
    # OCR artifacts, etc.) as its own special case, validate the two codes
    # on every entry here and flag anything that didn't come out clean --
    # catches one-offs the targeted fixes above don't, at the cost of a
    # false positive now and then (acceptable; a flagged-but-fine entry is
    # cheap to clear on review, an unflagged-but-wrong one is not).
    for r in results:
        if not (_STRAND_CODE_RE.match(r.strand_code) and _SUBSTRAND_CODE_RE.match(r.sub_strand_code)):
            r.needs_review = True

    return results


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 4:
        raise SystemExit("Usage: python pdf_parser.py <path-to-pdf> <learning-area> <grade>")
    extracted = parse_pdf(sys.argv[1], sys.argv[2], sys.argv[3])
    flagged = [r for r in extracted if r.needs_review]
    print(f"Extracted {len(extracted)} sub-strand entries from {sys.argv[1]}")
    if flagged:
        print(f"NEEDS REVIEW: {len(flagged)} entries hit an anomalous PDF table layout "
              f"(extra gridlines split the normal 5 columns). Their Strand/Sub-strand "
              f"codes are reliable; Outcomes/Activities/KIQ were kept as one unsplit "
              f"blob instead of guessed at. Review before loading:")
        for r in flagged:
            print(f"  - {r.strand_code} / {r.sub_strand_code} ({r.sub_strand_title}), page {r.source_page}")
    for r in extracted[:3]:
        print("---")
        print(f"Theme {r.theme_code}: {r.theme_title}")
        print(f"Strand {r.strand_code}: {r.strand_title}")
        print(f"Sub-strand {r.sub_strand_code}: {r.sub_strand_title} ({r.lesson_count} lessons)")
        print(f"Outcomes: {r.specific_outcomes[:120]}...")
        print(f"KIQs: {r.key_inquiry_questions}")
        print(f"Core competencies: {r.core_competencies}")
        print(f"PCIs: {r.pcis}")
        print(f"Values: {r.core_values}")
