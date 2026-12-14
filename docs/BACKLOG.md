# Backlog / future work

Durable list of deferred items -- not urgent, not forgotten. Add a dated
entry when something is explicitly deferred rather than done now.

- **2026-12-14: Page-level (and ideally line-level) citation location.**
  Citations currently show the document name + Part/Regulation (or
  Schedule) locator (see `app/ui/streamlit_app.py::_render_citation_clauses`
  and `app/retrieval/governance_retriever.get_provision_by_code`/
  `get_schedule_by_code`), but no page number is tracked anywhere in the
  ingestion pipeline -- `source_page` exists as a nullable column on both
  `regulatory_provisions` and `regulatory_schedules` but is never populated,
  not even by the PDF-extracted parsers (`university_regulations_parser.py`)
  which do have real page-coordinate data available at parse time and could
  populate it. There is no line-level location tracked at all anywhere in
  the schema. To add real page numbers: thread page info through
  `university_regulations_parser.py`'s `_flush_regulation()` (page is
  already known per word via pdfplumber) and `load_university_regulations_to_db.py`
  for the 2026/2014 PDFs; the hand-transcribed CORT/CCE corpus has no
  page-coordinate data at all (it was transcribed from scanned page images,
  not extracted text), so would need the page noted manually in the
  transcript format if ever wanted there too.
- (flagged by the user, Training Simulator feature discussion, 2026-12-14)
