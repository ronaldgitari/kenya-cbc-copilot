-- Extends evaluation_telemetry (001_initial_schema.sql, extended once
-- already by 009_add_holton_context_signal.sql for Context) to allow the
-- remaining three Holton/CIPP dimensions: Input, Process, Product.
-- Additive only, same as 009 -- nothing existing is altered or backfilled.
--
--   1. kraiger_dimension's CHECK is relaxed again to also allow 'input',
--      'process', and 'product', alongside the existing 'cognitive',
--      'skill_based', 'affective', 'context'.
--
--   2. a new nullable FK, tpad_appraisal_period_id, so an Input or Product
--      signal (both computed from a trainee's TPAD self-assessment
--      standing -- see app/evaluation/telemetry.py's docstring) can be
--      traced back to the specific appraisal period it was computed from.
--      Process signals don't get a new FK: they reuse
--      practicum_logbook_entry_id, already added by migration 009, since
--      Process is reported from the same practicum logbook UI.
--      transfer_blocker (already reserved since the original migration) is
--      exactly the payload column Process needs -- no new JSONB column
--      required for it.
--
-- Constraint name assumption is the same as 009's -- see that migration's
-- own note if this fails with "constraint does not exist".

ALTER TABLE evaluation_telemetry
    DROP CONSTRAINT evaluation_telemetry_kraiger_dimension_check;

ALTER TABLE evaluation_telemetry
    ADD CONSTRAINT evaluation_telemetry_kraiger_dimension_check
    CHECK (kraiger_dimension IN (
        'cognitive', 'skill_based', 'affective', 'context', 'input', 'process', 'product'
    ));

ALTER TABLE evaluation_telemetry
    ADD COLUMN tpad_appraisal_period_id UUID REFERENCES tpad_appraisal_periods(id);
