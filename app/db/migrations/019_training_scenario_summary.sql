-- Migration 019: adds a grounded, per-assignment performance summary to the
-- training-scenario feature (migration 018), shared verbatim between the
-- trainer's review view and the trainee's own "review my results" view --
-- per the user's 2026-12-14 request:
--   1. the trainer should see each trainee's responses/feedback plus areas
--      of improvement to work on with them;
--   3. the trainee should be able to review the same feedback summary,
--      recommendations, and citations themselves.
--
-- One summary per assignment, generated once (lazily, on first view by
-- either party -- see app/authoring/training_simulator.get_or_generate_summary)
-- and cached here rather than regenerated every time someone opens it. Same
-- trust level as everything else in this module: summary_citations only
-- ever holds citation codes that check_grounding() has verified against the
-- real corpus; summary_grounded=False is recorded (never hidden) if a
-- fabricated/unverifiable citation survived the corrective retry.
--
-- Run this after 018_training_simulation.sql on the same database.

ALTER TABLE training_scenario_assignments
    ADD COLUMN summary_text        TEXT,
    ADD COLUMN summary_citations    JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN summary_grounded    BOOLEAN;
