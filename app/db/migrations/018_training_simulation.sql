-- Migration 018: Trainer-authored, knowledge-base-grounded training
-- scenarios (pushed to trainees during training events), as a second mode
-- inside the renamed "Training Simulator" tab alongside the existing
-- freeform classroom roleplay simulator (migration 007/016 -- unchanged,
-- still ungrounded by design, see that migration's own header note).
--
-- DIFFERENT TRUST LEVEL FROM THE ROLEPLAY SIMULATOR: this module assesses a
-- trainee's understanding of real governance/regulatory content, so unlike
-- simulation_sessions' roleplay turns and Socratic feedback, every question
-- the AI poses here and every piece of feedback it gives is run through the
-- SAME grounding gate Module 1 uses (app.grounding.governance_grounding_gate
-- .check_grounding) against the SAME governance corpus (regulatory_
-- provisions/regulatory_schedules, migration 011+) -- see
-- app/authoring/training_simulator.py's own module docstring for exactly
-- how. A trainer scopes which already-ingested instrument(s) a scenario may
-- draw on (training_scenario_instruments); nothing here invents new
-- knowledge-base content of its own.
--
-- Run this after 017_document_intake.sql on the same database.

-- ---------------------------------------------------------------------------
-- Add a 'trainer' role -- distinct from 'mentor' (practicum logbook review)
-- and 'admin'. No real auth system yet (same placeholder-identity pattern as
-- get_or_create_teacher() everywhere else in this project); this just lets a
-- trainer's users row be tagged correctly rather than overloading an
-- existing role.
-- ---------------------------------------------------------------------------
ALTER TABLE users DROP CONSTRAINT users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('teacher', 'jss_intern', 'ttc_trainee', 'mentor', 'principal', 'admin', 'trainer'));

-- ---------------------------------------------------------------------------
-- Scenario template -- authored once by a trainer, then pushed to one or
-- more trainees (training_scenario_assignments below). No security-group
-- targeting yet (explicitly future work, per the user's 2026-12-14
-- decision) -- a scenario is pushed to individually-picked trainees.
-- ---------------------------------------------------------------------------
CREATE TABLE training_scenarios (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_by          UUID NOT NULL REFERENCES users(id),   -- the trainer; role = 'trainer'
    title               TEXT NOT NULL,                         -- scenario / training-objective title
    description         TEXT NOT NULL,                         -- description AND goal, as one field (trainer's
                                                                 -- own words) -- shown to the trainee before
                                                                 -- they start, and used as part of the
                                                                 -- retrieval query for every question generated
    num_questions       INT NOT NULL CHECK (num_questions BETWEEN 1 AND 20),
    due_date            DATE NOT NULL,                         -- one due date for the whole scenario (applies
                                                                 -- to every trainee it's pushed to -- per the
                                                                 -- user's 2026-12-14 decision)
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_training_scenarios_created_by ON training_scenarios(created_by);

-- Knowledge-base scope -- a checklist of whole regulatory_instruments rows
-- (per the user's 2026-12-14 decision: instrument-level, not Part/section-
-- level). Every question generated for this scenario is retrieved ONLY
-- from the instrument(s) listed here -- see training_simulator.py's
-- _retrieve_scoped_passages().
CREATE TABLE training_scenario_instruments (
    scenario_id         UUID NOT NULL REFERENCES training_scenarios(id) ON DELETE CASCADE,
    instrument_id       UUID NOT NULL REFERENCES regulatory_instruments(id),
    PRIMARY KEY (scenario_id, instrument_id)
);

-- ---------------------------------------------------------------------------
-- One row per trainee a scenario is pushed to. `status` is the stored
-- lifecycle state; "overdue" is NOT a stored value -- it's computed in
-- application code as (status != 'completed' AND due_date < current_date),
-- same reasoning as every other derived-not-stored status in this project
-- (e.g. mentor_remarks_grounded is stored because it's a real fact about a
-- past generation, but "is this late" depends on *today*, so storing it
-- would need a background job just to keep it current).
-- ---------------------------------------------------------------------------
CREATE TABLE training_scenario_assignments (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_id         UUID NOT NULL REFERENCES training_scenarios(id) ON DELETE CASCADE,
    trainee_id          UUID NOT NULL REFERENCES users(id),
    status              TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed')),
    started_at          TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (scenario_id, trainee_id)
);

CREATE INDEX idx_training_assignments_trainee ON training_scenario_assignments(trainee_id);
CREATE INDEX idx_training_assignments_scenario ON training_scenario_assignments(scenario_id);

-- ---------------------------------------------------------------------------
-- One row per question within a trainee's attempt at an assigned scenario.
-- Both the question the AI poses AND the feedback it gives on the trainee's
-- answer are grounded, independently, against the SAME governance corpus
-- Module 1 uses -- see training_simulator.py. question_citations/
-- feedback_citations store the verified citation codes actually used (never
-- a fabricated one -- those are caught and retried before anything is
-- saved, same discipline as governance_copilot.answer_question).
-- ---------------------------------------------------------------------------
CREATE TABLE training_scenario_responses (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id          UUID NOT NULL REFERENCES training_scenario_assignments(id) ON DELETE CASCADE,
    question_number        INT NOT NULL,
    question_text          TEXT NOT NULL,
    question_citations      JSONB NOT NULL DEFAULT '[]'::jsonb,
    question_grounded      BOOLEAN NOT NULL DEFAULT true,
    trainee_answer          TEXT,
    feedback_text           TEXT,
    feedback_citations      JSONB NOT NULL DEFAULT '[]'::jsonb,
    feedback_grounded      BOOLEAN,
    answered_at            TIMESTAMPTZ,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (assignment_id, question_number)
);

CREATE INDEX idx_training_responses_assignment ON training_scenario_responses(assignment_id);
