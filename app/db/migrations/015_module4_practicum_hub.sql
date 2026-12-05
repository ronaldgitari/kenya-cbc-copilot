-- Migration 007: Classroom Simulation & TTC Practicum Hub schema (Module 4).
--
-- Per the user's build-order decision (2026-12-04): the practicum logbook is
-- the container built first, with the simulation tables designed to link
-- into it from day one (a saved transcript becomes a logbook entry a mentor
-- can review), rather than building the simulator in isolation and bolting
-- logbook integration on afterward.
--
-- DIFFERENT DISCIPLINE FROM MODULES 1-3: there is no regulatory/appraisal
-- corpus to ground anything here against. The user confirmed (2026-12-04)
-- there is no fixed practicum assessment rubric or scenario bank to build
-- from, so the simulator runs as open-ended Socratic roleplay coaching, not
-- a graded assessment -- nothing in this schema stores a score or a verdict
-- against any official TTC/DTE/TSC standard. simulation_scenarios is seed
-- content Claude writes as illustrative starter prompts (see
-- load_practicum_scenarios.py), explicitly NOT a sourced official document,
-- and is labelled as such in that loader and wherever scenarios are shown.
--
-- Run this after 006_tpad_module3_schema.sql on the same database. Reuses
-- `users` (role IN ('teacher','jss_intern','ttc_trainee','mentor',
-- 'principal','admin') already covers trainee/mentor roles -- no change
-- needed there) and `lesson_plans` (Module 2) -- a logbook entry can point
-- at a real lesson plan a trainee already drafted, rather than duplicating
-- lesson-plan storage here.

-- ---------------------------------------------------------------------------
-- Practicum logbook -- the container
-- ---------------------------------------------------------------------------
CREATE TABLE practicum_logbook_entries (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trainee_id          UUID NOT NULL REFERENCES users(id),
    mentor_id           UUID REFERENCES users(id),   -- assigned reviewer; NULL until a mentor picks it up
    entry_type          TEXT NOT NULL CHECK (entry_type IN ('lesson_plan_review', 'simulation_transcript', 'general_note')),
    title               TEXT NOT NULL,
    lesson_plan_id       UUID REFERENCES lesson_plans(id),   -- set when entry_type = 'lesson_plan_review'
    -- simulation_session_id set via ALTER below, once simulation_sessions exists (it references this table too)
    status              TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'reviewed', 'needs_revision')),
    submitted_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at          TIMESTAMPTZ
);

CREATE INDEX idx_practicum_logbook_trainee ON practicum_logbook_entries(trainee_id);
CREATE INDEX idx_practicum_logbook_mentor ON practicum_logbook_entries(mentor_id);
CREATE INDEX idx_practicum_logbook_status ON practicum_logbook_entries(status);

-- Threaded async comments -- a mentor/lecturer reviewing remotely, possibly
-- over several sessions, not a single verdict field.
CREATE TABLE practicum_logbook_comments (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entry_id            UUID NOT NULL REFERENCES practicum_logbook_entries(id) ON DELETE CASCADE,
    author_id           UUID NOT NULL REFERENCES users(id),
    comment_text        TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_practicum_logbook_comments_entry ON practicum_logbook_comments(entry_id);

-- ---------------------------------------------------------------------------
-- Classroom roleplay simulator
-- ---------------------------------------------------------------------------
-- Seed/starter content, NOT an official TTC/DTE/TSC source -- see migration
-- header note. category is a closed set matching the 4 scenario kinds named
-- in the project handoff doc (module 4's own feature list).
CREATE TABLE simulation_scenarios (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category            TEXT NOT NULL CHECK (category IN ('classroom_management', 'learner_discipline',
                                                             'special_needs_inclusion', 'parent_teacher')),
    title               TEXT NOT NULL,
    scenario_setup      TEXT NOT NULL,   -- the situation description given to the trainee before roleplay starts
    character_brief     TEXT NOT NULL,   -- instructions for the AI's in-character role (the learner/parent/etc.) -- never shown to the trainee verbatim
    is_illustrative      BOOLEAN NOT NULL DEFAULT true,   -- true for every row seeded by this project; see header note
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE simulation_sessions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trainee_id          UUID NOT NULL REFERENCES users(id),
    scenario_id         UUID REFERENCES simulation_scenarios(id),   -- NULL for a freeform/custom scenario
    custom_scenario_text TEXT,   -- set when scenario_id is NULL -- the trainee's own freeform situation
    transcript          JSONB NOT NULL DEFAULT '[]'::jsonb,   -- [{"role": "trainee"|"character", "text": "..."}]
    feedback_text        TEXT,   -- Socratic coaching feedback generated once the session is ended -- NOT a score
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at            TIMESTAMPTZ,
    CHECK (scenario_id IS NOT NULL OR custom_scenario_text IS NOT NULL)
);

CREATE INDEX idx_simulation_sessions_trainee ON simulation_sessions(trainee_id);

-- A saved transcript becomes a logbook entry a mentor can review -- added
-- here (not on the original CREATE TABLE above) since simulation_sessions
-- didn't exist yet at that point in this same file.
ALTER TABLE practicum_logbook_entries
    ADD COLUMN simulation_session_id UUID REFERENCES simulation_sessions(id);

-- An entry_type = 'simulation_transcript' row should carry a session;
-- 'lesson_plan_review' should carry a lesson plan. Not enforced as a single
-- CHECK across both nullable FKs (entry_type = 'general_note' needs neither)
-- -- documented here rather than over-constrained, same judgment call this
-- project has made elsewhere for genuinely optional linkage.
COMMENT ON COLUMN practicum_logbook_entries.simulation_session_id IS
    'Set when entry_type = ''simulation_transcript''. Not DB-enforced against entry_type -- '
    'application code sets both together (see app/storage/practicum_store.py).';
