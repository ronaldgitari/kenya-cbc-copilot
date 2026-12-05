-- Migration 008: grounded mentor remarks on a classroom simulation session.
--
-- Adds a SECOND feedback channel to simulation_sessions, distinct from the
-- existing trainee-facing `feedback_text`:
--
--   feedback_text    -- unchanged. Socratic, open-question coaching FOR THE
--                        TRAINEE. Never a score, never cites anything (no
--                        corpus exists to ground classroom-roleplay feedback
--                        against in general -- see migration 007's own note).
--   mentor_remarks   -- NEW. Specific, concrete remarks FOR THE MENTOR
--                        reviewing the entry in the practicum logbook --
--                        areas to discuss or work on. Unlike feedback_text,
--                        this one IS grounded where possible: generated with
--                        real excerpts retrieved from the Module 1 governance
--                        corpus (CORT/CCE/2026 Amendment, already ingested --
--                        see app/db/migrations/003_timec_governance_schema.sql)
--                        and run through the SAME exact-match citation gate
--                        Module 1 uses (app/grounding/governance_grounding_gate.py),
--                        so any CORT-R#/CCE-R#/CORT26-R#/*-SCH# code it
--                        contains is verified real, not fabricated, and not
--                        silently-superseded law presented as current.
--
-- NOT every scenario will have relevant governance content -- CORT/CCE are
-- about teacher employment, registration, conduct and discipline; whether a
-- given classroom-management/parent-teacher situation connects to any of
-- that is genuinely scenario-dependent. So, unlike Module 1's governance
-- co-pilot (which refuses to answer ungrounded), mentor_remarks is allowed to
-- carry ZERO citations -- that's a legitimate outcome, not a failure, and is
-- recorded honestly via mentor_remarks_citations = '[]' rather than forcing a
-- citation where none genuinely applies. What's never allowed is a FABRICATED
-- or silently-superseded citation slipping through -- see
-- app/authoring/classroom_simulator.py's generate_mentor_remarks() for the
-- retry/verification loop that enforces this before anything is saved here.

ALTER TABLE simulation_sessions
    ADD COLUMN mentor_remarks            TEXT,
    ADD COLUMN mentor_remarks_citations  JSONB NOT NULL DEFAULT '[]'::jsonb,  -- verified citation_codes only
    ADD COLUMN mentor_remarks_grounded   BOOLEAN;  -- NULL until generated; see generate_mentor_remarks()'s
                                                     -- docstring for exactly what "grounded" means here
