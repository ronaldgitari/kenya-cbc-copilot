-- Migration 001: initial schema for the Kenya CBC Lesson & SBA Co-Pilot (Module 2).
-- Run this once, after `CREATE EXTENSION vector;` is available (confirmed by the
-- Dec 2026 benchmark -- pgvector is already installed in your WSL2 Postgres).

-- The extension is created here too, idempotently, in case this runs on a fresh database.
CREATE EXTENSION IF NOT EXISTS vector;

-- ---------------------------------------------------------------------------
-- Users and cohorts
-- ---------------------------------------------------------------------------
-- One table for everyone who logs in, distinguished by `role`. Simpler than
-- separate tables per role at MVP scale, and easy to split later if needed.
CREATE TABLE users (
	    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    role          TEXT NOT NULL CHECK (role IN ('teacher', 'jss_intern', 'ttc_trainee', 'mentor', 'principal', 'admin')),
	    full_name     TEXT NOT NULL,
	    email         TEXT UNIQUE,
	    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE school_cohorts (
	    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    school_name   TEXT NOT NULL,
	    cohort_label  TEXT,                     -- e.g. "2026 JSS intern intake"
	    mentor_id     UUID REFERENCES users(id),
	    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A user belongs to zero or more cohorts (a mentor oversees one; a teacher may
-- belong to one school's cohort). Join table rather than a single FK on users,
-- since the handoff doesn't rule out a person moving cohorts.
CREATE TABLE user_cohorts (
	    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
	    cohort_id     UUID NOT NULL REFERENCES school_cohorts(id) ON DELETE CASCADE,
	    PRIMARY KEY (user_id, cohort_id)
);

-- ---------------------------------------------------------------------------
-- Curriculum hierarchy -- the module's core data
-- ---------------------------------------------------------------------------
-- A self-referencing tree: Learning Area -> Strand -> Sub-Strand -> Specific
-- Learning Outcome. Key Inquiry Questions, Core Competencies, Core Values and
-- PCIs are stored as arrays on the node they attach to, since they're short,
-- fixed-vocabulary tags rather than content needing their own hierarchy.
--
-- IMPORTANT per the MVP Plan (§4): curriculum codes are matched EXACTLY against
-- this table, never by semantic/fuzzy similarity. The `code` column is what a
-- lesson plan cites, and the co-pilot must refuse to invent one not in here.
CREATE TABLE curriculum_hierarchy (
	    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    node_type           TEXT NOT NULL CHECK (node_type IN ('learning_area', 'strand', 'sub_strand', 'outcome')),
	    parent_id           UUID REFERENCES curriculum_hierarchy(id),
	    code                TEXT NOT NULL UNIQUE,   -- the official KICD code, e.g. "JSS-SCI-G7-3.2.1"
	    title               TEXT NOT NULL,
	    key_inquiry_questions TEXT[],
	    core_competencies   TEXT[],                 -- subset of the 7 KICD core competencies
	    core_values         TEXT[],                 -- subset of the 11 KICD core values
	    pcis                TEXT[],                 -- Pertinent and Contemporary Issues
	    grade_level         TEXT,                   -- e.g. "Grade 7"
	    learning_area_name  TEXT,                   -- denormalized for quick filtering without a join
	    source_document     TEXT NOT NULL,          -- which KICD/KNEC PDF this came from
	    source_page         INTEGER,
	    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_curriculum_hierarchy_parent ON curriculum_hierarchy(parent_id);
CREATE INDEX idx_curriculum_hierarchy_node_type ON curriculum_hierarchy(node_type);

-- Free-text passages (rationale, suggested learning activities, assessment
-- guidance) attached to a curriculum node. THIS is what gets embedded and
-- searched semantically -- the hierarchy above never is.
CREATE TABLE curriculum_passages (
	    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    curriculum_node_id  UUID NOT NULL REFERENCES curriculum_hierarchy(id) ON DELETE CASCADE,
	    passage_type        TEXT NOT NULL CHECK (passage_type IN ('rationale', 'suggested_activity', 'assessment_guidance', 'sba_rubric_text')),
	    passage_text        TEXT NOT NULL,
	    embedding           vector(384),            -- matches the benchmark's dimension; swap if the real embedding model differs
	    source_document     TEXT NOT NULL,
	    source_page         INTEGER,
	    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ivfflat per the benchmark (the lightest index type, already proven fast
-- enough on the T20 at this corpus size). Rebuild with more lists if the
-- corpus grows well past a few thousand rows.
CREATE INDEX idx_curriculum_passages_embedding ON curriculum_passages
    USING ivfflat (embedding vector_l2_ops) WITH (lists = 50);

-- ---------------------------------------------------------------------------
-- Generated and teacher-edited documents
-- ---------------------------------------------------------------------------
CREATE TABLE schemes_of_work (
	    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    author_id     UUID NOT NULL REFERENCES users(id),
	    title         TEXT NOT NULL,
	    grade_level   TEXT,
	    term          TEXT,
	    content       JSONB NOT NULL,       -- structured week-by-week content; shape defined when the authoring agent is built
	    status        TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'submitted', 'reviewed')),
	    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
	    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE lesson_plans (
	    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    author_id            UUID NOT NULL REFERENCES users(id),
	    scheme_of_work_id    UUID REFERENCES schemes_of_work(id),
	    title                TEXT NOT NULL,
	    content              JSONB NOT NULL,
	    status               TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'submitted', 'reviewed')),
	    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
	    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A lesson plan or scheme claims alignment with specific curriculum nodes.
-- This is what the exact-match citation check (§7) validates against.
CREATE TABLE document_curriculum_links (
	    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    lesson_plan_id       UUID REFERENCES lesson_plans(id) ON DELETE CASCADE,
	    scheme_of_work_id    UUID REFERENCES schemes_of_work(id) ON DELETE CASCADE,
	    curriculum_node_id   UUID NOT NULL REFERENCES curriculum_hierarchy(id),
	    CHECK (lesson_plan_id IS NOT NULL OR scheme_of_work_id IS NOT NULL)
);

CREATE TABLE sba_rubrics (
	    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    author_id            UUID NOT NULL REFERENCES users(id),
	    lesson_plan_id       UUID REFERENCES lesson_plans(id),
	    curriculum_node_id   UUID NOT NULL REFERENCES curriculum_hierarchy(id),
	    content              JSONB NOT NULL,   -- competency descriptors and performance levels
	    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Evaluation (Kraiger only for this MVP, per §6 -- Holton/CIPP deferred)
-- ---------------------------------------------------------------------------
CREATE TABLE evaluation_telemetry (
	    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    user_id              UUID NOT NULL REFERENCES users(id),
	    lesson_plan_id       UUID REFERENCES lesson_plans(id),
	    scheme_of_work_id    UUID REFERENCES schemes_of_work(id),
	    kraiger_dimension    TEXT NOT NULL CHECK (kraiger_dimension IN ('cognitive', 'skill_based', 'affective')),
	    signal_name          TEXT NOT NULL,     -- e.g. "strand_understanding_score", "self_reported_confidence"
	    signal_value         NUMERIC,
	    recorded_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
	    -- Placeholder columns for Holton/CIPP dimensions, so the table doesn't need
    -- a rewrite when TIMEC/TPAD data becomes available (§6). Unpopulated for now.
    context_signal       JSONB,
    transfer_blocker      JSONB
);

-- ---------------------------------------------------------------------------
-- Deferred modules -- placeholder tables only, not populated (§5)
-- ---------------------------------------------------------------------------
CREATE TABLE timec_checklists (
	    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    user_id       UUID NOT NULL REFERENCES users(id),
	    content       JSONB,
	    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tpad_selfassessments (
	    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
	    user_id       UUID NOT NULL REFERENCES users(id),
	    content       JSONB,
	    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
