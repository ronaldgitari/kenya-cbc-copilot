-- Extends evaluation_telemetry (001_initial_schema.sql) to record its first
-- real Holton HRD / Stufflebeam CIPP signal: Context. Deferred originally
-- (see MVP Plan doc section 6) because Context data -- supervisor/mentor
-- check-ins -- didn't exist until Module 4's practicum logbook (mentor
-- review workflow) was built. It exists now, so this is additive only:
-- nothing existing is altered, renamed, or backfilled.
--
-- Two changes:
--
--   1. kraiger_dimension's CHECK is relaxed to also allow 'context'. Holton/
--      CIPP's Context dimension rides in the same column as the three
--      Kraiger dimensions rather than getting a new column, since this
--      table already doubles as a general evaluation-signal log (its
--      context_signal/transfer_blocker JSONB columns have been reserved for
--      exactly this since the original migration). The column keeps its
--      existing name -- renaming it would touch every existing Kraiger
--      row/query for no functional gain.
--
--   2. a new nullable FK, practicum_logbook_entry_id, so a Context signal
--      can be traced back to the specific logbook entry whose mentor review
--      triggered it. The table had no column linking to Module 4 data at
--      all before this (only lesson_plan_id/scheme_of_work_id, Module 2's
--      own FKs).
--
-- Constraint name assumes Postgres's default auto-generated name for an
-- inline, unnamed CHECK (<table>_<column>_check) -- confirmed against
-- 001_initial_schema.sql, which never names it explicitly. If this fails
-- with "constraint does not exist", run
--   SELECT conname FROM pg_constraint WHERE conrelid = 'evaluation_telemetry'::regclass AND contype = 'c';
-- to find its real name and substitute it below before re-running.

ALTER TABLE evaluation_telemetry
    DROP CONSTRAINT evaluation_telemetry_kraiger_dimension_check;

ALTER TABLE evaluation_telemetry
    ADD CONSTRAINT evaluation_telemetry_kraiger_dimension_check
    CHECK (kraiger_dimension IN ('cognitive', 'skill_based', 'affective', 'context'));

ALTER TABLE evaluation_telemetry
    ADD COLUMN practicum_logbook_entry_id UUID REFERENCES practicum_logbook_entries(id);
