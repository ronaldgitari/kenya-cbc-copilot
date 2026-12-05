-- SBA (School-Based Assessment) scoring guide tables.
--
-- KNEC scoring guides carry no numbering of their own (unlike KICD
-- curriculum designs' Strand/Sub-strand codes), so there's no equivalent
-- of curriculum_hierarchy's "use the document's own code" rule here.
-- Instead, load_sba_to_db.py assigns a deterministic citation code built
-- from real document fields (grade, subject, task number, criterion name)
-- -- see its _make_code(). sba_rubric_sets/sba_rubric_criteria mirrors the
-- curriculum_hierarchy split between structure and citable content, the
-- same way curriculum_hierarchy/curriculum_passages does for the
-- curriculum design pipeline.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS sba_rubric_sets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    grade           TEXT NOT NULL,
    learning_area   TEXT NOT NULL,
    section         TEXT,
    task_number     TEXT,
    task_title      TEXT,
    source_document TEXT,
    source_page     INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sba_rubric_criteria (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rubric_set_id       UUID NOT NULL REFERENCES sba_rubric_sets(id) ON DELETE CASCADE,
    code                TEXT NOT NULL UNIQUE,
    criterion_name      TEXT NOT NULL,
    level_4_descriptor  TEXT,  -- Exceeding Expectation
    level_3_descriptor  TEXT,  -- Meeting Expectation
    level_2_descriptor  TEXT,  -- Approaching Expectation
    level_1_descriptor  TEXT,  -- Below Expectation
    source_page         INTEGER,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sba_rubric_mark_bands (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rubric_set_id   UUID NOT NULL REFERENCES sba_rubric_sets(id) ON DELETE CASCADE,
    level           INTEGER,
    mark_range      TEXT,
    description     TEXT,
    source_page     INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sba_rubric_criteria_set ON sba_rubric_criteria(rubric_set_id);
CREATE INDEX IF NOT EXISTS idx_sba_rubric_mark_bands_set ON sba_rubric_mark_bands(rubric_set_id);
