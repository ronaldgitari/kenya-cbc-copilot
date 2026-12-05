-- Adds support for "strand-based" SBA scoring guides (e.g. KNEC Social
-- Studies, Dec 2026), which organize their rubric by curriculum strand
-- name + exam question numbers rather than by "Task N" heading -- see
-- app/ingestion/sba_parser.py's module docstring for the real document
-- structure this was built against.
--
-- organization_type distinguishes the two document shapes a rubric set can
-- have: 'task' (the original KNEC English-style shape; every existing row
-- defaults to this, which is factually correct for every row loaded so
-- far) or 'strand'. task_number/task_title are already nullable and are
-- simply left NULL for a strand-based set, since it has no task concept.
--
-- question_numbers/max_marks are per-CRITERION metadata that only a
-- strand-based rubric row carries (a task-based criterion has neither in
-- its source document) -- both nullable, so every existing row is
-- unaffected.

ALTER TABLE sba_rubric_sets
    ADD COLUMN IF NOT EXISTS organization_type TEXT NOT NULL DEFAULT 'task';

ALTER TABLE sba_rubric_criteria
    ADD COLUMN IF NOT EXISTS question_numbers TEXT[],
    ADD COLUMN IF NOT EXISTS max_marks INTEGER;
