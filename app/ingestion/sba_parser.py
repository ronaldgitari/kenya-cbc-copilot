"""Parse a KNEC School-Based Assessment (SBA) Scoring Guide PDF.

Built against three real document structures now:

  1. TASK-BASED (e.g. Grade 8 English, Dec 2026): "SECTION A" -> "TASK N:
     TITLE", each task heading grouping one or more rubric tables
     underneath it. See _parse_criteria_table()'s docstring for the real
     header-splitting/column-drift quirks found on this shape.

  2. STRAND-BASED, explicit columns (e.g. Grade 8 Social Studies, Dec
     2026): no "TASK N:" heading anywhere in the actual content -- "TASK
     N" text only appears on a separate, blank mark-sheet/gradebook
     template page, which has no rubric table under it and is correctly
     ignored. Instead there is ONE continuous rubric table (possibly split
     across pages) organized by curriculum STRAND NAME, not task:

       ['', '1', '2', '3', '4', 'Questio\\nn\\nNumber\\ns', 'SCOR\\nE']
       [None, 'Below\\nExpectatio\\nn', 'Approachin\\ng\\nExpectation',
        'Meeting\\nExpectatio\\nn', 'Exceeding\\nExpectatio\\nn', None, None]
       ['Social\\nStudies\\nPersonal\\nDevelopmen\\nt', 'Any\\nlearner\\n...',
        ..., '1a', '5']

     Two things make this a genuinely different shape, not just a
     differently-worded version of the Criteria table:
       - There is no "Level N" text anywhere in the header (the regex
         _parse_criteria_table() relies on). The level is given two other
         ways instead: a bare digit 1-4 in one header row, and a label
         (Below/Approaching/Meeting/Exceeding Expectation) one row below
         it. _parse_strand_table() matches on the label text first (more
         semantically grounded, and correct even if a future document
         reorders the digit columns) and falls back to the bare digit only
         when no label matches.
       - Each row carries two extra pieces of metadata the task-based
         table never has: which exam question number(s) it covers, and
         its own max marks -- found by header text containing
         "question"+"number" / "score" respectively, not by a fixed
         column position (same column-position-agnostic spirit as
         _parse_criteria_table()).

  3. STRAND-BASED, embedded prose (e.g. Grade 8 Mathematics "for VI", Dec
     2026): same strand-per-row idea as #2, but with NO "Question Number"/
     "Score" columns at all -- a strand's question numbers and total marks
     are embedded as free text inside the strand-name cell instead
     ("NUMBERS: ... Question nos. 1,2,3,4,5 and 6 (14 marks)"), pulled out
     with regex by _extract_question_numbers_and_marks(). Its level
     columns use different wording too ("EXCEEDS EXPECTATION" rather than
     Social Studies' "Exceeding Expectation" -- _LEVEL_LABEL_MAP carries
     both forms), but in the SAME left-to-right order as the task-based
     table (Exceeds -> Below), unlike Social Studies' reversed order --
     irrelevant in practice since level columns are matched by label text,
     never by position, in either sub-shape. Detected without any
     "Question Number"/"Score" signal at all: by at least 3 of the 4
     expectation-level labels appearing as distinct header columns, which
     is why _is_strand_rubric_table() must also rule out the task-based
     Criteria table (whose header carries the same label wording, just
     combined with "(Level N)" and keyed under a literal "Criteria" first
     column) before trusting that signal. A strand's own name/description/
     question-list/mark-total text is also not reliably confined to one
     row or even one column: a stray pdfplumber table-merge quirk can land
     a strand's name one column over from its neighbors, and spill its
     description across several FOLLOWING rows that carry no level-column
     content at all -- see _parse_strand_table()'s docstring for how those
     continuation rows are folded back into the record they belong to.

     A strand-based document (either sub-shape) has no task subdivision at
     all: the whole document maps to ONE RubricSet (organization_type=
     "strand", task_number/task_title left None), accumulated completely
     separately from the task-based `current` RubricSet so a stray table
     of either shape can never corrupt the other's state.

  IMPORTANT, both shapes: `learning_area` and `grade` come from the
  document's cover page/title -- read them yourself and pass them in, in
  the SAME plain subject-name form used for curriculum ingestion (e.g.
  "Social Studies", not "Social studies scoring guide" or "social studies
  scoring guide") so the SBA citation code's abbreviation matches the KICD
  curriculum code's abbreviation for the same subject.

  See load_sba_to_db.py's docstring for how a citable code is assigned to
  each shape -- this project assigns one deterministically in both cases;
  neither document numbers its own rubric rows the way a KICD curriculum
  design numbers its strands.
"""
import re
from dataclasses import dataclass, field

try:
    import pdfplumber
except ImportError:
    raise SystemExit('Missing dependency. Run: pip install pdfplumber')

_SECTION_RE = re.compile(r"SECTION\s+([A-Z0-9]+)", re.IGNORECASE)
_TASK_RE = re.compile(r"TASK\s+(\d+)\s*:\s*(.+)", re.IGNORECASE)
_LEVEL_RE = re.compile(r"Level\s*(\d+)", re.IGNORECASE)

_LEVEL_LABEL_MAP = {
    "belowexpectation": 1,
    "approachingexpectation": 2,
    "approachesexpectation": 2,  # Mathematics (found 2026-12-03) uses "Approaches", not "Approaching"
    "meetingexpectation": 3,
    "meetsexpectation": 3,       # Mathematics: "Meets" rather than "Meeting"
    "exceedingexpectation": 4,
    "exceedsexpectation": 4,     # Mathematics: "Exceeds" rather than "Exceeding"
}

_QUESTION_NOS_RE = re.compile(r"question\s+nos?\.?\s*([\d][\d,\s]*(?:and\s*\d+)?)", re.IGNORECASE)
_TOTAL_MARKS_RE = re.compile(r"\((\d+)\s*marks?\)", re.IGNORECASE)
_HEADING_RE = re.compile(r"^([A-Z][A-Za-z ]*?)[:,]")


def _extract_question_numbers_and_marks(blob: str) -> tuple[list, int | None]:
    """Pulls question numbers and a strand's total marks out of free prose,
    for the embedded-prose strand shape (Grade 8 Mathematics, found
    2026-12-03) where neither has its own column -- both are embedded
    inside the strand-name cell as text instead, e.g. "Question nos.
    1,2,3,4,5 and 6 ... (14 marks)" or "Question no.19 and 20 (5 marks)".

    Pulls every digit out of whichever "Question nos..." phrase is found
    via re.findall, rather than trying to parse comma/space/"and"
    separators individually -- the real document mixes all three in the
    same cell. Takes the LAST "(N marks)" match in the blob, since a
    strand's own total always comes after its per-level mark-range prose,
    never before it."""
    question_numbers: list = []
    m = _QUESTION_NOS_RE.search(blob)
    if m:
        question_numbers = re.findall(r"\d+", m.group(1))

    max_marks = None
    marks_matches = _TOTAL_MARKS_RE.findall(blob)
    if marks_matches:
        max_marks = int(marks_matches[-1])

    return question_numbers, max_marks


def _clean(text) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _squash(text) -> str:
    """Lowercases and strips everything but letters/digits -- used only for
    structural signal-matching (detecting a strand table, matching a level
    label), never for the actual extracted content, since pdfplumber's
    mid-word line wraps (e.g. 'Expectatio\\nn') would otherwise break a
    plain substring test like "expectation" in text.lower()."""
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def _parse_level(cell_text: str) -> int | None:
    m = _LEVEL_RE.search(cell_text or "")
    return int(m.group(1)) if m else None


def _group_words_into_lines(words, tol: float = 2.0):
    """Groups word dicts (from page.extract_words()) into visual lines by
    their 'top' y-coordinate, tolerant of small sub-pixel differences
    within the same printed line."""
    lines = []
    current: list = []
    current_top = None
    for w in sorted(words, key=lambda w: w["top"]):
        if current_top is None or abs(w["top"] - current_top) <= tol:
            current.append(w)
            current_top = w["top"] if current_top is None else current_top
        else:
            lines.append(current)
            current = [w]
            current_top = w["top"]
    if current:
        lines.append(current)
    return lines


def _page_events(page):
    """Returns (top, kind, data) tuples for one page, SORTED by vertical
    position, so a heading and a table are processed in the order they
    actually appear on the printed page -- see the module docstring for
    why that matters more than it sounds like it should."""
    events = []
    words = page.extract_words() or []
    for line_words in _group_words_into_lines(words):
        line_words = sorted(line_words, key=lambda w: w["x0"])
        line_text = " ".join(w["text"] for w in line_words)
        top = min(w["top"] for w in line_words)
        for m in _SECTION_RE.finditer(line_text):
            events.append((top, "section", m.group(1).upper()))
        for m in _TASK_RE.finditer(line_text):
            events.append((top, "task", (m.group(1), _clean(m.group(2)))))

    for table in page.find_tables() or []:
        rows = table.extract()
        top = table.bbox[1]
        events.append((top, "table", rows))

    events.sort(key=lambda e: e[0])
    return events


def _cell(row, idx: int) -> str:
    return _clean(row[idx]) if idx < len(row) and row[idx] else ""


_HEADER_CONTINUATION_WORDS = {"criteria", "task", "abilities"}


def _header_rows_and_data_start(table):
    """Shared by all three table parsers: a row belongs to the header for
    as long as its own first ('Criteria' / strand-name / task-label) cell
    is either blank OR is itself one of a small set of known header-label
    words (_HEADER_CONTINUATION_WORDS), not real row content. The first
    row whose column-0 text is neither blank nor one of those words is the
    first data row. Handles a single combined header cell or the same text
    split across several leading rows, in any of the three table shapes.

    The word-list exists because of a real quirk (Grade 8 Pre-Technical
    Studies, found 2026-12-03): its rubric table's header is split across
    FOUR rows, and the third one has the literal word "Task" in column 0
    (['Task', 'Expectation', 'Expectation', 'Expectation', 'Expectation',
    '', 'Score']) -- a column label, not a task-row's own name. A plain
    "is column 0 blank" check would have wrongly treated that row as the
    first real data row (a bogus 4th "criterion" made of nothing but
    header words), silently corrupting the real 3-row result. "Criteria"
    already needed the same treatment for the task-based table's own
    header, which is why this is one shared word-list rather than a
    special case bolted onto one caller."""
    header_rows = [table[0]]
    data_start = 1
    for row in table[1:]:
        cell0 = _squash(_cell(row, 0))
        if cell0 and cell0 not in _HEADER_CONTINUATION_WORDS:
            break
        header_rows.append(row)
        data_start += 1
    return header_rows, data_start


def _combined_header(table, header_rows, n_cols):
    combined = []
    for col in range(n_cols):
        parts = [_cell(row, col) for row in header_rows]
        combined.append(" ".join(p for p in parts if p))
    return combined


def _parse_criteria_table(table: list) -> list[tuple[str, dict]]:
    """Parses a 'Criteria' rubric table into a list of
    (criterion_name, {level: descriptor_text}) tuples.

    Does NOT assume the header is exactly row 0, and does NOT assume a
    level's descriptor lands in the same column index as that level's own
    header text. Both assumptions hold for most tables in this document but
    broke on Grade 8 English's Task 6 (Writing) table -- see the module
    docstring for the real header dump that drove this:

      - The header can be split across several leading rows (a row is part
        of the header as long as its own first cell -- the "Criteria"
        column -- is blank; the first row with real text in column 0 is the
        first data/criterion row). This handles both a single
        "Exceeding\\nExpectation\\n(Level 4)" header cell (1 header row) and
        the same text split across 3 header rows, one phrase per row.
      - Each level's column is found by combining all header rows' text per
        column and searching each column's combined text for "Level N" --
        giving an "anchor" column per level, not assumed to be in a fixed
        position.
      - A data row's descriptor for a given level is read from a *bucket*
        of columns around that level's anchor (the midpoint between it and
        each neighboring anchor), not the anchor column itself -- so a
        descriptor one column off from its own header's anchor (as seen on
        the real Task 6 table) is still attributed to the right level,
        while staying out of a neighboring level's bucket.
    """
    if not table:
        return []
    n_cols = max(len(row) for row in table)

    header_rows, data_start = _header_rows_and_data_start(table)
    combined_header = _combined_header(table, header_rows, n_cols)

    anchors = [(col, lvl) for col, text in enumerate(combined_header)
               if (lvl := _parse_level(text))]
    if not anchors:
        return []

    boundaries = [(anchors[i][0] + anchors[i + 1][0]) // 2 for i in range(len(anchors) - 1)]
    buckets = []  # (level, col_start, col_end) inclusive, columns 1.. (0 is the criteria name)
    for i, (_col, lvl) in enumerate(anchors):
        start = 1 if i == 0 else boundaries[i - 1] + 1
        end = (n_cols - 1) if i == len(anchors) - 1 else boundaries[i]
        buckets.append((lvl, start, end))

    criteria = []
    for row in table[data_start:]:
        name = _cell(row, 0)
        if not name:
            continue
        descriptors = {}
        for lvl, start, end in buckets:
            text = " ".join(_cell(row, c) for c in range(start, end + 1) if _cell(row, c))
            if text:
                descriptors[lvl] = text
        criteria.append((name, descriptors))

    return criteria


def _is_strand_rubric_table(table: list) -> bool:
    """True if `table` is either real strand-based rubric shape (see module
    docstring). Two independent signals, either one sufficient:

      1. Social Studies shape: header text containing both 'question'+
         'number' and 'score' ANYWHERE in the table's first few rows (not a
         fixed column), matched against a whitespace-stripped lowercase
         form of the text so a mid-word line wrap like
         'Questio\\nn\\nNumber\\ns' still matches.
      2. Mathematics shape (found 2026-12-03): no such columns at all, so
         instead this looks for at least 3 of the 4 expectation-level
         labels (_LEVEL_LABEL_MAP) appearing as DISTINCT header columns.
         This signal alone would also fire on a task-based Criteria
         table's own header, which carries the same "Exceeding
         Expectation"-style wording (just combined with "(Level 4)") --
         ruled out first by checking the header's own first column, which
         is reliably the literal word "Criteria" on that table and never
         is on either real strand-based table.

    Scoped to real SBA scoring-guide tables; a model-answer page's prose
    never happens to trigger either signal, so this is safe to run on
    every table pdfplumber finds without a prior 'is this a rubric table
    at all' check."""
    if not table:
        return False
    sample_text = " ".join(_cell(row, c) for row in table[:3] for c in range(len(row)))
    squashed_sample = _squash(sample_text)
    if "questionnumber" in squashed_sample and "score" in squashed_sample:
        return True

    n_cols = max(len(row) for row in table)
    header_rows, _data_start = _header_rows_and_data_start(table)
    combined_header = _combined_header(table, header_rows, n_cols)
    if not combined_header or _squash(combined_header[0]).startswith("criteria"):
        return False

    matched_levels = set()
    for text in combined_header:
        squashed = _squash(text)
        for label, lvl in _LEVEL_LABEL_MAP.items():
            if label in squashed:
                matched_levels.add(lvl)
    return len(matched_levels) >= 3


def _parse_strand_table(table: list) -> list[tuple[str, dict, list, int | None]]:
    """Parses a strand-based rubric table into a list of
    (criterion_name, {level: descriptor_text}, question_numbers, max_marks)
    tuples. Handles both real strand sub-shapes (see module docstring) by
    branching once the header's been read, since they need genuinely
    different row-reading logic rather than one shared code path:

      - Social Studies shape (explicit 'Question Number'/'Score' columns):
        one strand per row, straight column reads -- unchanged from the
        original version of this function.
      - Mathematics shape (found 2026-12-03, no such columns at all): a
        strand's name/description/question-list/mark-total text isn't
        reliably confined to one row or even one column -- a stray
        pdfplumber table-merge quirk can land a strand's name one column
        over from its neighbors (still the same cell visually, just split
        across two grid positions), and its descriptive sentence can spill
        onto several FOLLOWING rows that carry no level-column content at
        all. Handled by: (1) treating every non-level column as part of
        one combined 'name blob' per row, instead of assuming column 0
        specifically; (2) a row with no level-column content at all is a
        CONTINUATION of the previous row's name blob, not a new, empty
        record -- only flushed once a row with real level-column content
        starts the next record (or the table ends). Question numbers and
        the strand's total marks are then pulled out of the finished blob
        with _extract_question_numbers_and_marks(), and the criterion name
        is whatever precedes the first ':' or ',' in it (matches every
        real strand heading seen so far: "NUMBERS:", "ALGEBRA:",
        "GEOMETRY,", ...) -- falls back to the whole blob if that pattern
        doesn't match, so an unexpected heading shape still gets a name
        rather than being silently dropped."""
    if not table:
        return []
    n_cols = max(len(row) for row in table)

    header_rows, data_start = _header_rows_and_data_start(table)
    combined_header = _combined_header(table, header_rows, n_cols)

    level_cols: dict[int, int] = {}
    question_col = None
    score_col = None
    for col, text in enumerate(combined_header):
        squashed = _squash(text)
        if not squashed:
            continue
        lvl = None
        for label, mapped_lvl in _LEVEL_LABEL_MAP.items():
            if label in squashed:
                lvl = mapped_lvl
                break
        if lvl is None and squashed in {"1", "2", "3", "4"}:
            lvl = int(squashed)
        if lvl is not None:
            level_cols[col] = lvl
        elif "questionnumber" in squashed:
            question_col = col
        elif "score" in squashed:
            score_col = col

    if not level_cols:
        return []

    if question_col is not None or score_col is not None:
        rows_out = []
        for row in table[data_start:]:
            name = _cell(row, 0)
            if not name:
                continue
            descriptors = {lvl: _cell(row, col) for col, lvl in level_cols.items() if _cell(row, col)}
            if not descriptors:
                continue

            question_numbers: list[str] = []
            if question_col is not None:
                raw = _cell(row, question_col)
                question_numbers = [q.strip() for q in re.split(r"[,/]", raw) if q.strip()]

            max_marks = None
            if score_col is not None:
                m = re.search(r"\d+", _cell(row, score_col))
                if m:
                    max_marks = int(m.group())

            rows_out.append((name, descriptors, question_numbers, max_marks))

        return rows_out

    # Mathematics shape: no question/score columns -- see this function's
    # docstring for the continuation-row handling this needs.
    name_cols = [c for c in range(n_cols) if c not in level_cols]
    rows_out = []
    name_parts: list = []
    descriptors: dict = {}

    def flush():
        if not descriptors:
            return
        blob = " ".join(p for p in name_parts if p)
        if not blob:
            return
        qnums, marks = _extract_question_numbers_and_marks(blob)
        heading = _HEADING_RE.match(blob)
        name = heading.group(1).strip() if heading else blob
        rows_out.append((name, dict(descriptors), qnums, marks))

    for row in table[data_start:]:
        row_descriptors = {lvl: _cell(row, col) for col, lvl in level_cols.items() if _cell(row, col)}
        row_name_text = " ".join(_cell(row, c) for c in name_cols if _cell(row, c))
        if row_descriptors:
            flush()
            name_parts = [row_name_text] if row_name_text else []
            descriptors = row_descriptors
        elif row_name_text and descriptors:
            name_parts.append(row_name_text)
        # else: a stray fully-blank row -- ignore.
    flush()

    return rows_out


@dataclass
class RubricCriterion:
    criterion_name: str
    level_descriptors: dict = field(default_factory=dict)  # {4: text, 3: text, 2: text, 1: text}
    source_page: int = 0
    question_numbers: list = field(default_factory=list)   # strand-based only; [] for task-based
    max_marks: int | None = None                            # strand-based only; None for task-based


@dataclass
class MarkBand:
    level: int | None
    mark_range: str
    description: str
    source_page: int = 0


@dataclass
class RubricSet:
    grade: str
    learning_area: str
    section: str = ""
    task_number: str | None = ""
    task_title: str | None = ""
    criteria: list = field(default_factory=list)
    mark_bands: list = field(default_factory=list)
    needs_review: bool = False
    source_document: str = ""
    source_page: int = 0
    organization_type: str = "task"  # "task" or "strand" -- see module docstring


def parse_pdf(path: str, learning_area: str, grade: str) -> list:
    """Returns a list of RubricSet: one per Task heading with at least one
    real rubric/mark-band table under it (task-based documents), PLUS at
    most one whole-document RubricSet for a strand-based document (see
    module docstring) -- a document is one or the other in every real
    example seen so far, but both accumulators run independently so
    nothing breaks if that ever stops being true.

    `learning_area` and `grade` come from the document's cover page/title --
    read them yourself and pass them in. Use the same plain subject name you
    used for the curriculum design ingestion (e.g. "English", not "English
    scoring guide") so the SBA code's abbreviation matches the KICD code's.
    """
    results: list = []
    current: RubricSet | None = None
    strand_set: RubricSet | None = None
    section, task_number, task_title = "", "", ""

    def finalize():
        nonlocal current
        if current is not None and (current.criteria or current.mark_bands):
            results.append(current)
        current = None

    def open_set(page_num):
        nonlocal current
        if current is None:
            current = RubricSet(
                grade=grade, learning_area=learning_area, section=section,
                task_number=task_number, task_title=task_title,
                source_document=path, source_page=page_num,
            )

    def open_strand_set(page_num):
        nonlocal strand_set
        if strand_set is None:
            strand_set = RubricSet(
                grade=grade, learning_area=learning_area, section=section,
                task_number=None, task_title=None,
                source_document=path, source_page=page_num,
                organization_type="strand",
            )

    with pdfplumber.open(path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            for _top, kind, data in _page_events(page):
                if kind == "section":
                    section = data
                    continue

                if kind == "task":
                    new_task_number, new_task_title = data
                    if (new_task_number, new_task_title) != (task_number, task_title):
                        finalize()
                        task_number, task_title = new_task_number, new_task_title
                    continue

                # kind == "table"
                table = data
                if not table or not table[0]:
                    continue

                if _is_strand_rubric_table(table):
                    open_strand_set(page_num)
                    for name, descriptors, qnums, max_marks in _parse_strand_table(table):
                        strand_set.criteria.append(RubricCriterion(
                            criterion_name=name,
                            level_descriptors=descriptors,
                            source_page=page_num,
                            question_numbers=qnums,
                            max_marks=max_marks,
                        ))
                    continue

                header = [_clean(c) for c in table[0]]
                first_cell = header[0].lower() if header else ""

                if first_cell.startswith("criteria"):
                    open_set(page_num)
                    for criterion_name, descriptors in _parse_criteria_table(table):
                        current.criteria.append(RubricCriterion(
                            criterion_name=criterion_name,
                            level_descriptors=descriptors,
                            source_page=page_num,
                        ))
                    continue

                if first_cell.startswith("performance levels"):
                    open_set(page_num)
                    for row in table[1:]:
                        cells = [_clean(c) for c in row]
                        if len(cells) < 2 or not cells[0]:
                            continue
                        current.mark_bands.append(MarkBand(
                            level=_parse_level(cells[0]),
                            mark_range=cells[1],
                            description=cells[0],
                            source_page=page_num,
                        ))
                    continue

                # Unrecognized table shape (e.g. a cover page, or the blank
                # mark-sheet grid) -- ignore.

    finalize()
    if strand_set is not None and strand_set.criteria:
        results.append(strand_set)

    for r in results:
        incomplete_criterion = any(len(c.level_descriptors) < 4 for c in r.criteria)
        missing_task = r.organization_type == "task" and not r.task_number
        if missing_task or incomplete_criterion:
            r.needs_review = True

    return results


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 4:
        raise SystemExit("Usage: python sba_parser.py <path-to-pdf> <learning-area> <grade>")
    extracted = parse_pdf(sys.argv[1], sys.argv[2], sys.argv[3])
    flagged = [r for r in extracted if r.needs_review]
    total_criteria = sum(len(r.criteria) for r in extracted)
    total_bands = sum(len(r.mark_bands) for r in extracted)
    print(f"Extracted {len(extracted)} rubric set(s), {total_criteria} criteria, "
          f"{total_bands} mark band(s) from {sys.argv[1]}")
    if flagged:
        print(f"NEEDS REVIEW: {len(flagged)} set(s) incomplete:")
        for r in flagged:
            label = f"Task {r.task_number or '?'}" if r.organization_type == "task" else "Strand-based set"
            print(f"  - {label}: {r.task_title or ''}, page {r.source_page}, "
                  f"{len(r.criteria)} criteria")
    for r in extracted:
        print("---")
        if r.organization_type == "strand":
            print(f"Section {r.section}, STRAND-BASED whole-document rubric (page {r.source_page})")
        else:
            print(f"Section {r.section}, Task {r.task_number}: {r.task_title} (page {r.source_page})")
        for c in r.criteria:
            extra = ""
            if c.question_numbers or c.max_marks is not None:
                extra = f" [Q{'/'.join(c.question_numbers)}, {c.max_marks} marks]"
            print(f"  Criterion: {c.criterion_name}{extra}")
            for lvl in (4, 3, 2, 1):
                text = c.level_descriptors.get(lvl, "")
                print(f"    L{lvl}: {text[:80]}{'...' if len(text) > 80 else ''}")
        for mb in r.mark_bands:
            print(f"  Mark band: Level {mb.level} -> {mb.mark_range} ({mb.description[:60]}...)")
