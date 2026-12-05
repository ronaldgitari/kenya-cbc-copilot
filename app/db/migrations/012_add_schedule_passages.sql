-- Migration 004: let regulatory_passages originate from a schedule, not only
-- a regulation -- closes a real retrieval gap found in live use.
--
-- WHAT HAPPENED (2026-12-04): a teacher's question ("what is my probation
-- period if I'm on contract?") came back from governance_copilot.py as
-- honestly ungrounded for the contractual case -- it correctly refused to
-- guess, but the real answer (three months' probation) lives in
-- CORT-SCH12, the Twelfth Schedule ("Offer of Employment on Contractual
-- Terms"), and regulatory_passages had never embedded ANY schedule content.
-- Only regulatory_provisions (Parts/Regulations) were ever chunked into
-- regulatory_passages at ingestion time -- schedules were reachable only by
-- exact citation_code lookup (get_schedule_by_code) or a single-keyword
-- ILIKE (search_schedules_by_keyword), never by the semantic search a
-- free-form teacher question actually needs. That is a retrieval-coverage
-- gap, not a grounding bug: the gate's "I don't know" was the correct
-- response given what the retriever could see at the time.
--
-- FIX: a passage may now originate from EITHER a provision or a schedule --
-- same table, same embedding column (vector(384), same model), same ivfflat
-- index -- so one search_passages() query ranks candidates from both kinds
-- of source together. Exactly one of provision_id/schedule_id is set per
-- row, enforced by a CHECK constraint (never both, never neither); the
-- schedule side cascades on delete exactly like the provision side already
-- did. No change to the grounding gate: it already resolves -SCH codes via
-- get_schedule_by_code, independently of how a code was retrieved.
--
-- Run this after 003_timec_governance_schema.sql on the same database.

ALTER TABLE regulatory_passages
    ALTER COLUMN provision_id DROP NOT NULL;

ALTER TABLE regulatory_passages
    ADD COLUMN schedule_id UUID REFERENCES regulatory_schedules(id) ON DELETE CASCADE;

ALTER TABLE regulatory_passages
    ADD CONSTRAINT regulatory_passages_exactly_one_parent
    CHECK ((provision_id IS NOT NULL) <> (schedule_id IS NOT NULL));

CREATE INDEX idx_regulatory_passages_schedule ON regulatory_passages(schedule_id);
