-- Migration 003: TIMEC onboarding & governance copilot schema (Module 1).
--
-- Mirrors the curriculum_hierarchy/curriculum_passages shape from Module 2
-- (001_initial_schema.sql) deliberately: same "exact-match citation, never
-- fuzzy" grounding discipline, same tree-plus-embedded-passages split. The
-- differences below all come from real, confirmed facts about the source
-- documents (see scratchpad/timec/cort_transcript.md), not from guessing:
--
--   1. THREE source instruments, not one. The base Code of Regulations for
--      Teachers, 2015 (L.N. 196/2015) is one instrument; the Code of Conduct
--      and Ethics for Teachers, 2015 (L.N. 162/2015) is a separate one with
--      its own regulation numbering 1-41; and the Code of Regulations for
--      Teachers (Amendment) Regulations, 2026 (L.N. 218/2026) is a THIRD
--      instrument that rewrites specific regulations of the first. A single
--      flat "regulation_number" column would collide across these (each
--      instrument has its own "Regulation 1", etc.), so every citation is
--      qualified by instrument.
--
--   2. A live supersession case on day one: the 2026 amendment replaces
--      Regulation 20 of the base Code (registration eligibility). The base
--      Reg 20 row must stay in the database with its original 2015 text
--      (teachers, mentors and auditors may need to see what the old rule
--      was), but flagged so nothing ever serves it as current law, and
--      pointing at the amendment's replacement row. Modelled generically
--      (regulatory_provisions.superseded_by_provision_id /
--      amends_provision_id) so a FUTURE amendment doesn't need a schema
--      change -- it's just more rows of the same shape.
--
--   3. Schedules are modelled separately from regulations, keyed by the
--      ordinal/regulation-reference printed on the SCHEDULE'S OWN header
--      (e.g. "Forty Eighth Schedule ... (r.177)"), NOT by whatever schedule
--      name a regulation's body text uses to refer to it. We found real
--      drift between the two during transcription (Reg 170 says "Fifty
--      Seventh Schedule"; the schedule actually headed "(r.170)" is the
--      Forty Seventh). See the "IMPORTANT SOURCE-ACCURACY FINDING" section
--      of the transcript. body_text_regulation_refs is kept as a loose,
--      non-authoritative cross-reference array for exactly this reason --
--      it must never be used to resolve a citation.
--
-- Run this after 001_initial_schema.sql and 002_add_theme_columns.sql (same
-- database -- this module shares the `vector` extension and the `users`
-- table already created there; it does not redefine either).

-- ---------------------------------------------------------------------------
-- Source instruments
-- ---------------------------------------------------------------------------
CREATE TABLE regulatory_instruments (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    short_name              TEXT NOT NULL UNIQUE,     -- 'CORT_2015', 'CCE_2015', 'CORT_AMEND_2026'
    full_title              TEXT NOT NULL,
    citation                TEXT NOT NULL,            -- 'L.N. 196/2015', etc.
    gazette_date            DATE,
    instrument_kind         TEXT NOT NULL CHECK (instrument_kind IN ('base', 'code_of_conduct', 'amendment')),
    -- For an 'amendment' instrument: which base instrument it amends. NULL for 'base'/'code_of_conduct'.
    amends_instrument_id    UUID REFERENCES regulatory_instruments(id),
    in_force                BOOLEAN NOT NULL DEFAULT true,
    source_document         TEXT NOT NULL,            -- original PDF filename, for audit
    notes                   TEXT,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Regulatory provisions -- Parts and Regulations, from ANY instrument
-- ---------------------------------------------------------------------------
-- IMPORTANT per the same discipline as curriculum_hierarchy: citation_code is
-- what a generated answer cites, and it is matched EXACTLY, never fuzzily.
-- The grounding gate (app/grounding/governance_grounding_gate.py) refuses
-- anything not found by exact lookup here.
CREATE TABLE regulatory_provisions (
    id                          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    instrument_id               UUID NOT NULL REFERENCES regulatory_instruments(id),
    node_type                   TEXT NOT NULL CHECK (node_type IN ('part', 'regulation')),
    parent_id                   UUID REFERENCES regulatory_provisions(id),
    part_number                 TEXT,       -- roman numeral, e.g. 'XI' (set on the part row AND denormalized on its regulation children)
    part_title                  TEXT,
    regulation_number           INTEGER,    -- NULL on 'part' nodes; each instrument has its own 1..N numbering
    margin_title                TEXT,       -- the short citable title printed in the margin, e.g. "Period of probation."
    full_text                   TEXT NOT NULL,
    citation_code               TEXT UNIQUE NOT NULL,  -- e.g. 'CORT-R61', 'CCE-R12', 'CORT26-R20' -- THE grounding key
    status                       TEXT NOT NULL DEFAULT 'in_force'
                                     CHECK (status IN ('in_force', 'superseded', 'repealed', 'proposed')),
    -- Set on an amendment-instrument row that replaces a base row:
    amends_provision_id          UUID REFERENCES regulatory_provisions(id),
    -- Set on the base row once an amendment instrument replaces it (mirror of the above, for fast lookup from the old side):
    superseded_by_provision_id   UUID REFERENCES regulatory_provisions(id),
    supersession_note            TEXT,
    source_document               TEXT NOT NULL,
    source_page                   INTEGER,
    created_at                    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_regulatory_provisions_parent ON regulatory_provisions(parent_id);
CREATE INDEX idx_regulatory_provisions_instrument ON regulatory_provisions(instrument_id);
-- One "Regulation N" per instrument -- not globally, since each instrument renumbers from 1.
CREATE UNIQUE INDEX idx_regulatory_provisions_instrument_regnum
    ON regulatory_provisions(instrument_id, regulation_number) WHERE regulation_number IS NOT NULL;

-- Free-text passages for semantic search -- same split as curriculum_passages:
-- the provision row above is the citable, exact-match unit; THIS is what gets
-- embedded and searched to find candidates, never cited directly itself.
CREATE TABLE regulatory_passages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provision_id        UUID NOT NULL REFERENCES regulatory_provisions(id) ON DELETE CASCADE,
    passage_text        TEXT NOT NULL,
    embedding           vector(384),      -- same model/dimension as Module 2 (all-MiniLM-L6-v2) -- see app/ingestion/embedder.py
    source_document     TEXT NOT NULL,
    source_page         INTEGER,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_regulatory_passages_embedding ON regulatory_passages
    USING ivfflat (embedding vector_l2_ops) WITH (lists = 50);

-- ---------------------------------------------------------------------------
-- Schedules -- forms, certificate templates, fee schedules, claim forms
-- ---------------------------------------------------------------------------
-- Kept separate from regulatory_provisions because they're a different kind
-- of thing (a template/procedure, not a rule) and because of the numbering-
-- drift finding above: schedule_ordinal + header_regulation_ref come ONLY
-- from the schedule's own printed header, never from a regulation's prose.
CREATE TABLE regulatory_schedules (
    id                          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    instrument_id                UUID NOT NULL REFERENCES regulatory_instruments(id),
    schedule_ordinal              TEXT NOT NULL,       -- 'Forty Eighth', exactly as printed on the schedule's own header
    schedule_title                TEXT,
    form_code                     TEXT,                -- 'Form A', 'Form U', etc., if the header gives one
    header_regulation_ref         TEXT,                -- the "(r.177)" printed on the schedule's own header -- AUTHORITATIVE
    body_text_regulation_refs     TEXT[] NOT NULL DEFAULT '{}',  -- regulation numbers whose body text points at this schedule by ordinal name -- NOT authoritative, may be wrong (see migration header note); kept for audit/cross-check only
    content_summary               TEXT NOT NULL,
    citation_code                 TEXT UNIQUE NOT NULL,  -- e.g. 'CORT-SCH48'
    source_document                TEXT NOT NULL,
    source_page                    INTEGER,
    created_at                     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX idx_regulatory_schedules_instrument_ordinal
    ON regulatory_schedules(instrument_id, schedule_ordinal);

-- ---------------------------------------------------------------------------
-- Note on the pre-existing timec_checklists placeholder (001_initial_schema.sql)
-- ---------------------------------------------------------------------------
-- timec_checklists.content (JSONB) is left as-is for now. Once this module's
-- retrieval/grounding layer is confirmed working, a TIMEC "first 90 days"
-- checklist can be built by querying regulatory_provisions for the handful
-- of onboarding-relevant citations (registration, probation length by
-- employment category, next-of-kin filing, Entry/Exit report, Code of
-- Conduct basics) and writing that structured list into this table per user
-- -- a follow-up task, not part of this migration.
