-- Migration 006: TPAD Readiness & Portfolio Coach schema (Module 3).
--
-- Source document: "NEW-TPAD-TOOL.pdf" -- TSC's Annex 6, "Teacher Performance
-- Appraisal and Development Tool, Primary and Secondary Institutions". This
-- is the current, teacher-facing instrument (confirmed genuine by its
-- letterhead/Annex numbering, and independently corroborated on 2026-12-04
-- against a second, separately-hosted copy -- see /areas/kenya-teacher-lms.md
-- for the corroboration trail). It supersedes the 7-standard layout shown in
-- the 2016 TPAD-User-Manual-1.pdf, which described the old portal UI, not
-- the current tool.
--
-- ---------------------------------------------------------------------------
-- OPEN ITEM, DELIBERATELY NOT GUESSED AT (flag this, don't silently resolve
-- it the way this project's citation discipline requires elsewhere):
-- ---------------------------------------------------------------------------
-- The source document gives, per standard, an indicator-level weight (e.g.
-- "Wt-3") and a standard-level maximum (e.g. "(Max 24)" = 8 indicators x 3),
-- and it gives a termly 1-5 rating scale per indicator -- but it NEVER states
-- the arithmetic that turns a 1-5 rating into a score counted against that
-- weight. No rating-anchor/Operational Manual document defining this (or
-- what distinguishes a 1 from a 5 on a given indicator) was found anywhere,
-- attached or via web search, as of 2026-12-04. So this schema stores the
-- raw 1-5 ratings exactly as the paper form captures them, and does NOT
-- store or compute subtotal/aggregate/annual scores -- inventing a formula
-- (e.g. assuming linear score = rating/5 * weight) would be exactly the kind
-- of unverified-regulatory-content risk this project exists to avoid. Add
-- that computation only once the real formula is confirmed (e.g. a teacher
-- or TSC circular states it, or portal access becomes available to observe
-- it directly).
--
-- Run this after 005_amendment_relationships.sql on the same database. Does
-- not touch 001_initial_schema.sql's tpad_selfassessments placeholder (left
-- in place, still unreferenced by any code -- see note at the end of this
-- file).

-- ---------------------------------------------------------------------------
-- Reference data: the 5 Teaching Standards and their indicators
-- ---------------------------------------------------------------------------
CREATE TABLE tpad_standards (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    standard_number     NUMERIC(3,1) NOT NULL UNIQUE,   -- 1.0, 2.0, 3.0, 4.0, 5.0 -- exactly as printed
    title               TEXT NOT NULL,
    indicator_weight    NUMERIC NOT NULL,   -- the per-indicator "Wt-N" printed for this standard (3, 3, 3, 6, 5)
    max_score           INTEGER,            -- the printed "(Max N)" -- NULL where the source page didn't capture
                                             -- one (Standard 5.0's page was cut off in extraction; 5 indicators x
                                             -- Wt-5 would derive to 25 by the same pattern as the other four, but
                                             -- that's an inference, not a transcription -- left NULL rather than
                                             -- silently filled in; confirm against the source before relying on it)
    source_document     TEXT NOT NULL,
    source_page         INTEGER,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tpad_indicators (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    standard_id         UUID NOT NULL REFERENCES tpad_standards(id) ON DELETE CASCADE,
    ordinal             TEXT NOT NULL,      -- 'i', 'ii', 'iii', ... -- exactly as printed under its standard
    description         TEXT NOT NULL,
    weight              NUMERIC NOT NULL,   -- per-indicator weight as printed (matches the parent standard's
                                             -- indicator_weight in every case transcribed so far, but kept on the
                                             -- row -- not just inherited -- since the source prints it per-indicator)
    -- Set ONLY on Standard 2.0's indicator (ii), pointing at (i): the source
    -- document genuinely repeats indicator (i)'s exact wording verbatim as
    -- (ii) ("Ability to create child friendly school/class environment...").
    -- Confirmed by the user on 2026-12-04 as a real duplication in the TSC
    -- document itself, not an OCR/extraction artifact -- so it is transcribed
    -- faithfully (two ratable rows, matching what a teacher sees on the real
    -- paper form) and flagged here rather than silently merged or "corrected".
    duplicate_of_id     UUID REFERENCES tpad_indicators(id),
    source_document     TEXT NOT NULL,
    source_page         INTEGER,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (standard_id, ordinal)
);

CREATE INDEX idx_tpad_indicators_standard ON tpad_indicators(standard_id);

-- ---------------------------------------------------------------------------
-- One appraisal period per teacher per school year -- mirrors the form's own
-- header block (TSC No / Name / Designation / Institution / Zone / Sub
-- County / County / Period of Appraisal). Institution/zone/county are kept
-- HERE, not on `users`, because a teacher can transfer between periods --
-- denormalizing onto the period row is what the paper form itself does (a
-- fresh header block each appraisal period), not a guess.
-- ---------------------------------------------------------------------------
CREATE TABLE tpad_appraisal_periods (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    teacher_id          UUID NOT NULL REFERENCES users(id),
    tsc_no              TEXT,
    designation         TEXT,
    institution         TEXT,
    zone                TEXT,
    sub_county          TEXT,
    county              TEXT,
    period_start        DATE,
    period_end          DATE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tpad_appraisal_periods_teacher ON tpad_appraisal_periods(teacher_id);

-- ---------------------------------------------------------------------------
-- Ratings -- one row per indicator per term per appraisal period. Raw 1-5
-- scale only (see the OPEN ITEM note above for why no derived score is
-- stored). appraisee_rating is what Module 3's self-assessment diagnostic
-- writes; appraiser_rating/agreed_rating are here so the same table can
-- later hold the formal observation's values too, without a second schema.
-- ---------------------------------------------------------------------------
CREATE TABLE tpad_ratings (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appraisal_period_id     UUID NOT NULL REFERENCES tpad_appraisal_periods(id) ON DELETE CASCADE,
    indicator_id            UUID NOT NULL REFERENCES tpad_indicators(id),
    term                    TEXT NOT NULL CHECK (term IN ('T1', 'T2', 'T3')),
    appraisee_rating        SMALLINT CHECK (appraisee_rating BETWEEN 1 AND 5),
    appraiser_rating        SMALLINT CHECK (appraiser_rating BETWEEN 1 AND 5),
    agreed_rating           SMALLINT CHECK (agreed_rating BETWEEN 1 AND 5),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (appraisal_period_id, indicator_id, term)
);

CREATE INDEX idx_tpad_ratings_period ON tpad_ratings(appraisal_period_id);
CREATE INDEX idx_tpad_ratings_indicator ON tpad_ratings(indicator_id);

-- ---------------------------------------------------------------------------
-- Evidence notes -- NOT part of the paper form itself. This is what Module
-- 3's gap-flagging/micro-coaching and evidence-portfolio export actually
-- need: a place for the teacher to attach "why I rated myself this way" per
-- indicator per term, ahead of the formal principal observation. Modelled
-- separately from tpad_ratings (not a single TEXT column there) so a teacher
-- can add several notes against one rating over time.
-- ---------------------------------------------------------------------------
CREATE TABLE tpad_evidence_notes (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appraisal_period_id     UUID NOT NULL REFERENCES tpad_appraisal_periods(id) ON DELETE CASCADE,
    indicator_id            UUID NOT NULL REFERENCES tpad_indicators(id),
    term                    TEXT NOT NULL CHECK (term IN ('T1', 'T2', 'T3')),
    note_text               TEXT NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tpad_evidence_notes_period ON tpad_evidence_notes(appraisal_period_id);

-- ---------------------------------------------------------------------------
-- Annual Learners Progress table (the form's own section, printed per
-- subject/class -- see source page 4). Kept as entered; `deviation` is a
-- form field on a blank fillable form, not a defined formula, so it is
-- stored as entered rather than computed.
-- ---------------------------------------------------------------------------
CREATE TABLE tpad_learner_progress (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appraisal_period_id     UUID NOT NULL REFERENCES tpad_appraisal_periods(id) ON DELETE CASCADE,
    term                    TEXT NOT NULL CHECK (term IN ('T1', 'T2', 'T3')),
    subject                 TEXT NOT NULL,
    class_form              TEXT NOT NULL,
    previous_year_mean      NUMERIC,
    target_mean_score       NUMERIC,
    current_term_mean       NUMERIC,
    deviation               NUMERIC,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tpad_learner_progress_period ON tpad_learner_progress(appraisal_period_id);

-- ---------------------------------------------------------------------------
-- Remarks (form sections 4.0 and 5.0) and countersigning (section 6.0) --
-- kept for evidence-portfolio export completeness (a teacher preparing a
-- printable packet for manual upload will want these sections filled too),
-- not central to the self-assessment/gap-flagging job Module 3 exists for.
-- ---------------------------------------------------------------------------
CREATE TABLE tpad_remarks (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appraisal_period_id     UUID NOT NULL REFERENCES tpad_appraisal_periods(id) ON DELETE CASCADE,
    term                    TEXT CHECK (term IN ('T1', 'T2', 'T3')),  -- NULL for 'overall_annual'
    remark_kind             TEXT NOT NULL CHECK (remark_kind IN ('appraisee_termly', 'appraiser_termly', 'overall_annual')),
    remarks                 TEXT,
    signed_name             TEXT,
    signed_designation      TEXT,
    signed_tsc_no           TEXT,
    sign_date               DATE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tpad_remarks_period ON tpad_remarks(appraisal_period_id);

CREATE TABLE tpad_countersigning (
    id                          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appraisal_period_id         UUID NOT NULL UNIQUE REFERENCES tpad_appraisal_periods(id) ON DELETE CASCADE,
    -- Free text, not a CHECK enumeration: the form's own NB says only that a
    -- countersigning officer "is one who is in a senior position than the
    -- appraisee and the appraiser" -- CD/DCD/SCD/CSO/HEAD are the examples
    -- printed, not an exhaustive closed list.
    countersigner_designation   TEXT,
    countersigner_name          TEXT,
    countersigner_tsc_no        TEXT,
    remarks                     TEXT,
    sign_date                   DATE,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Note on 001_initial_schema.sql's tpad_selfassessments placeholder
-- ---------------------------------------------------------------------------
-- That table (id/user_id/content JSONB) was a Phase-0 placeholder, never
-- populated and never referenced by any code (confirmed by search before
-- writing this migration). It's superseded by the structured tables above
-- and left in place untouched rather than dropped -- nothing depends on it,
-- so there's no drift risk in leaving it, and dropping tables this project
-- doesn't need to drop is its own small risk for no benefit.
