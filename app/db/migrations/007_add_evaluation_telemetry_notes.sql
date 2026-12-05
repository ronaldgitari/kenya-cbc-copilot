-- Adds a free-text column to the real evaluation_telemetry table (an
-- event log: one row per recorded signal -- see app/evaluation/telemetry.py's
-- module docstring) for a teacher's affective self-feedback comment.
--
-- Found 2026-12-04: an earlier, unrelated 004_add_evaluation_telemetry.sql
-- assumed a different, single-row-per-plan table shape that was never
-- actually checked against the real one -- its CREATE TABLE IF NOT EXISTS
-- silently no-op'd against this already-existing table instead of
-- erroring, and that file is now dead; do not apply it.
--
-- signal_value is numeric-only, so a self-reported confidence score (1-5)
-- fits there, but the free-text comment that can go with it has nowhere
-- to live without this column.

ALTER TABLE evaluation_telemetry
    ADD COLUMN IF NOT EXISTS notes TEXT;
